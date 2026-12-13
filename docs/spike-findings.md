# Slice 1 spike findings: Bluetooth HID from this PC to the iPhone

Status: **answered** (2026-12-13), reviewed by dev-review (two blocking wording fixes applied, recheck passed).
Tool: `spike/bthid/`, now `bridge/` (see its README). Daemon logs per round are kept locally in
`bridge/logs/` (not committed; 3.5 MB, mostly per-report lines).

## Answer

**Yes, the PC can drive the iPhone precisely**, as a Bluetooth LE HID
keyboard + absolute mouse, with iOS AssistiveTouch on.

| Requirement (SPEC Slice 1) | Result |
|---|---|
| Pairs as BT HID, AssistiveTouch pointer moves | Yes: LE HID over GATT, Just Works pairing, pointer moves |
| iOS accepts an absolute pointing device? | **Absolute mouse: yes.** Touch screen (this minimal 1-finger digitizer): one touch-drag with AssistiveTouch on had no visible effect; touch tap not tested with AssistiveTouch on |
| "Tap at (x,y)" within ~1–2% of screen | **Max error 0.53%** over a 3×3 grid (absolute mouse), one run, one capture per point |
| Tap | Yes: absolute-mouse click pressed Notes' "Aa" button and its small close (X) button |
| Drag (scroll) | Scroll wheel scrolls both ways. A **slow** click-drag (steps ~150 ms apart, a 3–4 s stroke) did not scroll a note or swipe Home Screen pages; a fast drag is untested |
| Typed text | Yes: a sentence with capitals/punctuation, Enter, 30 lines |
| Host BT config changes recorded, normal devices keep working | No config change made; see "Host changes" |

Recommended approach for Slice 2: **absolute mouse (report 3) for pointing and
clicks, scroll wheel for scrolling, keyboard for text.** Map a mirror-window
click to phone fractions (0..1) and send one absolute report. No homing, no
calibration, no acceleration handling.

## Setup required on the phone

- **Settings › Accessibility › Touch › AssistiveTouch: on.** Without it, iOS
  pairs, subscribes to every report and then ignores all pointer input. That
  was the whole failure in rounds 1–2.
- Pair once with "uxtouch" in Settings › Bluetooth. Afterwards the phone lists
  the PC under its Bluetooth name (the adapter alias) and reconnects by itself whenever the
  daemon starts (~0.5 s), re-reading a changed report map without re-pairing.

## Approach and HID descriptor

BLE HID over GATT (HOGP) served by a user-space Python process through BlueZ's
D-Bus API (`GattManager1`, `LEAdvertisingManager1`). No sudo, no change to
`/etc/bluetooth`, bluetoothd's `input` plugin left enabled (Classic BR/EDR HID
device mode would have needed it disabled).

GATT: HID service 0x1812 (HID Information, Report Map with encrypt-read,
Control Point, Protocol Mode, one Input Report characteristic per report ID with
a Report Reference descriptor, keyboard LED Output Report) and Battery service
0x180F. Advertisement: 0x1812, appearance 0x03C0, name "uxtouch".

Report map (`bridge/descriptors.py`, mode `all`, 264 bytes with Slice 2's AC Pan):

| ID | Collection | Input report | iOS (AssistiveTouch on) |
|---|---|---|---|
| 1 | Keyboard (boot layout, LED output) | `[mods, 0, k1..k6]` | works |
| 2 | Mouse, relative X/Y 16-bit, wheel (Slice 2 added AC Pan: `[…, pan]`, 7 bytes) | `[buttons, dx, dy, wheel, pan]` | works |
| 3 | Mouse, **absolute** X/Y 0..32767 | `[buttons, x, y]` | **works, precise** |
| 4 | Touch Screen (digitizer), 1 finger, no Contact Count Maximum feature, no physical extents | `[tip/in-range, id, x, y, count]` | one touch-drag: no visible effect (tap untested with AssistiveTouch on) |

The absolute mouse is a Generic Desktop Mouse/Pointer with Logical Min 0, Max
32767 and Input (Data,Var,**Abs**). X/Y map to the full phone screen in its
current orientation (tested in portrait only).

## Measurements

### Absolute mouse accuracy (round 5, 13:19Z)

Pointer position measured in UxPlay mirror captures (pointer centroid relative
to the phone image), target vs actual, as fractions of screen width/height:

| target | error x | error y |
|---|---|---|
| (0.2, 0.2) | −0.0019 | −0.0018 |
| (0.5, 0.2) | −0.0039 | −0.0018 |
| (0.8, 0.2) | −0.0050 | −0.0018 |
| (0.2, 0.5) | −0.0019 | −0.0036 |
| (0.5, 0.5) | −0.0040 | −0.0036 |
| (0.8, 0.5) | −0.0050 | −0.0035 |
| (0.2, 0.8) | −0.0020 | −0.0053 |
| (0.5, 0.8) | −0.0038 | −0.0052 |
| (0.8, 0.8) | −0.0049 | −0.0051 |

All nine errors fit one scale (~0.994) closely. The measurement takes the phone's
width as its detected height × an assumed 1179/2556, so a height-detection error
shows up as exactly this kind of equal scale on both axes. That makes a
measurement artefact likely, but this method can't separate it from a true
error. Resolution: the phone image was ~680 mirror pixels tall, so 1 pixel is
~0.15% of the screen height. This was one run with one capture per point; it
wasn't repeated. The phone, reported afterwards, is an iPhone 17 Pro
Max: 1320×2868 px, 440×956 pt (iOS version not recorded). The measurement
assumed aspect 1179/2556, which is 0.2% wider than the real 1320/2868, so the
grid numbers stand to within that. The relative mouse's 393×852 pt was wrong
(the phone is 440×956 pt); its pt-per-count figure is therefore in those
assumed units, not real points.
Real targets agree at a coarser level: Notes' close (X) button, about 10% of the
screen width, was hit on the first try, which confirms ≤~5%, not 0.5%.

### Relative mouse (for the record; not recommended)

- iOS acceleration depends on **counts per report**: linear at ≤2 counts per
  report (~0.212 pt per count, ~1,850 counts per screen width), faster above
  (4 counts → 2.2×, 8 counts → 3.5× per count). Report rate doesn't change it.
- Open-loop "home to top-left (pinned 18 pt from both edges), then one diagonal
  move at 2 counts per report" reached the 3×3 grid within 0.3% vertically and
  up to 2.2% horizontally (12 ms grid, 13:16–13:18Z). The first grid (13:13Z)
  ran at 4 ms and undershot; see the next point. `goto` now moves X then Y to
  avoid the diagonal overshoot, but that axis-separated version **was never
  run**.
- Reports sent every 4 ms are dropped on the way (long moves undershoot by up to
  19%). 12 ms is reliable, so a far target takes ~19 s at 2 counts per report.
  **Too slow and fragile for interactive use.**

### Other observations

- The AssistiveTouch pointer **is rendered in the AirPlay mirror** (a small
  grey dot, distinct from the AssistiveTouch menu button). Slice 2 could use it
  for visual feedback or verification.
- Scroll wheel: +N scrolls toward the end of the content, −N toward the start
  (iOS natural scrolling); 15 notches ≈ 9 lines of Notes body text.
- Cmd+H (keyboard) goes to the Home Screen.

## Rounds (chronological, for the record)

1. 12:04–12:28Z, mode `all`: phone paired and bonded over LE and subscribed to
   all four reports, then also connected over BR/EDR (identity
   `<phone-address>`). **12:25:59Z: bluetoothd (BlueZ 5.85-4ubuntu0.5)
   segfaulted** (`strlen` ← `dbus_connection_get_object_path_data`); systemd
   restarted it and the bond was lost. The UxPlay mirror froze around then; the
   person fixed it by reconnecting Screen Mirroring.
2. 12:29–12:36Z, mode `all`: re-paired, no crash, **no effect from any input**
   (AssistiveTouch was off). An earlier relayed "pointer appeared" was wrong;
   the person corrected it.
3. 12:36–12:47Z, mode `rel` + `--demo`: with AssistiveTouch turned on (~12:46Z)
   the pointer moved in the demo square (mirror captures) and the person saw it.
4. 12:47–12:55Z, mode `rel`: Cmd+H works; relative gain measured. Stopped when
   the phone auto-locked.
5. 13:12–13:23Z, phone unlocked and untouched, empty note open: relative grid,
   then mode `all`: absolute grid, taps, typing, scroll, touch screen, drags.

## Host changes

| Change | Status | Revert |
|---|---|---|
| GATT application + LE advertisement, registered by `uxhid.py` | only while it runs | stop `uxhid.py` |
| BlueZ bond with the iPhone (`<phone-address>`) in `/var/lib/bluetooth` | kept | `bluetoothctl remove <phone-address>`; phone: Forget this PC in Bluetooth settings |
| bluetoothd config / unit / plugins | **unchanged** | — |

No other device was paired with the PC, so none lost its pairing when bluetoothd
crashed. Test aids during sessions (all reverted): keepAbove on the UxPlay window
(`mirrorshot.py --release`) and moving it to the screen's left edge (desktop
notifications covered it), then back to where the person had it. Mirror captures
were deleted after each session.

## Risks and open questions for Slice 2

- **bluetoothd crash** (round 1): happened once, right after the first bond, while
  the phone also connected over BR/EDR. It hasn't recurred in ~1 h of connected
  use and ~8 daemon starts. Cause unknown (the core dump is root-only). The
  crashing frame (`dbus_connection_get_object_path_data`) is in D-Bus object-path
  handling, and this GATT app is a D-Bus client of bluetoothd, so an app-related
  trigger isn't excluded. The daemon now follows bluetoothd by name and tries to
  register again after a restart. **That path is untested**: bluetoothd hasn't
  restarted since the change.
- **AssistiveTouch must stay on.** Its floating menu button sits on screen and
  can intercept clicks over it. It can be hidden or set to Idle Opacity in
  AssistiveTouch settings.
- **No swipe gesture yet.** A slow click-drag with the mouse neither scrolled a
  note nor swiped Home Screen pages. Candidates: a fast click-drag (~16 ms
  steps, no hold before moving), a fuller digitizer descriptor (Contact Count
  Maximum, physical extents), horizontal scroll (AC Pan usage), AssistiveTouch
  custom gestures, keyboard shortcuts (Cmd+H, Cmd+Space). Needs a test.
- Only portrait, the Home Screen, App Library, Notes and Settings were exercised.
  Landscape mapping (rotation) is untested.
- The mirror and Bluetooth share one Intel Wi-Fi/Bluetooth combo chip. One mirror freeze was
  seen during round 1; no link to Bluetooth is established.
- Mode `all` still includes the touch-screen collection, which had no visible
  effect in the one test. Slice 2 can drop it (mode `abs` plus the wheel, or
  `all` minus report 4), unless a fuller digitizer turns out to give swipes.
- **Exposure while the bridge runs.** The advertisement is LE-discoverable to
  anyone nearby. With `--agent` (never used in these tests), pairing and service
  authorization from *any* device are accepted automatically. Both matter for an
  always-on bridge.
- **Pairing also made a BR/EDR link.** The journal at 12:26:34Z shows bluetoothd
  trying Hands-Free to the phone, so the phone may offer this PC as an audio
  device.
