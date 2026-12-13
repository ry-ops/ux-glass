# uxtouch

Control an iPhone from a Linux PC through its UxPlay mirror window: click, type
and scroll in the mirror and it acts on the phone.

AirPlay only carries video from the phone, so the control path is Bluetooth: the
PC presents itself to the iPhone as a Bluetooth LE mouse and keyboard, and iOS
AssistiveTouch turns the pointer into taps.

| Part | Where | What it does |
|---|---|---|
| Bluetooth HID bridge | `spike/bthid/` | BLE HID-over-GATT peripheral via BlueZ D-Bus: keyboard, absolute and relative mouse. Driven over a local socket. |
| Input overlay | `uxtouch/` | Transparent window over the UxPlay mirror that maps clicks, wheel and keys to the bridge. |
| Docs | `docs/` | `SPEC.md` (intent and slices), `spike-findings.md` (what iOS accepts, measured accuracy). |

Runs against stock UxPlay (tested with 1.73 from apt) on KDE Plasma/Wayland with
BlueZ 5.85. iPhone setup: Settings > Accessibility > Touch > AssistiveTouch on,
then pair "uxtouch" in Bluetooth settings. See each folder's README to run it.

License: GPL-3.0 (see `LICENSE`).
