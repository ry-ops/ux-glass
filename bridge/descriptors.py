"""HID report descriptors and report builders for the ux-glass Bluetooth LE HID bridge.

Each pointer flavour lives in its own top-level application collection with its
own report ID, so one report map can offer several and we can observe which
ones iOS actually acts on.

Report IDs:
  1  keyboard       input 8 bytes  [mods, 0, k1..k6]   output 1 byte (LEDs)
  2  relative mouse input 7 bytes  [buttons, dx16, dy16, wheel, pan]
  3  absolute mouse input 5 bytes  [buttons, x16, y16]          (0..32767)
  4  touch screen   input 7 bytes  [tip|inrange<<1, id, x16, y16, count]
"""

import struct

KEYBOARD = bytes([
    0x05, 0x01, 0x09, 0x06, 0xA1, 0x01,       # Generic Desktop / Keyboard / App
    0x85, 0x01,                               #   Report ID 1
    0x05, 0x07, 0x19, 0xE0, 0x29, 0xE7,       #   Keyboard page, modifiers E0..E7
    0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x08,
    0x81, 0x02,                               #   Input (Data,Var,Abs)  modifiers
    0x95, 0x01, 0x75, 0x08, 0x81, 0x01,       #   Input (Const)         reserved
    0x95, 0x05, 0x75, 0x01, 0x05, 0x08, 0x19, 0x01, 0x29, 0x05,
    0x91, 0x02,                               #   Output (Data,Var,Abs) LEDs
    0x95, 0x01, 0x75, 0x03, 0x91, 0x01,       #   Output (Const)        LED pad
    0x95, 0x06, 0x75, 0x08, 0x15, 0x00, 0x25, 0x65,
    0x05, 0x07, 0x19, 0x00, 0x29, 0x65,
    0x81, 0x00,                               #   Input (Data,Array)    keys
    0xC0,
])

REL_MOUSE = bytes([
    0x05, 0x01, 0x09, 0x02, 0xA1, 0x01,       # Generic Desktop / Mouse / App
    0x85, 0x02,                               #   Report ID 2
    0x09, 0x01, 0xA1, 0x00,                   #   Pointer / Physical
    0x05, 0x09, 0x19, 0x01, 0x29, 0x03,       #     Buttons 1..3
    0x15, 0x00, 0x25, 0x01, 0x95, 0x03, 0x75, 0x01, 0x81, 0x02,
    0x95, 0x01, 0x75, 0x05, 0x81, 0x03,       #     pad
    0x05, 0x01, 0x09, 0x30, 0x09, 0x31,       #     X, Y
    0x16, 0x01, 0x80, 0x26, 0xFF, 0x7F,       #     -32767..32767
    0x75, 0x10, 0x95, 0x02, 0x81, 0x06,       #     Input (Data,Var,Rel)
    0x09, 0x38,                               #     Wheel
    0x15, 0x81, 0x25, 0x7F, 0x75, 0x08, 0x95, 0x01, 0x81, 0x06,
    0x05, 0x0C, 0x0A, 0x38, 0x02,             #     Consumer / AC Pan (horizontal scroll)
    0x81, 0x06,                               #     same -127..127, 8 bits, 1 (globals carry over)
    0xC0,
    0xC0,
])

ABS_MOUSE = bytes([
    0x05, 0x01, 0x09, 0x02, 0xA1, 0x01,       # Generic Desktop / Mouse / App
    0x85, 0x03,                               #   Report ID 3
    0x09, 0x01, 0xA1, 0x00,                   #   Pointer / Physical
    0x05, 0x09, 0x19, 0x01, 0x29, 0x03,       #     Buttons 1..3
    0x15, 0x00, 0x25, 0x01, 0x95, 0x03, 0x75, 0x01, 0x81, 0x02,
    0x95, 0x01, 0x75, 0x05, 0x81, 0x03,       #     pad
    0x05, 0x01, 0x09, 0x30, 0x09, 0x31,       #     X, Y
    0x15, 0x00, 0x26, 0xFF, 0x7F,             #     0..32767
    0x75, 0x10, 0x95, 0x02, 0x81, 0x02,       #     Input (Data,Var,Abs)
    0xC0,
    0xC0,
])

TOUCH = bytes([
    0x05, 0x0D, 0x09, 0x04, 0xA1, 0x01,       # Digitizer / Touch Screen / App
    0x85, 0x04,                               #   Report ID 4
    0x09, 0x22, 0xA1, 0x02,                   #   Finger / Logical
    0x09, 0x42, 0x15, 0x00, 0x25, 0x01,       #     Tip Switch
    0x75, 0x01, 0x95, 0x01, 0x81, 0x02,
    0x09, 0x32, 0x81, 0x02,                   #     In Range
    0x95, 0x06, 0x81, 0x03,                   #     pad
    0x75, 0x08, 0x09, 0x51, 0x25, 0x7F,       #     Contact Identifier
    0x95, 0x01, 0x81, 0x02,
    0x05, 0x01, 0x26, 0xFF, 0x7F,             #     X, Y 0..32767
    0x75, 0x10, 0x95, 0x01,
    0x09, 0x30, 0x81, 0x02,
    0x09, 0x31, 0x81, 0x02,
    0xC0,
    0x05, 0x0D, 0x09, 0x54, 0x25, 0x7F,       #   Contact Count
    0x95, 0x01, 0x75, 0x08, 0x81, 0x02,
    0xC0,
])

# Which collections each mode puts in the report map. iOS caches the report map
# per bonded device but re-read it on reconnect in these tests (rounds 3 and 5
# changed mode with no re-pair). If a mode change ever isn't picked up, Forget
# the device on the phone and pair again.
MODES = {
    "all": (KEYBOARD, REL_MOUSE, ABS_MOUSE, TOUCH),
    "rel": (KEYBOARD, REL_MOUSE),
    "abs": (KEYBOARD, ABS_MOUSE),
    "touch": (KEYBOARD, TOUCH),
}

# (report id, report type) for each input report characteristic per collection.
REPORT_IDS = {KEYBOARD: 1, REL_MOUSE: 2, ABS_MOUSE: 3, TOUCH: 4}

ABS_MAX = 32767


def report_map(mode):
    return b"".join(MODES[mode])


def input_report_ids(mode):
    return [REPORT_IDS[c] for c in MODES[mode]]


def clamp(v, lo, hi):
    return max(lo, min(hi, int(v)))


def rel_mouse(buttons=0, dx=0, dy=0, wheel=0, pan=0):
    return struct.pack("<Bhhbb", buttons & 7, clamp(dx, -32767, 32767),
                       clamp(dy, -32767, 32767), clamp(wheel, -127, 127), clamp(pan, -127, 127))


def abs_mouse(buttons, x, y):
    """x, y normalised 0..1."""
    return struct.pack("<BHH", buttons & 7, clamp(x * ABS_MAX, 0, ABS_MAX),
                       clamp(y * ABS_MAX, 0, ABS_MAX))


def touch(tip, x, y, contact_id=0):
    """x, y normalised 0..1; tip True while the finger is down."""
    flags = (1 if tip else 0) | 0x02          # in range whenever we report
    return struct.pack("<BBHHB", flags, contact_id, clamp(x * ABS_MAX, 0, ABS_MAX),
                       clamp(y * ABS_MAX, 0, ABS_MAX), 1 if tip else 0)


def keyboard(mods=0, keys=()):
    keys = list(keys)[:6]
    return bytes([mods & 0xFF, 0] + keys + [0] * (6 - len(keys)))


# --- text to HID usage (US layout) ---------------------------------------
SHIFT = 0x02
_KEYS = {}
for i, c in enumerate("abcdefghijklmnopqrstuvwxyz"):
    _KEYS[c] = (0, 0x04 + i)
    _KEYS[c.upper()] = (SHIFT, 0x04 + i)
for i, c in enumerate("1234567890"):
    _KEYS[c] = (0, 0x1E + i)
for i, c in enumerate("!@#$%^&*()"):
    _KEYS[c] = (SHIFT, 0x1E + i)
_KEYS.update({
    "\n": (0, 0x28), "\t": (0, 0x2B), " ": (0, 0x2C),
    "-": (0, 0x2D), "_": (SHIFT, 0x2D), "=": (0, 0x2E), "+": (SHIFT, 0x2E),
    "[": (0, 0x2F), "{": (SHIFT, 0x2F), "]": (0, 0x30), "}": (SHIFT, 0x30),
    "\\": (0, 0x31), "|": (SHIFT, 0x31), ";": (0, 0x33), ":": (SHIFT, 0x33),
    "'": (0, 0x34), '"': (SHIFT, 0x34), "`": (0, 0x35), "~": (SHIFT, 0x35),
    ",": (0, 0x36), "<": (SHIFT, 0x36), ".": (0, 0x37), ">": (SHIFT, 0x37),
    "/": (0, 0x38), "?": (SHIFT, 0x38),
})

NAMED_KEYS = {
    "enter": 0x28, "esc": 0x29, "backspace": 0x2A, "tab": 0x2B, "space": 0x2C,
    "right": 0x4F, "left": 0x50, "down": 0x51, "up": 0x52,
}
MOD_GUI = 0x08                                # Cmd on iOS (Cmd+H = Home)


def text_to_keys(text):
    """Yield (mods, usage) per character; unknown characters are skipped."""
    for ch in text:
        if ch in _KEYS:
            yield _KEYS[ch]
