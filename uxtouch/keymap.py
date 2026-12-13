"""Linux evdev key codes -> USB HID keyboard usages (page 0x07).

The overlay reads Qt's native scan code (evdev code + 8 on X11 and Wayland) so
keys are mapped by physical position, independent of the PC's layout setting.
"""

# evdev code: HID usage
EVDEV_TO_HID = {
    1: 0x29,                                   # Esc
    2: 0x1E, 3: 0x1F, 4: 0x20, 5: 0x21, 6: 0x22, 7: 0x23, 8: 0x24, 9: 0x25, 10: 0x26, 11: 0x27,  # 1..0
    12: 0x2D, 13: 0x2E, 14: 0x2A, 15: 0x2B,    # - = Backspace Tab
    16: 0x14, 17: 0x1A, 18: 0x08, 19: 0x15, 20: 0x17, 21: 0x1C, 22: 0x18, 23: 0x0C, 24: 0x12, 25: 0x13,  # q..p
    26: 0x2F, 27: 0x30, 28: 0x28,              # [ ] Enter
    30: 0x04, 31: 0x16, 32: 0x07, 33: 0x09, 34: 0x0A, 35: 0x0B, 36: 0x0D, 37: 0x0E, 38: 0x0F,  # a..l
    39: 0x33, 40: 0x34, 41: 0x35, 43: 0x31,    # ; ' ` \
    44: 0x1D, 45: 0x1B, 46: 0x06, 47: 0x19, 48: 0x05, 49: 0x11, 50: 0x10,  # z..m
    51: 0x36, 52: 0x37, 53: 0x38,              # , . /
    57: 0x2C, 58: 0x39,                        # Space CapsLock
    59: 0x3A, 60: 0x3B, 61: 0x3C, 62: 0x3D, 63: 0x3E, 64: 0x3F, 65: 0x40, 66: 0x41, 67: 0x42, 68: 0x43,  # F1..F10
    87: 0x44, 88: 0x45,                        # F11 F12
    86: 0x64,                                  # ISO \| (102nd key)
    96: 0x28,                                  # keypad Enter -> Enter
    102: 0x4A, 103: 0x52, 104: 0x4B, 105: 0x50, 106: 0x4F, 107: 0x4D, 108: 0x51, 109: 0x4E,  # Home Up PgUp Left Right End Down PgDn
    110: 0x49, 111: 0x4C,                      # Insert Delete
}

# evdev modifier codes -> HID modifier bits (left/right ctrl, shift, alt, gui)
EVDEV_MODIFIERS = {
    29: 0x01, 42: 0x02, 56: 0x04, 125: 0x08,   # left  Ctrl Shift Alt Meta
    97: 0x10, 54: 0x20, 100: 0x40, 126: 0x80,  # right Ctrl Shift Alt Meta
}

CTRL_BITS = 0x11
GUI_BITS = 0x88


def ios_modifiers(bits, ctrl_as_cmd=True):
    """PC Ctrl becomes iOS Cmd (GUI) by default, so Ctrl+C/V/A/Z/H/Space act
    like Cmd shortcuts on the phone. The Meta/Super key rarely reaches an app on
    KDE, which is why Ctrl is used."""
    if not ctrl_as_cmd:
        return bits
    left_ctrl, right_ctrl = bits & 0x01, bits & 0x10
    bits &= ~CTRL_BITS
    if left_ctrl:
        bits |= 0x08
    if right_ctrl:
        bits |= 0x80
    return bits
