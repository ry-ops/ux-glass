#!/usr/bin/env python3
"""ux-glass: the app. Input overlay: click, type and scroll in the UxPlay mirror window
and have it act on the iPhone.

A transparent, frameless, always-on-top window covers the UxPlay mirror
window's content area (kept there by kwin-follow.js). It owns the mouse and
keyboard input over the mirror and sends it to the phone through the Bluetooth
HID bridge (bridge/uxhid.py, started by ux-glass, see services.py):

  pointer move / click / drag  -> absolute mouse (report 3)
  wheel                        -> scroll wheel (report 2)
  keys                         -> keyboard reports (report 1); PC Ctrl = iOS Cmd

  python3 overlay.py [--landscape] [--no-ctrl-as-cmd] [--aspect W:H]

Keys handled by the overlay itself (not sent to the phone):
  Ctrl+Alt+R   toggle portrait / landscape mapping
  Ctrl+Alt+Q   quit (or the close button on the frame's top edge)
Global (KWin): Meta+Ctrl+U  step the overlay aside / bring it back.
"""

import argparse
import os
import queue
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QRegion
from PyQt6.QtWidgets import QApplication, QWidget

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import keymap  # noqa: E402
import services  # noqa: E402
import settings as settings_mod  # noqa: E402
import ui  # noqa: E402

CAPTION = "ux-glass"

# m0n0 KDE theme: monochrome ink
INK_BG, INK_TEXT, INK_WHITE = "#231F20", "#E6E4E4", "#FFFFFF"
INK_GREYS = ["#2E2A2B", "#3A3637", "#4A4647", "#5C5859", "#8E8A8B", "#A8A4A5"]
INK_GREY = "#5C5859"
SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "ux-glass-hid.sock")
HERE = os.path.dirname(os.path.abspath(__file__))
PHONE_ASPECT = 1320 / 2868          # iPhone 17 Pro Max, portrait width / height
HOVER_MIN_INTERVAL = 1 / 60          # seconds between hover reports at most


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# --- bridge client ---------------------------------------------------------

class Bridge:
    """Sends commands to uxhid.py in order on a background thread. Hover moves
    are coalesced: only the latest pending one is sent."""

    def __init__(self, sock=SOCK):
        self.sock = sock
        self.q = queue.Queue()
        self.hover = None
        self.lock = threading.Lock()
        self.ok = False
        self.last_error = ""
        threading.Thread(target=self._run, daemon=True).start()

    # A pending move is a one-item list queued in its own place. While it is the
    # newest thing in the queue, later moves overwrite it (coalescing); once an
    # explicit line is queued after it, it is frozen, so nothing jumps ahead.
    def send(self, line):
        with self.lock:
            self.hover = None                 # freeze the pending move where it is
            self.q.put(line)

    def query(self, line, callback):
        """Send line in order with everything else; callback(reply) runs on the
        bridge thread with the reply ('' when the bridge isn't reachable)."""
        with self.lock:
            self.hover = None
            self.q.put((line, callback))

    def hover_to(self, x, y, buttons=0):
        """Pointer move (hover, or drag with buttons held): only the latest
        move since the last explicit line is sent. Press/release go through
        send() and keep order."""
        line = f"abs {x:.4f} {y:.4f} {buttons}"
        with self.lock:
            if self.hover is not None:
                self.hover[0] = line
            else:
                self.hover = [line]
                self.q.put(self.hover)

    def _call(self, line):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(5)
                s.connect(self.sock)
                s.sendall((line + "\n").encode())
                with s.makefile() as f:
                    reply = f.readline().strip()
            self.ok = reply.startswith("ok")
            if not self.ok:
                self.last_error = reply or "no reply"
                log("bridge:", line, "->", reply)
            return reply
        except OSError as e:
            self.ok = False
            self.last_error = f"bridge not reachable ({e.strerror or e})"
            return ""

    def flush(self, timeout=1.0):
        """Wait until everything queued so far has been sent (or timeout)."""
        done = threading.Event()
        self.q.put(done)
        return done.wait(timeout)

    def _run(self):
        last_hover = 0.0
        while True:
            item = self.q.get()
            if isinstance(item, threading.Event):
                item.set()
                continue
            if isinstance(item, str):
                self._call(item)
                continue
            if isinstance(item, tuple):
                line, callback = item
                reply = self._call(line)
                try:
                    callback(reply)
                except Exception as e:        # a bad callback must not stop the bridge thread
                    log("bridge: query callback failed:", e)
                continue
            wait = HOVER_MIN_INTERVAL - (time.monotonic() - last_hover)
            if wait > 0:
                time.sleep(wait)              # more moves may land in this slot meanwhile
            with self.lock:
                line = item[0]
                if self.hover is item:
                    self.hover = None         # sent: the next move starts a new slot
            last_hover = time.monotonic()
            self._call(line)


# --- KWin follower ---------------------------------------------------------

class KWinFollower:
    """Loads kwin-follow.js (filled in for this run) and, in frame mode, puts the
    mirror window's title bar and geometry back when it unloads."""
    NAME = "ux-glass-follow"
    RESTORE = "ux-glass-restore"

    def __init__(self, frame, bezel):
        self.frame = frame
        self.bezel = bezel
        self.loaded = False
        self.orig = None                      # (x, y, w, h) of the mirror before frame mode
        self.files = []

    def _q(self, *args):
        return subprocess.run(["qdbus6", "org.kde.KWin", "/Scripting", *args],
                              capture_output=True, text=True)

    def _run_file(self, name, text):
        fd, path = tempfile.mkstemp(prefix=name + "-", suffix=".js",
                                    dir=os.environ.get("XDG_RUNTIME_DIR") or None)
        with os.fdopen(fd, "w") as f:
            f.write(text)
        self.files.append(path)
        self._q("org.kde.kwin.Scripting.unloadScript", name)        # stale copy, if any
        r = self._q("org.kde.kwin.Scripting.loadScript", path, name)
        if r.returncode != 0:
            log("KWin script", name, "load failed:", r.stderr.strip())
            self.files.remove(path)
            os.unlink(path)
            return False
        self._q("org.kde.kwin.Scripting.start")
        return True

    def load(self, aspect):
        tag = f"{os.getpid()}-{time.monotonic_ns()}"
        with open(os.path.join(HERE, "kwin-follow.js")) as f:
            js = f.read()
        js = (js.replace("__ASPECT__", f"{aspect:.6f}").replace("__BEZEL__", str(self.bezel)).replace("__PID__", str(os.getpid()))
                .replace("__FRAME__", "true" if self.frame else "false").replace("__TAG__", tag))
        if not self._run_file(self.NAME, js):
            return
        self.loaded = True
        log("KWin follow script loaded", "(frame mode)" if self.frame else "")
        if self.frame and self.orig is None:
            self.orig = self._find_orig(tag)
            log("mirror geometry before frame mode:", self.orig)

    def _find_orig(self, tag):
        for _ in range(20):
            time.sleep(0.1)
            out = subprocess.run(["journalctl", "--user", "--since", "-30s", "--no-pager", "-o", "cat"],
                                 capture_output=True, text=True).stdout
            for line in out.splitlines():
                if f"UXOVL|orig|{tag}|" in line:
                    return tuple(int(v) for v in line.split("|")[3].split(","))
        return None

    def reload(self, aspect):
        self._q("org.kde.kwin.Scripting.unloadScript", self.NAME)
        self.load(aspect)

    def unload(self):
        if not self.loaded:
            return
        self.loaded = False
        self._q("org.kde.kwin.Scripting.unloadScript", self.NAME)
        log("KWin follow script unloaded")
        if self.frame:
            x, y, w, h = self.orig or (None,) * 4
            geom = f"w.frameGeometry = {{x: {x}, y: {y}, width: {w}, height: {h}}};" if self.orig else ""
            self._run_file(self.RESTORE, f"""
const ws = workspace.windowList ? workspace.windowList() : workspace.clientList();
for (const w of ws) if (w.resourceClass == "GStreamer") {{ w.noBorder = false; w.keepAbove = false; {geom} }}
""")
            time.sleep(0.3)
            self._q("org.kde.kwin.Scripting.unloadScript", self.RESTORE)
            log("mirror window restored:", self.orig or "title bar only")
        for path in self.files:
            try:
                os.unlink(path)
            except OSError:
                pass
        self.files = []


# --- overlay window ------------------------------------------------------

class Overlay(QWidget):
    BEZEL = 14                                # px of bezel around the screen in frame mode
    # The mirror is a separate square-cornered window under the bezel. Its corner
    # stays hidden only while the outer radius is <= BEZEL*sqrt2/(sqrt2-1) (~3.41x).
    OUTER_MAX = 3.0                           # leaves ~1.5 px margin for antialiasing
    CORNER = 0.14                             # iPhone screen corner radius / screen width
    GRIP = 48                                 # px: bezel area near the bottom-right corner that resizes
    EDGE = 3                                  # px of dark edge around the screen when not hovered
    CLOSE_D = 12                              # px: close button diameter (fits inside the bezel)

    def __init__(self, bridge, landscape, ctrl_as_cmd, aspect, frame=False):
        super().__init__()
        self.frame = frame
        self.bezel = self.BEZEL if frame else 0
        self.follower = None
        self.settings = None                  # settings.Settings, set by main(); saves the mapping
        self.bridge = bridge
        self.landscape = landscape
        self.ctrl_as_cmd = ctrl_as_cmd
        self.aspect = aspect
        self.buttons = 0
        self.mods = 0
        self.keys = []                        # HID usages currently held, in press order
        self.last = (0.5, 0.5)                # last pointer position sent, phone fractions
        self.wheel_acc = [0, 0]               # wheel/trackpad remainder, Qt angle units
        self.pan_sign = 1
        self.close_hover = False
        self.close_pressed = False
        self.hovered = False                  # the frame and close button show only on hover
        self.setWindowTitle(CAPTION)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.resize(400, 700)                 # KWin script replaces this with the mirror's geometry
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(1000)                # refresh the status line

    def view_aspect(self):
        return (1 / self.aspect) if self.landscape else self.aspect

    # geometry: the phone image is the largest rect of the phone's aspect ratio
    # centred in the mirror's content area (UxPlay keeps aspect, letterboxes);
    # in frame mode the mirror sits inside a bezel of self.bezel px
    def phone_rect(self):
        b = self.bezel
        w, h = self.width() - 2 * b, self.height() - 2 * b
        a = self.view_aspect()
        if w / h > a:
            ph, pw = h, h * a
        else:
            pw, ph = w, w / a
        return QRectF(b + (w - pw) / 2, b + (h - ph) / 2, pw, ph)

    def set_landscape(self, on):
        self.landscape = on
        log("mapping:", "landscape" if on else "portrait")
        if self.settings is not None:
            self.settings.set("landscape", bool(on))
        if self.follower and self.frame:
            self.follower.reload(self.view_aspect())
        self.update()

    def to_phone(self, pos: QPointF):
        r = self.phone_rect()
        x = (pos.x() - r.x()) / r.width()
        y = (pos.y() - r.y()) / r.height()
        inside = 0 <= x <= 1 and 0 <= y <= 1
        return min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0), inside

    def outer_path(self):
        _, rad = self.screen_path()
        orad = min(rad + self.bezel, self.OUTER_MAX * self.bezel)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), orad, orad)
        return path

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.frame:                        # outside the rounded edge: not ours, clicks fall through
            self.setMask(QRegion(self.outer_path().toFillPolygon().toPolygon()))

    def close_rect(self):
        """The close button: on the straight part of the top bezel, left of the
        rounded corner; without a frame, in the window's top-right corner."""
        d = self.CLOSE_D
        if self.frame:
            _, rad = self.screen_path()
            orad = min(rad + self.bezel, self.OUTER_MAX * self.bezel)
            cx, cy = self.width() - orad - d, self.bezel / 2
        else:
            cx, cy = self.width() - d, d
        return QRectF(cx - d / 2, cy - d / 2, d, d)

    def on_close(self, pos):
        # a little more than the circle, so it is easy to hit
        return self.close_rect().adjusted(-4, -4, 4, 4).contains(pos)

    def screen_path(self):
        r = self.phone_rect()
        rad = self.CORNER * min(r.width(), r.height())
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)
        return path, rad

    # painting: in frame mode a rounded m0n0 bezel whose inner edge covers the
    # mirror's square corners; otherwise a thin frame. Both, and the close
    # button, show only while the pointer is over the window; otherwise the
    # bezel is filled almost transparent, so it still takes clicks and drags.
    # Text only on errors.
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.phone_rect()
        ok = self.bridge.ok or not self.bridge.last_error
        screen, rad = self.screen_path()
        # an almost transparent fill keeps the screen area receiving input
        p.fillPath(screen, QColor(0, 0, 0, 1))
        if self.frame:
            outer = self.outer_path()
            # the dark parts reach 1 px into the screen: where the screen's edge
            # falls between pixels, no light seam of the mirror window shows
            inner = QPainterPath()
            inner.addRoundedRect(r.adjusted(1, 1, -1, -1), rad - 1, rad - 1)
            if self.hovered:
                p.fillPath(outer.subtracted(inner), QColor(INK_BG))
                if not ok:                    # a light outer edge only on a bridge error
                    p.setPen(QPen(QColor("#E6E4E4"), 1))
                    p.drawPath(outer)
            else:
                p.fillPath(outer.subtracted(screen), QColor(0, 0, 0, 1))
                # still round the mirror's square corners and cover the light
                # outline KWin draws around its window, with a thin dark edge
                edge = QPainterPath()
                edge.addRect(r.adjusted(-self.EDGE, -self.EDGE, self.EDGE, self.EDGE))
                p.fillPath(edge.subtracted(inner), QColor(INK_BG))
        else:
            p.fillRect(self.rect(), QColor(0, 0, 0, 1))
            if self.hovered or not ok:
                p.setPen(QPen(QColor(INK_GREY) if ok else QColor(230, 60, 60, 200), 1 if ok else 2))
                p.drawRect(r.adjusted(1, 1, -1, -1))
        if not ok:
            p.setFont(QFont("Sans", 9))
            text = [self.bridge.last_error]
            p.fillRect(QRectF(r.x() + 4, r.y() + rad * 0.6, r.width() - 8, 18 * len(text) + 6), QColor(INK_BG))
            p.setPen(QColor(INK_TEXT))
            for i, t in enumerate(text):
                p.drawText(QPointF(r.x() + 10, r.y() + rad * 0.6 + 16 + 18 * i), t)
        if self.hovered:
            self.paint_close(p)

    def paint_close(self, p):
        c = self.close_rect()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(INK_GREYS[3] if self.close_hover else INK_GREYS[1]))
        p.drawEllipse(c)
        p.setPen(QPen(QColor(INK_WHITE if self.close_hover else INK_GREYS[5]), 1.5,
                      cap=Qt.PenCapStyle.RoundCap))
        k = c.width() * 0.28
        m = c.center()
        p.drawLine(QPointF(m.x() - k, m.y() - k), QPointF(m.x() + k, m.y() + k))
        p.drawLine(QPointF(m.x() - k, m.y() + k), QPointF(m.x() + k, m.y() - k))
        p.setBrush(Qt.BrushStyle.NoBrush)

    # mouse
    def _abs(self, pos, buttons):
        x, y, _ = self.to_phone(pos)
        self.bridge.send(f"abs {x:.4f} {y:.4f} {buttons}")

    def mouseMoveEvent(self, ev):
        self.set_hovered(True)
        hover = self.on_close(ev.position()) and not self.buttons
        if hover != self.close_hover:
            self.close_hover = hover
            self.update()
        if hover:
            return                            # over the close button: not the phone's
        x, y, inside = self.to_phone(ev.position())
        if inside or self.buttons:
            self.last = (x, y)
        if self.buttons:
            self.bridge.hover_to(x, y, self.buttons)    # drag: clamped to the phone edge
        elif inside:
            self.bridge.hover_to(x, y)

    def _button_bit(self, b):
        return {Qt.MouseButton.LeftButton: 1, Qt.MouseButton.RightButton: 2,
                Qt.MouseButton.MiddleButton: 4}.get(b, 0)

    def set_hovered(self, on):
        if on != self.hovered:
            self.hovered = on
            if not on:
                self.close_hover = False
            self.update()

    def enterEvent(self, ev):
        self.set_hovered(True)

    def leaveEvent(self, ev):
        self.set_hovered(False)

    def mousePressEvent(self, ev):
        if not self.buttons and self.on_close(ev.position()):
            self.close_pressed = ev.button() == Qt.MouseButton.LeftButton
            return                            # close button: never sent to the phone
        x, y, inside = self.to_phone(ev.position())
        if not inside and not self.buttons:
            if self.frame and ev.button() == Qt.MouseButton.LeftButton and self.windowHandle():
                pos = ev.position()
                if pos.x() > self.width() - self.GRIP and pos.y() > self.height() - self.GRIP:
                    self.windowHandle().startSystemResize(Qt.Edge.RightEdge | Qt.Edge.BottomEdge)
                else:
                    self.windowHandle().startSystemMove()
                # The compositor runs the move/resize, and Qt gets no leave event
                # afterwards: hide the frame now, the next move over it shows it again.
                self.set_hovered(False)
            return                            # bezel or black bars: never sent to the phone
        held = self.buttons
        self.buttons |= self._button_bit(ev.button())
        self._abs(ev.position(), held)        # position first (keeping held buttons), then press
        self._abs(ev.position(), self.buttons)

    def mouseReleaseEvent(self, ev):
        if self.close_pressed:
            self.close_pressed = False
            if ev.button() == Qt.MouseButton.LeftButton and self.on_close(ev.position()):
                QApplication.instance().quit()
            return
        if not self.buttons:
            return
        self.buttons &= ~self._button_bit(ev.button())
        self._abs(ev.position(), self.buttons)

    def wheelEvent(self, ev):
        # Accumulate: a trackpad sends many small deltas, a wheel 120 per notch.
        d = ev.angleDelta()
        self.wheel_acc[0] += d.x()
        self.wheel_acc[1] += d.y()
        sx, sy = int(self.wheel_acc[0] / 120), int(self.wheel_acc[1] / 120)
        self.wheel_acc[0] -= sx * 120
        self.wheel_acc[1] -= sy * 120
        if sy:
            # Qt: positive = wheel away from user = scroll towards the top.
            # Bridge: positive = towards the end of the content (iOS natural scrolling).
            self.bridge.send(f"scroll {-sy}")
        if sx:
            # Qt: positive = towards the left of the content; AC Pan positive = right.
            self.bridge.send(f"pan {-sx * self.pan_sign}")

    # keyboard
    def _report(self):
        mods = keymap.ios_modifiers(self.mods, self.ctrl_as_cmd)
        self.bridge.send("kbd " + " ".join(str(v) for v in [mods] + self.keys[:6]))

    # one-key phone actions, handled by the overlay instead of sent as F-keys
    def phone_home(self):
        """Cmd+H: Home Screen (verified on the phone 2026-12-13)."""
        self.bridge.send("homekey")

    def phone_app_switcher(self):
        """Middle click at the pointer. iOS has no keyboard shortcut for the App
        Switcher on iPhone (Cmd+Tab does nothing, tested 2026-12-13); AssistiveTouch
        maps a mouse button to it: Pointer Devices > Devices > Customize Additional
        Buttons > press F2 > App Switcher."""
        x, y = self.last
        self.bridge.send(f"abs {x:.4f} {y:.4f} 4")
        self.bridge.send(f"abs {x:.4f} {y:.4f} 0")

    ACTION_KEYS = {59: "phone_home", 60: "phone_app_switcher"}      # evdev F1, F2

    def keyPressEvent(self, ev):
        code = ev.nativeScanCode() - 8
        if code in self.ACTION_KEYS and not ev.isAutoRepeat():
            getattr(self, self.ACTION_KEYS[code])()
            return
        if code in self.ACTION_KEYS:
            return
        if ev.modifiers() & Qt.KeyboardModifier.ControlModifier and ev.modifiers() & Qt.KeyboardModifier.AltModifier:
            if ev.key() == Qt.Key.Key_R:
                self.set_landscape(not self.landscape)
                return
            if ev.key() == Qt.Key.Key_Q:
                QApplication.instance().quit()
                return
        if code in keymap.EVDEV_MODIFIERS:
            self.mods |= keymap.EVDEV_MODIFIERS[code]
        elif code in keymap.EVDEV_TO_HID:
            usage = keymap.EVDEV_TO_HID[code]
            if usage in self.keys:
                return                        # autorepeat: iOS repeats held keys itself
            self.keys.append(usage)
        else:
            log("unmapped key: evdev", code, "qt", ev.key())
            return
        self._report()

    def keyReleaseEvent(self, ev):
        if ev.isAutoRepeat():
            return
        code = ev.nativeScanCode() - 8
        if code in self.ACTION_KEYS:
            return
        if code in keymap.EVDEV_MODIFIERS:
            self.mods &= ~keymap.EVDEV_MODIFIERS[code]
        elif code in keymap.EVDEV_TO_HID and keymap.EVDEV_TO_HID[code] in self.keys:
            self.keys.remove(keymap.EVDEV_TO_HID[code])
        else:
            return
        self._report()

    def focusOutEvent(self, ev):
        # never leave keys or buttons held on the phone when focus moves away
        if self.keys or self.mods or self.buttons:
            self.keys, self.mods, self.buttons = [], 0, 0
            self.bridge.send("release")


def refuse(text):
    """Tell the person why ux-glass won't start, then exit."""
    log(text)
    from PyQt6.QtWidgets import QMessageBox
    QMessageBox.warning(None, "ux-glass: can't start", text)   # not the overlay's caption
    sys.exit(1)


def main():
    ap = argparse.ArgumentParser(prog="ux-glass")
    # options left out fall back to the saved settings (~/.config/ux-glass/settings.json)
    ap.add_argument("--landscape", action="store_true")
    ap.add_argument("--no-ctrl-as-cmd", action="store_true", help="send PC Ctrl as Ctrl, not Cmd")
    ap.add_argument("--aspect", help="phone screen W:H in portrait (default: from settings, 1320:2868)")
    ap.add_argument("--socket", default=SOCK, help="bridge control socket (uxhid.py)")
    ap.add_argument("--no-frame", action="store_true",
                    help="leave the mirror window's title bar and size alone (no bezel)")
    ap.add_argument("--attach", action="store_true",
                    help="use an UxPlay and bridge that are already running; don't start or stop them")
    args = ap.parse_args()
    cfg = settings_mod.Settings()
    try:
        aspect = settings_mod.parse_aspect(args.aspect or cfg["aspect"])
    except ValueError:
        if args.aspect:
            ap.error(f"--aspect {args.aspect}: expected W:H, e.g. 1320:2868")
        log(f"settings: bad aspect {cfg['aspect']!r}; using the default")
        aspect = settings_mod.parse_aspect(settings_mod.DEFAULTS["aspect"])

    app = QApplication(sys.argv)
    app.setApplicationName(CAPTION)
    app.setDesktopFileName(CAPTION)
    app.setQuitOnLastWindowClosed(False)      # closing Help must not quit

    lock = services.single_instance()
    if lock is None:
        refuse("ux-glass is already running. Use its icon in the panel tray.")
    helpers = []
    if not args.attach:
        for what, pids in (("UxPlay", services.foreign("uxplay", exact=True)),
                           ("The Bluetooth bridge (uxhid.py)", services.foreign_bridge())):
            if pids:
                refuse(f"{what} is already running (pid {', '.join(map(str, pids))}), "
                       "started outside ux-glass. Quit it first, then start ux-glass.")

    bridge = Bridge(args.socket)
    w = Overlay(bridge, args.landscape or cfg["landscape"],
                cfg["ctrl_as_cmd"] and not args.no_ctrl_as_cmd, aspect,
                frame=cfg["frame"] and not args.no_frame)
    w.pan_sign = -1 if cfg["pan_reversed"] else 1
    w.settings = cfg
    w.show()
    ctx = ui.Context(w, bridge, cfg, attached=args.attach)
    tray = ui.Tray(w, app, ctx)
    follower = KWinFollower(frame=w.frame, bezel=w.bezel)
    w.follower = follower
    QTimer.singleShot(300, lambda: follower.load(w.view_aspect()))   # after the window exists

    watch = QTimer()
    watch.timeout.connect(lambda: [h.poll() for h in helpers])

    def changed(svc):
        tray.set_status(", ".join(f"{h.label}: {h.state}" for h in helpers))
        if svc.name == "bridge" and svc.state == "running":
            # a fresh bridge starts at its own default delay; give it the saved one
            QTimer.singleShot(1500, ctx.apply_interval)
        if svc.state == "ended":               # UxPlay closed on purpose: the app ends with it
            log(f"{svc.label} exited normally; quitting ux-glass")
            app.quit()
        if svc.state == "failed":
            log(f"{svc.label} keeps failing; stopping ux-glass")
            watch.stop()                      # no more restarts or dialogs while this one is up
            follower.unload()                 # the phone frame stops staying on top: the dialog shows
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.critical(None, "ux-glass: stopped",
                                 f"{svc.label} stopped working and couldn't be restarted, so "
                                 f"ux-glass has stopped. Its log: {svc.log_path}")
            app.quit()

    if not args.attach:
        helpers = [services.Service("uxplay", services.uxplay_argv(), log, changed, label="UxPlay",
                                    clean_exit_ends=True),
                   services.Service("bridge", services.bridge_argv(cfg["bt_name"]), log, changed,
                                    label="Bluetooth")]
        ctx.helpers = helpers
        for h in helpers:
            h.start()
    else:
        tray.set_status("attached to a running UxPlay and bridge")
        QTimer.singleShot(1500, ctx.apply_interval)
    watch.start(500)
    QTimer.singleShot(1500, lambda: bridge.send("status"))   # the bridge needs a moment to listen

    def release_all():
        # Ctrl+Alt+Q itself leaves Cmd+Option held on the phone: release after
        # anything still queued, and wait for it, before the bridge stops.
        bridge.send("release")
        bridge.flush(1.0)

    def stop_helpers():
        watch.stop()
        for h in reversed(helpers):           # bridge first, then UxPlay
            h.stop()

    app.aboutToQuit.connect(release_all)
    app.aboutToQuit.connect(follower.unload)
    app.aboutToQuit.connect(stop_helpers)
    # SIGTERM/SIGINT: quit through Qt so everything above runs. Python only
    # runs signal handlers between bytecodes, so a timer gives it the chance.
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: app.quit())
    tick = QTimer()
    tick.timeout.connect(lambda: None)
    tick.start(250)
    try:
        code = app.exec()
    finally:
        follower.unload()
        stop_helpers()
    sys.exit(code)


if __name__ == "__main__":
    main()
