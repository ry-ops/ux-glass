# ux-glass

Mirror your iPhone on a Linux PC and drive it from there: click, swipe, type and
scroll in the mirror window, and it happens on the phone.

AirPlay only carries video from the phone, so the control path is Bluetooth. The
PC presents itself to the iPhone as a Bluetooth LE mouse and keyboard, and iOS
AssistiveTouch turns the pointer into taps.

ux-glass is one app. It starts and watches the other pieces:
- stock **UxPlay** from apt, which receives the mirror (it reads your `~/.uxplayrc`);
- the **Bluetooth bridge**, which talks to the phone.

Over the mirror it lays a rounded, phone-shaped frame that owns the mouse and
keyboard. A tray icon holds the menu: Help, Settings, Debugging, step aside,
landscape, start on login, and Quit. Debugging shows whether the phone is
paired the way the pointer needs (Bluetooth LE), and how to fix it if not.

## Status and limits

Experimental: expect rough edges.
- **KDE Plasma 6 on Wayland only.** Following the mirror window, framing it and
  stepping aside are done with KWin scripts.
- **Tested on one iPhone** (17 Pro Max, iOS with AssistiveTouch) and one PC.
- **Not tested yet:** landscape with a rotated phone, and start on login.
- The phone's keyboard layout is assumed to be US.
- iOS ignores touch-screen input from Bluetooth devices, so everything goes
  through the AssistiveTouch pointer (see `docs/spike-findings.md`).

## Install

Needs: `uxplay`, `python3-pyqt6`, `python3-dbus` and `python3-gi`; KDE Plasma
on Wayland; BlueZ.

```
./install.sh            # ~/.local/bin/ux-glass and a menu entry; no sudo
./install.sh --remove   # undo
```

Then start **ux-glass** from the app menu, or run `ux-glass`.

Only one ux-glass runs at a time. It won't start while an UxPlay or bridge it
didn't start is running; quit those first.

## Phone setup, once

1. Settings › Accessibility › Touch › AssistiveTouch: on.
2. Pair the PC in Bluetooth settings. It shows under the PC's Bluetooth name.
3. For F2 = App Switcher, open AssistiveTouch › Pointer Devices › Devices ›
   (the PC's name) › Customize Additional Buttons, press F2 over the mirror,
   and choose App Switcher.

## Layout

| Folder | What it is |
|---|---|
| `overlay/` | The app: the overlay window, tray and Help (`overlay.py`, `ui.py`), the supervisor for UxPlay and the bridge (`services.py`), and the KWin script that keeps the overlay on the mirror. Keys and gestures are in `overlay/README.md`. |
| `bridge/` | The BLE HID-over-GATT peripheral, via BlueZ D-Bus: keyboard, absolute and relative mouse with horizontal scroll. It's driven over a local socket, and has its own test tools (`hidctl.py`, `mirrorshot.py`). |
| `bin/ux-glass` | The launcher. |
| `docs/` | `SPEC.md` (intent and slices); `spike-findings.md` (what iOS accepts, and the measured accuracy). |

Tested with UxPlay 1.73 from apt, KDE Plasma 6 on Wayland, BlueZ 5.85 and an
iPhone 17 Pro Max.

History: this started as "uxtouch". The Slice 1 and 2 commits are kept.

License: GPL-3.0 (see `LICENSE`).

ux-glass is not affiliated with or endorsed by Apple Inc. iPhone, AirPlay and
AssistiveTouch are trademarks of Apple Inc. UxPlay is a separate project
(https://github.com/FDH2/UxPlay).
