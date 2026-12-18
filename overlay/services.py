"""ux-glass: start, watch and stop the two helper programs.

- UxPlay: the stock `uxplay` from apt, run as is (it reads ~/.uxplayrc).
- The Bluetooth HID bridge: bridge/uxhid.py --mode all.

Each runs as a child of the ux-glass process. A child that exits on its own is
restarted after a short wait; one that fails too often makes ux-glass stop
everything and say so, rather than run half the app. Children get SIGTERM if
ux-glass itself dies (PR_SET_PDEATHSIG), so nothing is left behind even on a crash.
"""

import ctypes
import fcntl
import os
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUNTIME = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "ux-glass")
LOCK = os.path.join(RUNTIME, "ux-glass.lock")

RESTART_DELAYS = (1, 2, 4)        # seconds; a 4th failure within FAIL_WINDOW gives up
FAIL_WINDOW = 60
STOP_GRACE = 3.0

PR_SET_PDEATHSIG = 1
_libc = ctypes.CDLL("libc.so.6", use_errno=True)   # loaded here: no dlopen after fork


def _die_with_parent():
    # Runs in the child between fork and exec. PDEATHSIG fires when the thread
    # that forked exits, so Service.start() must be called on the main thread.
    _libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM)


def single_instance():
    """Hold an exclusive lock for this process's lifetime. Returns the open
    file (keep it), or None if another ux-glass holds it."""
    f = open(LOCK, "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        return None
    f.seek(0)
    f.truncate()
    f.write(str(os.getpid()))
    f.flush()
    return f


def bluetooth_name(adapter="/org/bluez/hci0"):
    """The name the phone shows for this PC (the BlueZ adapter alias), or None."""
    try:
        r = subprocess.run(["busctl", "--system", "get-property", "org.bluez", adapter,
                            "org.bluez.Adapter1", "Alias"], capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = r.stdout.strip()                     # s "name"
    if r.returncode != 0 or not out.startswith('s "'):
        return None
    return out[3:-1] or None


def foreign_bridge():
    """PIDs of running bridges (python running uxhid.py), not editors or pagers."""
    pids = []
    for pid in foreign("uxhid.py"):
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                argv = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
        except OSError:
            continue
        if (argv and os.path.basename(argv[0]).startswith("python")
                and any(os.path.basename(a) == "uxhid.py" for a in argv[1:3])):
            pids.append(pid)
    return pids


def foreign(pattern, exact=False):
    """PIDs of processes matching pattern that ux-glass didn't start."""
    args = ["pgrep", "-x" if exact else "-f", pattern]
    r = subprocess.run(args, capture_output=True, text=True)
    me = os.getpid()
    return [int(p) for p in r.stdout.split() if int(p) != me]


class Service:
    def __init__(self, name, argv, log, on_change, label=None, stop_signal=signal.SIGTERM,
                 clean_exit_ends=False):
        self.name, self.argv, self.on_change = name, argv, on_change
        self.label = label or name
        self.clean_exit_ends = clean_exit_ends   # exit code 0 means "closed on purpose": state "ended"
        self.stop_signal = stop_signal
        os.makedirs(STATE, exist_ok=True)
        self.log_path = os.path.join(STATE, f"{name}.log")
        self.log = log
        self.proc = None
        self.failures = []            # monotonic times of unexpected exits
        self.restart_at = None
        self.state = "stopped"
        self.stopping = False

    def _set(self, state):
        if state != self.state:
            self.state = state
            self.on_change(self)

    def _rotate_log(self):
        # one log per run plus the previous one: the bridge logs every report
        if os.path.exists(self.log_path):
            os.replace(self.log_path, self.log_path + ".old")

    def restart(self, argv=None):
        """Stop and start again on purpose (e.g. new options): a fresh log, no failure counted."""
        self.stop()
        if argv is not None:
            self.argv = argv
        self.failures = []
        self.start()

    def start(self):
        self.stopping = False
        if not self.failures:
            self._rotate_log()            # a fresh run; restarts append to the same log
        out = open(self.log_path, "ab", buffering=0)
        out.write(f"\n--- {time.strftime('%F %T')} ux-glass starts {self.name} ---\n".encode())
        try:
            self.proc = subprocess.Popen(self.argv, stdout=out, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, preexec_fn=_die_with_parent,
                                         process_group=0)   # a terminal's Ctrl-C reaches only ux-glass
        except OSError as e:
            self.log(f"{self.name}: can't start: {e}")
            self.proc = None
            self._failed()
            return
        finally:
            out.close()
        self.restart_at = None
        self.log(f"{self.name}: started (pid {self.proc.pid})")
        self._set("running")

    def _failed(self):
        now = time.monotonic()
        self.failures = [t for t in self.failures if now - t < FAIL_WINDOW] + [now]
        n = len(self.failures)
        if n > len(RESTART_DELAYS):
            self._set("failed")
            return
        self.restart_at = now + RESTART_DELAYS[n - 1]
        self._set("restarting")

    def poll(self):
        """Call regularly. Notices exits and runs due restarts."""
        if self.proc is not None and self.proc.poll() is not None:
            code = self.proc.returncode
            self.proc = None
            if self.stopping:
                return
            if code == 0 and self.clean_exit_ends:
                self.log(f"{self.name}: exited normally")
                self._set("ended")
                return
            self.log(f"{self.name}: exited with {code}; see {self.log_path}")
            self._failed()
        if self.state == "restarting" and self.restart_at and time.monotonic() >= self.restart_at:
            self.start()

    def stop(self):
        self.stopping = True
        self.restart_at = None
        p = self.proc
        if p is not None and p.poll() is None:
            p.send_signal(self.stop_signal)
            try:
                p.wait(STOP_GRACE)
            except subprocess.TimeoutExpired:
                self.log(f"{self.name}: didn't stop in {STOP_GRACE:.0f} s, killing it")
                p.kill()
                p.wait()
        self.proc = None
        self._set("stopped")


def uxplay_argv():
    return ["uxplay"]


def bridge_argv(name=""):
    argv = [sys.executable, "-u", os.path.join(ROOT, "bridge", "uxhid.py"), "--mode", "all"]
    if name:
        argv += ["--name", name]
    return argv


# --- start on login (off by default) ---------------------------------------

AUTOSTART = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                         "autostart", "ux-glass.desktop")
LAUNCHER = os.path.join(ROOT, "bin", "ux-glass")
INSTALLED = os.path.expanduser("~/.local/bin/ux-glass")


def launcher():
    """The installed command if there is one (survives moving the checkout)."""
    return INSTALLED if os.path.exists(INSTALLED) else LAUNCHER


def desktop_entry(exec_path=None, autostart=False):
    exec_path = exec_path or launcher()
    lines = ["[Desktop Entry]", "Type=Application", "Name=ux-glass",
             "Comment=Mirror and drive your iPhone from this PC",
             f"Exec={exec_path}", "Icon=phone", "Terminal=false",
             "Categories=Utility;"]
    if autostart:
        lines.append("X-KDE-autostart-after=panel")
    return "\n".join(lines) + "\n"


def autostart_enabled():
    return os.path.exists(AUTOSTART)


def set_autostart(on):
    if on:
        os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
        with open(AUTOSTART, "w") as f:
            f.write(desktop_entry(autostart=True))
    elif os.path.exists(AUTOSTART):
        os.unlink(AUTOSTART)
