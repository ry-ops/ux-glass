"""ux-glass settings: a small JSON file in ~/.config/ux-glass/settings.json.

Command-line options still win for the run they are given on; the file holds
what the Settings window (and the tray toggles) chose.
"""

import json
import os

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "ux-glass")
PATH = os.path.join(CONFIG_DIR, "settings.json")

DEFAULTS = {
    "landscape": False,          # map the mirror as a landscape phone
    "pan_reversed": False,       # reverse sideways two-finger swipes
    "ctrl_as_cmd": True,         # send PC Ctrl as iOS Cmd
    "frame": True,               # phone frame around the mirror (applies on next start)
    "aspect": "1320:2868",       # phone screen W:H in portrait (applies on next start)
    "bt_name": "",               # advertised Bluetooth name; "" = this PC's name (restarts the bridge)
    "report_interval_ms": 12,    # delay between HID reports (4 ms drops reports)
}


def parse_aspect(text):
    """'W:H' -> W/H, or ValueError."""
    w, h = (float(v) for v in str(text).split(":"))
    if w <= 0 or h <= 0:
        raise ValueError("aspect sides must be positive")
    return w / h


class Settings:
    def __init__(self, path=PATH):
        self.path = path
        self.values = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
        except (OSError, ValueError):
            return                                   # missing or unreadable: defaults
        if isinstance(data, dict):
            for k, v in data.items():
                if k in DEFAULTS and isinstance(v, type(DEFAULTS[k])):
                    self.values[k] = v

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.values, f, indent=2)
            f.write("\n")
        os.replace(tmp, self.path)

    def __getitem__(self, key):
        return self.values[key]

    def set(self, key, value):
        """Store one value and write the file. Returns True if it changed."""
        if key not in DEFAULTS:
            raise KeyError(key)
        if self.values[key] == value:
            return False
        self.values[key] = value
        self.save()
        return True
