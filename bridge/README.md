# Bluetooth HID spike (Slice 1)

Question: can this PC drive the iPhone's AssistiveTouch pointer precisely over
Bluetooth, and does iOS accept an absolute pointing device?
**Answer: yes, with an absolute mouse.** See `docs/spike-findings.md`.

## Approach

Bluetooth **LE** HID over GATT (HOGP), served through BlueZ's D-Bus API
(`GattManager1`, `LEAdvertisingManager1`). It needs:

- no sudo,
- no change to `/etc/bluetooth/*.conf` or the `bluetooth.service` unit,
- no disabling of bluetoothd's `input` plugin (which Classic BR/EDR HID device
  mode would need, since that plugin owns L2CAP PSMs 17/19).

## Host changes

| Change | When | Revert |
|---|---|---|
| GATT application + LE advertisement (named after the PC's Bluetooth name, e.g. `m0n0`) registered with bluetoothd | only while `uxhid.py` runs | stop `uxhid.py` (Ctrl-C / SIGTERM unregisters both) |
| Bond with the iPhone stored by BlueZ in `/var/lib/bluetooth/<adapter>/<phone>` | after pairing | `bluetoothctl remove <phone-address>`; on the phone, Settings › Bluetooth › (this PC's name) › Forget This Device |
| Default pairing agent replaced by a Just Works agent: auto-accepts pairing and service authorization from **any** device | only with `--agent` (not used in the tests), only while running | stop `uxhid.py` |
| LE advertisement is discoverable to anyone nearby | while running | stop `uxhid.py` |
| Pairing also made a BR/EDR link; bluetoothd tried Hands-Free to the phone, which may offer the PC as an audio device | after pairing | as for the bond |

Nothing else on the host changes.

## Phone setup

1. Settings › Accessibility › Touch › AssistiveTouch: **on**. Without it iOS
   pairs and then ignores all pointer input.
2. Settings › Bluetooth: under Other Devices tap this PC's Bluetooth name (**m0n0**), then **Pair**.
   Afterwards the phone lists the PC under its Bluetooth name and reconnects by itself whenever
   `uxhid.py` starts, including after a mode change.

### If the phone is connected but clicks do nothing

First look at ux-glass's tray › Debugging…, or `hidctl.py status`: its `link=`
says which link the phone used to read the bridge. `LE` is right. `BR/EDR`
means the phone runs the HID service over classic Bluetooth: it turns every
input on, but iOS ignores the pointer, and the bridge log shows a `WARNING`.
Re-pair as below. (A name of its own, via `--name`, doesn't help here: an iPhone
that knows the PC keeps showing the PC's name, since both share one address.)

Every report in the bridge log says `(not subscribed)`, and the log shows no
`notify-on input-report-…` lines after the phone connects. Check the link type
with `hcitool con`: the bridge needs an `LE` link. If only an `ACL` (classic) link
is up, the phone is paired with the PC as a phone accessory (audio, calls), not
as ux-glass's keyboard and pointer. That pairing can come from pairing the phone
with the PC some other way, outside ux-glass. Re-pair:

1. On the phone: Settings › Bluetooth › ⓘ next to the PC › Forget This Device.
2. On the PC: `bluetoothctl remove <phone-address>`.
3. With ux-glass running, on the phone: Settings › Bluetooth › Other Devices ›
   the PC › Pair.

The bridge log then shows a `read report-map` and `notify-on input-report-1` to
`-4` within a few seconds. A working pairing shows up in the log as a device with a random
address, separate from the phone's own (classic) entry.

## Run

```
cd bridge
python3 uxhid.py --mode all          # keyboard + relative + absolute mouse + touch screen
python3 hidctl.py status             # shows which reports the phone subscribed to
```

Modes (`--mode`): `all`, `rel`, `abs`, `touch`. `--demo SECONDS` moves the
pointer in a square once the phone subscribes (visible self-test).
`uxhid.py` follows bluetoothd by bus name and tries to register again (with
retries) if bluetoothd restarts. That path is untested: bluetoothd hasn't
restarted since it was written.

## Commands (`hidctl.py`)

| Command | Report | Effect |
|---|---|---|
| `abs X Y [BTN]` / `abstap X Y` | absolute mouse | X, Y in 0..1 of the screen; **the precise way to point and tap** |
| `scroll N` | relative mouse (wheel) | +N towards the end of the content, −N towards the start |
| `pan N` | relative mouse (AC Pan, horizontal scroll) | added in Slice 2. Tested: `pan 5` moved one Home Screen page left; `pan -1` did nothing. Larger negative values are untested |
| `type TEXT` / `key NAME [gui]` / `homekey` | keyboard | US layout; `homekey` is Cmd+H |
| `kbd MODS [USAGE...]` | keyboard | raw state: modifier bits + up to 6 held HID usages (used by the overlay) |
| `release` | all | keyboard empty, absolute and relative buttons up |
| `move DX DY [STEP]` / `rel DX DY` | relative mouse | relative moves (iOS accelerates above 2 counts per report) |
| `home [tl\|tr\|bl\|br] [COUNT] [SIZE]` | relative mouse | pins the pointer in a corner |
| `goto X Y` / `tap X Y` / `calib ...` | relative mouse | open-loop positioning: home, then linear moves (slow) |
| `click` / `down` / `up` / `drag DX DY` | relative mouse | buttons |
| `touch X Y [TIP]` / `touchtap X Y` / `touchdrag X1 Y1 X2 Y2` | touch screen | this minimal descriptor: one touch-drag with AssistiveTouch on had no visible effect; tap untested with AssistiveTouch on |
| `interval MS` | — | delay between reports (4 ms drops reports; 12 ms is reliable) |

## Measuring on the mirror

- `mirrorshot.py OUT.png` captures only the UxPlay mirror window (KWin puts it
  on top, takes a full-screen shot, crops it, and deletes the full shot).
  `mirrorshot.py --release` clears the window's keep-above.
- `calibrate.py OUTDIR absgrid | grid | point X Y | x|y STEP REPORTS` measures
  the pointer's position from mirror captures (difference against a capture with
  the pointer parked bottom-right).

`logs/` holds the daemon logs of each test round. They're local only, not committed.
