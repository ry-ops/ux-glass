# uxtouch — control an iPhone from this Linux PC through the UxPlay mirror window

## Intent

The person mirrors their iPhone to this PC with UxPlay (AirPlay) and wants to
interact with the phone from the PC: click / drag / type in the mirror window and
have it act on the phone. Personal project; private for now.

AirPlay is video-only (phone -> PC). The control path must be Bluetooth: the PC
presents itself to the iPhone as a Bluetooth HID mouse + keyboard, and iOS
AssistiveTouch turns pointer input into taps/swipes.

Two parts:
1. **Input overlay** (chosen 2026-12-13, Slice 2) — a transparent, always-on-top
   window over the stock UxPlay mirror window owns the mouse/keyboard input there
   and maps window coordinates to phone-screen coordinates (letterbox, rotation).
   KDE Wayland doesn't let another process observe input in UxPlay's window, but an
   overlay that receives the input itself doesn't need to. A **UxPlay fork** that
   captures input inside UxPlay stays the later option, only if the overlay falls short.
2. **BT HID bridge** — make the PC a paired Bluetooth mouse+keyboard for the iPhone
   and translate mapped events into HID reports.

## Host facts (verified 2026-12-13)

- Tested on: Ubuntu 26.04, KDE Plasma 6 on Wayland, an Intel laptop with an Intel
  Wi-Fi/Bluetooth combo card, BlueZ 5.85, UxPlay 1.73 from apt, iPhone 17 Pro Max.
- UxPlay needed software decoding there (`avdec` in `~/.uxplayrc`); VA-API froze.
- Launching UxPlay from an agent shell needs the desktop session environment
  (WAYLAND_DISPLAY, DBUS_SESSION_BUS_ADDRESS, XDG_SESSION_TYPE from plasmashell);
  without it the window stopped refreshing.
- Upstream: https://github.com/FDH2/UxPlay (GPL-3.0). ux-glass is GPL-3.0 too.

## Repository

Decision 2026-12-13: a **standalone** project (first named uxtouch, now
ux-glass), not a UxPlay fork. GPL-3.0. It holds only its own code (bridge,
overlay, docs) and runs against stock UxPlay from apt with the user's
`~/.uxplayrc` unchanged; no UxPlay source in it. Forking UxPlay stays an option
for later.

## Slice 1 — spike: can the PC drive the iPhone pointer precisely? (do this first)

Nothing in UxPlay changes until this answers.

Done when, with the person pairing and observing the phone:
- The PC pairs with the iPhone as a BT HID device and the AssistiveTouch pointer moves.
- Answered with evidence: does iOS accept an **absolute** pointing device
  (digitizer/touch or absolute mouse descriptor)? If yes, a command "tap at (x,y)"
  lands within ~1-2% of screen size of the target.
- If no: a relative-mode strategy (home pointer to a corner, then move with known
  scaling; iOS Tracking Speed set low / acceleration accounted for) achieves the
  same accuracy, or the measured error is reported honestly.
- A tap, a drag (scroll), and typed text work on the phone.
- Findings in `docs/spike-findings.md`: approach chosen, HID descriptor used, BlueZ
  setup needed (e.g. input-plugin conflicts, SDP record), accuracy measured, risks.
- Any host Bluetooth config changes are recorded with how to revert them; the
  person's normal Bluetooth devices must keep working.

The person must do the physical parts (pairing prompts, iPhone settings, reporting
where a tap landed). Ask them through the human channel with exact steps; batch asks.

## Slice 2 — input overlay over the UxPlay window

Chosen over the fork after Slice 1 (docs/spike-findings.md). An overlay window
covers the mirror's content area and follows it (KWin script), with a toggle to
step aside. Pointer and clicks go out as the absolute mouse (0.5% measured), the
wheel as scroll, keys as keyboard reports, with common Cmd shortcuts. Known gaps
from Slice 1: iOS ignores the touch-screen device and doesn't treat mouse drags as
swipes. Done when the user can click, type and scroll in the mirror window and it acts
on the phone. See `overlay/README.md`. Since then it is one app, ux-glass (see the top-level README).

## Out of scope

AirPlay protocol changes, Android, publishing/releasing, macOS/Windows support.
