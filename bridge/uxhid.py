#!/usr/bin/env python3
"""ux-glass Bluetooth LE HID bridge.

Presents this PC to an iPhone as a Bluetooth LE HID (HID over GATT) keyboard +
pointer, using only BlueZ's D-Bus API (no sudo, no bluetoothd config change).
Commands arrive on a Unix socket (see hidctl.py) so each test step is one plain
command and every report sent is logged.

  python3 uxhid.py [--mode all|rel|abs|touch] [--name NAME] [--agent]

Stop with Ctrl-C or SIGTERM: the advertisement and GATT application are
unregistered on exit, leaving the adapter as it was.
"""

import argparse
import os
import queue
import shlex
import signal
import socket
import sys
import threading
import time

import dbus
import dbus.exceptions
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

import descriptors as D

BLUEZ = "org.bluez"
OM_IFACE = "org.freedesktop.DBus.ObjectManager"
PROP_IFACE = "org.freedesktop.DBus.Properties"
GATT_MGR = "org.bluez.GattManager1"
ADV_MGR = "org.bluez.LEAdvertisingManager1"
SVC_IFACE = "org.bluez.GattService1"
CHRC_IFACE = "org.bluez.GattCharacteristic1"
DESC_IFACE = "org.bluez.GattDescriptor1"
ADV_IFACE = "org.bluez.LEAdvertisement1"
AGENT_IFACE = "org.bluez.Agent1"
AGENT_MGR = "org.bluez.AgentManager1"

APP_PATH = "/org/uxglass/hid"
SOCK_PATH = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "ux-glass-hid.sock")


def log(*a):
    print(time.strftime("%H:%M:%S"), f"{time.monotonic():.3f}", *a, flush=True)


# the host that last read from the GATT server, and over which link ("LE", "BR/EDR")
PEER = {"device": "", "link": ""}


def uuid16(n):
    return f"0000{n:04x}-0000-1000-8000-00805f9b34fb"


def ay(data):
    return dbus.Array([dbus.Byte(b) for b in data], signature="y")


class InvalidArgs(dbus.exceptions.DBusException):
    _dbus_error_name = "org.freedesktop.DBus.Error.InvalidArgs"


# --- GATT object model (after BlueZ test/example-gatt-server) --------------

class Application(dbus.service.Object):
    def __init__(self, bus):
        self.services = []
        super().__init__(bus, APP_PATH)

    @dbus.service.method(OM_IFACE, out_signature="a{oa{sa{sv}}}")
    def GetManagedObjects(self):
        out = {}
        for s in self.services:
            out[s.path] = s.props()
            for c in s.chrcs:
                out[c.path] = c.props()
                for d in c.descs:
                    out[d.path] = d.props()
        return out


class Service(dbus.service.Object):
    def __init__(self, bus, index, uuid):
        self.path = f"{APP_PATH}/service{index}"
        self.uuid = uuid
        self.chrcs = []
        super().__init__(bus, self.path)

    def props(self):
        return {SVC_IFACE: {"UUID": self.uuid, "Primary": True,
                            "Characteristics": dbus.Array([c.path for c in self.chrcs], signature="o")}}

    @dbus.service.method(PROP_IFACE, in_signature="s", out_signature="a{sv}")
    def GetAll(self, iface):
        if iface != SVC_IFACE:
            raise InvalidArgs()
        return self.props()[SVC_IFACE]


class Characteristic(dbus.service.Object):
    def __init__(self, bus, service, uuid, flags, value=b"", name=""):
        self.path = f"{service.path}/char{len(service.chrcs)}"
        self.service = service
        self.uuid = uuid
        self.flags = flags
        self.value = bytes(value)
        self.name = name or uuid
        self.descs = []
        self.notifying = False
        super().__init__(bus, self.path)
        service.chrcs.append(self)

    def props(self):
        return {CHRC_IFACE: {"Service": dbus.ObjectPath(self.service.path), "UUID": self.uuid,
                             "Flags": self.flags,
                             "Descriptors": dbus.Array([d.path for d in self.descs], signature="o")}}

    @dbus.service.method(PROP_IFACE, in_signature="s", out_signature="a{sv}")
    def GetAll(self, iface):
        if iface != CHRC_IFACE:
            raise InvalidArgs()
        return self.props()[CHRC_IFACE]

    @dbus.service.method(CHRC_IFACE, in_signature="a{sv}", out_signature="ay")
    def ReadValue(self, options):
        device, link = str(options.get("device", "")), str(options.get("link", ""))
        log("read", self.name, f"offset={int(options.get('offset', 0))}",
            f"device={device}", f"link={link or '?'}")
        if device:
            PEER.update(device=device, link=link or "?")
        if self.name == "report-map" and link == "BR/EDR":
            log("WARNING: the phone reads the HID service over classic Bluetooth (BR/EDR). "
                "iOS ignores a pointer on that link; re-pair the phone over LE (see bridge/README.md)")
        off = int(options.get("offset", 0))
        return ay(self.value[off:])

    @dbus.service.method(CHRC_IFACE, in_signature="aya{sv}")
    def WriteValue(self, value, options):
        self.value = bytes(value)
        log("write", self.name, self.value.hex())

    @dbus.service.method(CHRC_IFACE)
    def StartNotify(self):
        self.notifying = True
        log("notify-on", self.name)

    @dbus.service.method(CHRC_IFACE)
    def StopNotify(self):
        self.notifying = False
        log("notify-off", self.name)

    @dbus.service.signal(PROP_IFACE, signature="sa{sv}as")
    def PropertiesChanged(self, iface, changed, invalidated):
        pass

    def notify(self, data):
        self.value = bytes(data)
        if self.notifying:
            self.PropertiesChanged(CHRC_IFACE, {"Value": ay(data)}, [])
        return False                          # one-shot when used via idle_add


class Descriptor(dbus.service.Object):
    def __init__(self, bus, chrc, uuid, flags, value):
        self.path = f"{chrc.path}/desc{len(chrc.descs)}"
        self.chrc = chrc
        self.uuid = uuid
        self.flags = flags
        self.value = bytes(value)
        super().__init__(bus, self.path)
        chrc.descs.append(self)

    def props(self):
        return {DESC_IFACE: {"Characteristic": dbus.ObjectPath(self.chrc.path), "UUID": self.uuid,
                             "Flags": self.flags}}

    @dbus.service.method(PROP_IFACE, in_signature="s", out_signature="a{sv}")
    def GetAll(self, iface):
        if iface != DESC_IFACE:
            raise InvalidArgs()
        return self.props()[DESC_IFACE]

    @dbus.service.method(DESC_IFACE, in_signature="a{sv}", out_signature="ay")
    def ReadValue(self, options):
        return ay(self.value)


class Advertisement(dbus.service.Object):
    PATH = "/org/uxglass/adv0"

    def __init__(self, bus, name):
        self.name = name
        super().__init__(bus, self.PATH)

    def props(self):
        return {"Type": "peripheral",
                "ServiceUUIDs": dbus.Array([uuid16(0x1812)], signature="s"),
                "Appearance": dbus.UInt16(0x03C0),   # generic HID
                "LocalName": dbus.String(self.name),
                "Discoverable": dbus.Boolean(True)}

    @dbus.service.method(PROP_IFACE, in_signature="s", out_signature="a{sv}")
    def GetAll(self, iface):
        if iface != ADV_IFACE:
            raise InvalidArgs()
        return self.props()

    @dbus.service.method(ADV_IFACE)
    def Release(self):
        log("advertisement released by bluez")


class Agent(dbus.service.Object):
    """Just Works agent: accepts pairing without a PIN, logging every call."""
    PATH = "/org/uxglass/agent"

    def __init__(self, bus):
        super().__init__(bus, self.PATH)

    @dbus.service.method(AGENT_IFACE)
    def Release(self):
        log("agent released")

    @dbus.service.method(AGENT_IFACE, in_signature="os")
    def AuthorizeService(self, device, uuid):
        log("agent authorize-service", device, uuid)

    @dbus.service.method(AGENT_IFACE, in_signature="ou")
    def RequestConfirmation(self, device, passkey):
        log("agent confirm", device, f"{int(passkey):06d}")

    @dbus.service.method(AGENT_IFACE, in_signature="o")
    def RequestAuthorization(self, device):
        log("agent authorize", device)

    @dbus.service.method(AGENT_IFACE, in_signature="ouq")
    def DisplayPasskey(self, device, passkey, entered):
        log("agent passkey", device, f"{int(passkey):06d}")

    @dbus.service.method(AGENT_IFACE)
    def Cancel(self):
        log("agent cancel")


# --- the HID device --------------------------------------------------------

class HidDevice:
    def __init__(self, bus, mode):
        self.mode = mode
        self.app = Application(bus)
        self.reports = {}                       # report id -> characteristic

        hid = Service(bus, 0, uuid16(0x1812))
        Characteristic(bus, hid, uuid16(0x2A4A), ["read"], bytes([0x11, 0x01, 0x00, 0x02]),
                       "hid-information")
        Characteristic(bus, hid, uuid16(0x2A4B), ["encrypt-read"], D.report_map(mode),
                       "report-map")
        Characteristic(bus, hid, uuid16(0x2A4C), ["write-without-response"], b"\x00",
                       "control-point")
        Characteristic(bus, hid, uuid16(0x2A4E), ["read", "write-without-response"], b"\x01",
                       "protocol-mode")
        for rid in D.input_report_ids(mode):
            c = Characteristic(bus, hid, uuid16(0x2A4D), ["encrypt-read", "notify"],
                               b"", f"input-report-{rid}")
            Descriptor(bus, c, uuid16(0x2908), ["read"], bytes([rid, 1]))
            self.reports[rid] = c
        led = Characteristic(bus, hid, uuid16(0x2A4D),
                             ["encrypt-read", "encrypt-write", "write-without-response"],
                             b"\x00", "output-report-1-leds")
        Descriptor(bus, led, uuid16(0x2908), ["read"], bytes([1, 2]))

        bat = Service(bus, 1, uuid16(0x180F))
        Characteristic(bus, bat, uuid16(0x2A19), ["read", "notify"], b"\x64", "battery")

        self.app.services = [hid, bat]

    def send(self, rid, data):
        """Thread-safe: queue one input report for the GLib loop."""
        c = self.reports.get(rid)
        if c is None:
            raise ValueError(f"report {rid} not in mode {self.mode}")
        log("report", rid, data.hex(), "" if c.notifying else "(not subscribed)")
        GLib.idle_add(c.notify, data)

    def subscribed(self):
        return {rid: c.notifying for rid, c in self.reports.items()}


# --- commands --------------------------------------------------------------

class Commands:
    """One text command per socket connection; replies with a single line."""

    def __init__(self, dev):
        self.dev = dev
        self.interval = 0.012                   # seconds between reports (4 ms drops reports)
        self.buttons = 0

    def _sleep(self, s=None):
        time.sleep(self.interval if s is None else s)

    def _rel(self, dx=0, dy=0, wheel=0, pan=0):
        self.dev.send(2, D.rel_mouse(self.buttons, dx, dy, wheel, pan))
        self._sleep()

    def _move(self, dx, dy, step):
        n = max(1, int(max(abs(dx), abs(dy)) / step + 0.999))
        sx, sy = 0, 0
        for i in range(1, n + 1):             # distribute rounding evenly
            tx, ty = round(dx * i / n), round(dy * i / n)
            self._rel(tx - sx, ty - sy)
            sx, sy = tx, ty
        return n

    def run(self, line):
        argv = shlex.split(line)
        if not argv:
            return "err empty"
        cmd, a = argv[0], argv[1:]
        f = getattr(self, "c_" + cmd.replace("-", "_"), None)
        if f is None:
            return f"err unknown command {cmd}"
        return f(*a) or "ok"

    def c_status(self):
        return (f"ok mode={self.dev.mode} interval={self.interval} subscribed={self.dev.subscribed()} "
                f"link={PEER['link'] or '-'} device={PEER['device'] or '-'}")

    def c_interval(self, ms):
        self.interval = float(ms) / 1000
        return f"ok interval={self.interval}"

    # relative mouse
    def c_rel(self, dx, dy):
        self._rel(int(dx), int(dy))

    def c_move(self, dx, dy, step="8"):
        n = self._move(int(dx), int(dy), int(step))
        return f"ok reports={n}"

    def c_home(self, corner="tl", count="60", size="400"):
        sx = -1 if "l" in corner else 1
        sy = -1 if "t" in corner else 1
        for _ in range(int(count)):
            self._rel(sx * int(size), sy * int(size))

    def c_down(self, btn="1"):
        self.buttons |= int(btn)
        self._rel()

    def c_up(self, btn="1"):
        self.buttons &= ~int(btn)
        self._rel()

    def c_click(self, btn="1", hold_ms="60"):
        self.c_down(btn)
        self._sleep(float(hold_ms) / 1000)
        self.c_up(btn)

    def c_drag(self, dx, dy, step="6"):
        self.c_down()
        self._sleep(0.1)
        self._move(int(dx), int(dy), int(step))
        self._sleep(0.1)
        self.c_up()

    # open-loop absolute positioning with the relative mouse
    # Measured 2026-12-13 (docs/spike-findings.md): gain is linear at <=2 counts
    # per report; homing pins the pointer centre INSET points from the corner.
    screen_pt = (440.0, 956.0)                  # iPhone 17 Pro Max
    pt_per_count = 0.212
    inset_pt = 18.0
    fine_step = 2

    def c_calib(self, w_pt=None, h_pt=None, pt_per_count=None, inset_pt=None, step=None):
        if w_pt is not None:
            self.screen_pt = (float(w_pt), float(h_pt))
            self.pt_per_count = float(pt_per_count)
            self.inset_pt = float(inset_pt)
            if step is not None:
                self.fine_step = int(step)
        return (f"ok screen_pt={self.screen_pt} pt_per_count={self.pt_per_count} "
                f"inset_pt={self.inset_pt} step={self.fine_step}")

    def c_goto(self, x, y):
        """Pointer to (x, y), fractions of the screen: home top-left, then a linear move."""
        self.c_home("tl")
        w, h = self.screen_pt
        dx = (float(x) * w - self.inset_pt) / self.pt_per_count
        dy = (float(y) * h - self.inset_pt) / self.pt_per_count
        # one axis at a time: a diagonal report's combined length can exceed the
        # linear range (measured +2% X overshoot on diagonals)
        n = self._move(round(dx), 0, self.fine_step) + self._move(0, round(dy), self.fine_step)
        return f"ok counts=({round(dx)},{round(dy)}) reports={n}"

    def c_tap(self, x, y):
        r = self.c_goto(x, y)
        self._sleep(0.15)
        self.c_click()
        return r

    def c_scroll(self, n, each="1"):
        n = int(n)
        for _ in range(abs(n)):
            self._rel(wheel=int(each) * (1 if n > 0 else -1))
            self._sleep(0.03)

    def c_pan(self, n, each="1"):
        """Horizontal scroll (AC Pan), n steps; positive = content moves left."""
        n = int(n)
        for _ in range(abs(n)):
            self._rel(pan=int(each) * (1 if n > 0 else -1))
            self._sleep(0.03)

    # absolute mouse (report 3)
    abs_pos = (0.5, 0.5)

    def c_abs(self, x, y, btn="0"):
        self.abs_pos = (float(x), float(y))
        self.dev.send(3, D.abs_mouse(int(btn), *self.abs_pos))
        self._sleep()

    def c_release(self):
        """Nothing held: keyboard empty, absolute and relative buttons up."""
        self.dev.send(1, D.keyboard())
        self.dev.send(3, D.abs_mouse(0, *self.abs_pos))
        self.buttons = 0
        self._rel()

    def c_abstap(self, x, y):
        x, y = float(x), float(y)
        for b in (0, 1, 1, 0):
            self.dev.send(3, D.abs_mouse(b, x, y))
            self._sleep(0.05)

    # touch screen (report 4)
    def c_touch(self, x, y, tip="1"):
        self.dev.send(4, D.touch(tip == "1", float(x), float(y)))
        self._sleep()

    def c_touchtap(self, x, y):
        x, y = float(x), float(y)
        for tip in (False, True, True, False):
            self.dev.send(4, D.touch(tip, x, y))
            self._sleep(0.05)

    def c_touchdrag(self, x1, y1, x2, y2, steps="20"):
        x1, y1, x2, y2, steps = float(x1), float(y1), float(x2), float(y2), int(steps)
        self.dev.send(4, D.touch(True, x1, y1))
        self._sleep(0.05)
        for i in range(1, steps + 1):
            self.dev.send(4, D.touch(True, x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps))
            self._sleep(0.016)
        self.dev.send(4, D.touch(False, x2, y2))
        self._sleep()

    # keyboard (report 1)
    def _key(self, mods, usage):
        self.dev.send(1, D.keyboard(mods, [usage]))
        self._sleep(0.02)
        self.dev.send(1, D.keyboard())
        self._sleep(0.02)

    def c_type(self, *words):
        text = " ".join(words)
        n = 0
        for mods, usage in D.text_to_keys(text):
            self._key(mods, usage)
            n += 1
        return f"ok keys={n}"

    def c_kbd(self, mods, *usages):
        """Raw keyboard state: modifier bits and up to 6 held HID usages
        (the overlay sends one on every key press and release)."""
        self.dev.send(1, D.keyboard(int(mods), [int(u) for u in usages[:6]]))
        self._sleep()                          # same pacing as other reports: 4 ms drops them

    def c_key(self, name, mod=""):
        mods = D.MOD_GUI if mod == "gui" else 0
        self._key(mods, D.NAMED_KEYS[name])

    def c_homekey(self):
        """Cmd+H: go to the Home Screen on iOS with a keyboard attached."""
        self._key(D.MOD_GUI, 0x0B)


def demo(dev, cmds, seconds):
    """Visible self-test: after the phone subscribes, trace a square repeatedly."""
    while not dev.reports[2].notifying:
        time.sleep(0.5)
    time.sleep(3)                              # let iOS finish setting up the device
    log("demo: moving the pointer in a square for", seconds, "s")
    end = time.monotonic() + seconds
    while time.monotonic() < end and dev.reports[2].notifying:
        for dx, dy in ((150, 0), (0, 150), (-150, 0), (0, -150)):
            cmds._move(dx, dy, 3)
    log("demo: done")


def check_socket_dir():
    """The control socket lives only in a private runtime dir, never /tmp. Checked
    in main() before anything is advertised or any file is touched."""
    rdir = os.path.dirname(SOCK_PATH)
    try:
        st = os.stat(rdir)
    except OSError as e:
        sys.exit(f"control socket dir {rdir}: {e.strerror}; set XDG_RUNTIME_DIR to your runtime dir")
    if st.st_uid != os.getuid() or st.st_mode & 0o077:
        sys.exit(f"{rdir} isn't private to this user; set XDG_RUNTIME_DIR to your runtime dir")


def serve(cmds):
    try:
        os.unlink(SOCK_PATH)
    except FileNotFoundError:
        pass
    # main() has checked the dir is private (check_socket_dir); created 0600 from the start.
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    old_mask = os.umask(0o177)
    try:
        srv.bind(SOCK_PATH)
    finally:
        os.umask(old_mask)
    srv.listen(4)
    log("control socket", SOCK_PATH)
    while True:
        conn, _ = srv.accept()
        with conn:
            # one client must never stall or kill the control thread
            try:
                conn.settimeout(2)                # a client that sends nothing
                with conn.makefile() as f:
                    line = f.readline().strip()
                conn.settimeout(None)             # commands like goto take seconds
            except OSError as e:
                log("cmd read failed:", e)
                continue
            log("cmd", line)
            try:
                reply = cmds.run(line)
            except Exception as e:                # report, keep serving
                reply = f"err {type(e).__name__}: {e}"
            log("->", reply)
            try:
                conn.sendall((reply + "\n").encode())
            except OSError as e:                  # client left before the reply
                log("reply not delivered:", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=sorted(D.MODES), default="all")
    ap.add_argument("--name", help="advertised name (default: this PC's Bluetooth name)")
    ap.add_argument("--adapter", default="/org/bluez/hci0")
    ap.add_argument("--demo", type=float, default=0, metavar="SECONDS",
                    help="once the phone subscribes to the relative mouse, move the pointer in a square for SECONDS")
    ap.add_argument("--agent", action="store_true",
                    help="register a Just Works agent as default (otherwise the desktop's agent handles pairing)")
    args = ap.parse_args()
    check_socket_dir()

    dbus.mainloop.glib.threads_init()
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    # Follow the well-known name, so calls still reach a restarted bluetoothd.
    adapter = bus.get_object(BLUEZ, args.adapter, follow_name_owner_changes=True)
    props = dbus.Interface(adapter, PROP_IFACE)
    log("adapter", props.Get("org.bluez.Adapter1", "Address"),
        "powered", bool(props.Get("org.bluez.Adapter1", "Powered")))
    if not args.name:                         # advertise as the PC the phone is paired with
        args.name = str(props.Get("org.bluez.Adapter1", "Alias"))

    dev = HidDevice(bus, args.mode)
    log("mode", args.mode, "report map", len(D.report_map(args.mode)), "bytes:",
        D.report_map(args.mode).hex())
    adv = Advertisement(bus, args.name)
    loop = GLib.MainLoop()
    gatt = dbus.Interface(adapter, GATT_MGR)
    advm = dbus.Interface(adapter, ADV_MGR)
    agent_mgr = None
    if args.agent:
        Agent(bus)
        agent_mgr = dbus.Interface(bus.get_object(BLUEZ, "/org/bluez", follow_name_owner_changes=True),
                                   AGENT_MGR)

    def fail(what):
        def cb(e):
            log(what, "FAILED:", e)
            loop.quit()
        return cb

    RETRIES, RETRY_MS = 10, 2000

    def register_one(what, method, path, attempt):
        """Register one object. At start-up a failure exits; after a bluetoothd
        restart (attempt >= 1) it retries, since the adapter may not be back yet."""
        def ok():
            log(what, "registered" + (f" (attempt {attempt})" if attempt else ""))

        def err(e):
            if attempt == 0 or attempt >= RETRIES:
                fail(what)(e)
                return
            log(what, f"failed (attempt {attempt}), retrying in {RETRY_MS} ms:", e)
            GLib.timeout_add(RETRY_MS, lambda: register_one(what, method, path, attempt + 1) and False)

        method(dbus.ObjectPath(path), {}, reply_handler=ok, error_handler=err)

    def register(attempt=0):
        register_one("gatt application", gatt.RegisterApplication, APP_PATH, attempt)
        register_one(f"advertisement {args.name}", advm.RegisterAdvertisement, Advertisement.PATH, attempt)
        if agent_mgr is not None:
            agent_mgr.RegisterAgent(dbus.ObjectPath(Agent.PATH), "NoInputNoOutput")
            agent_mgr.RequestDefaultAgent(dbus.ObjectPath(Agent.PATH))
            log("agent registered as default (NoInputNoOutput)")

    register()

    def on_owner(owner):
        if not owner:
            log("bluetoothd went away: registrations lost, subscriptions cleared")
            for c in dev.reports.values():
                c.notifying = False
        else:
            log("bluetoothd is back as", owner, "- registering again")
            GLib.timeout_add(1000, lambda: register(attempt=1) and False)

    first = [True]

    def owner_changed(owner):
        if first[0]:                          # the watch fires once at start-up
            first[0] = False
            return
        on_owner(owner)

    bus.watch_name_owner(BLUEZ, owner_changed)

    def on_props(iface, changed, invalidated, path=None):
        if iface == "org.bluez.Device1" and ("Connected" in changed or "Paired" in changed
                                              or "Bonded" in changed):
            log("device", path, {str(k): bool(v) for k, v in changed.items()
                                 if k in ("Connected", "Paired", "Bonded")})
            if "Connected" in changed and not changed["Connected"] and path == PEER["device"]:
                PEER.update(device="", link="")

    bus.add_signal_receiver(on_props, dbus_interface=PROP_IFACE, signal_name="PropertiesChanged",
                            path_keyword="path")

    cmds = Commands(dev)
    threading.Thread(target=serve, args=(cmds,), daemon=True).start()
    if args.demo and 2 in dev.reports:
        threading.Thread(target=demo, args=(dev, cmds, args.demo), daemon=True).start()

    def stop(*_):
        loop.quit()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        loop.run()
    finally:
        steps = [("advertisement", lambda: advm.UnregisterAdvertisement(Advertisement.PATH)),
                 ("gatt application", lambda: gatt.UnregisterApplication(APP_PATH))]
        if agent_mgr is not None:
            steps.append(("agent", lambda: agent_mgr.UnregisterAgent(Agent.PATH)))
        for what, call in steps:
            try:
                call()
                log("unregistered", what)
            except dbus.exceptions.DBusException as e:
                log("unregister", what, "skipped:", e.get_dbus_name())
        try:
            os.unlink(SOCK_PATH)
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    sys.exit(main())
