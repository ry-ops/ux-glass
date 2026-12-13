# uxtouch overlay (Slice 2)

Click, type, scroll and swipe in the UxPlay mirror window and have it act on
the iPhone.

A transparent, frameless, always-on-top window sits over the mirror window. A
KWin script (`kwin-follow.js`) keeps it there. The overlay owns the mouse and
keyboard over the mirror and sends them to the phone through the Bluetooth HID
bridge from Slice 1 (`spike/bthid/uxhid.py`).

In **frame mode** (the default), the mirror window looks like the phone while
uxtouch runs:
- it has no title bar;
- it is sized to the phone's exact aspect, so there are no black bars;
- a slim rounded bezel in the m0n0 ink colours gives it the iPhone's rounded
  screen corners;
- drag the bezel to move it, or drag the bezel's bottom-right corner to resize
  it (the aspect is kept);
- on quit, the title bar and the original geometry come back.

| On the PC | On the iPhone |
|---|---|
| move the mouse over the screen | AssistiveTouch pointer follows (absolute mouse, ~0.5% accuracy) |
| left click | tap |
| right click | AssistiveTouch secondary button |
| quick click-drag sideways, no pause first | swipe between pages (tested on the phone, both ways) |
| click, hold, then drag | drag: select text, move icons |
| wheel / two-finger scroll up-down | scroll |
| two-finger swipe sideways | horizontal scroll (AC Pan). The bridge changed a Home Screen page with it; the trackpad path through the overlay is untested, and the direction may need "Reverse sideways swipe" |
| typing | keyboard, keys by physical position (US layout on the phone) |
| Ctrl+C / V / X / A / Z / H / Space | Cmd+… (PC Ctrl is sent as iOS Cmd) |
| **F1** | Home Screen (sends Cmd+H; tested on the phone) |
| **F2** | App Switcher (a middle click at the pointer, mapped once on the phone as below; done and tested on ry-ops's phone 2026-12-13). Click empty space below the cards to leave it; Ctrl+H doesn't |

Clicks on the bezel are never sent to the phone. Keys are released on the
phone whenever the overlay loses focus.

**App Switcher setup (once).** iPhone has no keyboard shortcut for the App
Switcher, and a pointer swipe-up-and-hold from the bottom edge doesn't open it
either (both tested 2026-12-13). AssistiveTouch can map a mouse button to it
instead:
1. On the phone: Settings › Accessibility › Touch › AssistiveTouch › Pointer
   Devices › Devices › m0n0 (the PC's Bluetooth name) › Customize Additional Buttons.
2. Press **F2** over the mirror when it asks for a button.
3. Choose App Switcher.

Another way that needs no setup: the AssistiveTouch menu, Device › More.

## Menu and keys

The phone icon in the panel tray opens the menu:
- Help: every key, in a window styled after the m0n0 theme;
- Step aside;
- Landscape;
- Reverse sideways swipe;
- Quit.

A left click on the icon steps aside or comes back.

| Key | Action |
|---|---|
| Meta+Ctrl+U (global) | step the overlay aside, or bring it back |
| Ctrl+Alt+R | toggle portrait / landscape mapping |
| Ctrl+Alt+Q | quit |

Nothing is drawn over the screen except an error line when the bridge isn't
reachable.

## Run

Phone: AssistiveTouch on, paired with this PC, UxPlay mirroring.

```
cd spike/bthid && python3 -u uxhid.py --mode all      # the bridge, one copy only
cd uxtouch && python3 overlay.py                       # the overlay
```

Options:
- `--no-frame`: leave the mirror window's title bar and size alone;
- `--landscape`;
- `--no-ctrl-as-cmd`;
- `--aspect W:H` (default 1320:2868, iPhone 17 Pro Max portrait);
- `--socket PATH`.

## Host changes

While the overlay runs:

| Change | Revert |
|---|---|
| KWin script `uxtouch-overlay-follow` loaded (a filled-in copy in `$XDG_RUNTIME_DIR`) | unloaded on exit (Ctrl+Alt+Q, Quit, Ctrl-C, SIGTERM); after SIGKILL the next start replaces it, or `qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript uxtouch-overlay-follow` |
| Frame mode: the UxPlay window loses its title bar and is resized | restored on exit by a one-shot `uxtouch-overlay-restore` script. After SIGKILL: first unload `uxtouch-overlay-follow` (row above), or it re-frames the window; then Alt+F3 › More Actions › No Titlebar and Frame, and resize by hand. Starting uxtouch again after a SIGKILL records the framed size as the original, so its quit restores the title bar but not the old size |
| Global shortcut "uxtouch: overlay on/off" (Meta+Ctrl+U) | KDE may keep its entry in `~/.config/kglobalshortcutsrc`. It's inert without the script; delete the `uxtouch-overlay-toggle` line to remove it |

`~/.uxplayrc` and UxPlay itself are never changed.

## Tests

```
QT_QPA_PLATFORM=offscreen python3 -m unittest test_overlay -v
```

The tests run headless and cover:
- letterbox and bezel geometry;
- click, drag, wheel, pan and key translation;
- F1/F2;
- the Help contents;
- the bridge client's ordering and coalescing, against a stand-in socket.

They don't cover KWin following, frame mode on a real window, or the phone.
Those were checked live on 2026-12-13.

## Known limits

- Rotation isn't detected: switch with Ctrl+Alt+R or the menu.
- The phone keyboard layout is assumed to be US.
- Horizontal scroll needs several steps to change a page; a single step doesn't.
