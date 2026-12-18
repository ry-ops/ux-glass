# ux-glass app (overlay)

Click, type, scroll and swipe in the UxPlay mirror window and have it act on
the iPhone.

A transparent, frameless, always-on-top window sits over the mirror window. A
KWin script (`kwin-follow.js`) keeps it there. The overlay owns the mouse and
keyboard over the mirror and sends them to the phone through the Bluetooth HID
bridge (`../bridge/uxhid.py`). The same process starts and watches UxPlay and
the bridge (`services.py`); see below.

In **frame mode** (the default), the mirror window looks like the phone while
ux-glass runs:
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
| **F2** | App Switcher (a middle click at the pointer, mapped once on the phone as below; tested 2026-12-13). Click empty space below the cards to leave it; Ctrl+H doesn't |

Clicks on the bezel are never sent to the phone. Keys are released on the
phone whenever the overlay loses focus.

**App Switcher setup (once).** iPhone has no keyboard shortcut for the App
Switcher, and a pointer swipe-up-and-hold from the bottom edge doesn't open it
either (both tested 2026-12-13). AssistiveTouch can map a mouse button to it
instead:
1. On the phone: Settings › Accessibility › Touch › AssistiveTouch › Pointer
   Devices › Devices › (your PC's Bluetooth name; Help shows it) › Customize Additional Buttons.
2. Press **F2** over the mirror when it asks for a button.
3. Choose App Switcher.

Another way that needs no setup: the AssistiveTouch menu, Device › More.

## Menu and keys

The phone icon in the panel tray opens the menu:
- Help: every key, in a window styled after the m0n0 theme;
- Settings… and Debugging… (the same window, see below);
- Step aside;
- Landscape;
- Reverse sideways swipe;
- Quit.

A left click on the icon opens the same menu, at the pointer. (It's a small
window that `kwin-follow.js` places there: Wayland doesn't let an app open a
popup menu from a tray click. Esc or a click elsewhere closes it.) Step aside
is in the menu, or Meta+Ctrl+U.

| Key | Action |
|---|---|
| Meta+Ctrl+U (global) | step the overlay aside, or bring it back |
| Ctrl+Alt+R | toggle portrait / landscape mapping |
| Ctrl+Alt+Q | quit (or click the ✕ on the frame's top edge) |

## Settings and debugging

Settings are saved in `~/.config/ux-glass/settings.json`. Command-line options
override them for one run; the tray toggles and Ctrl+Alt+R save to it too.

| Tab | What's in it |
|---|---|
| General | landscape, reverse sideways swipe, Ctrl as Cmd, start on login (at once); phone frame and phone aspect (next start) |
| Bluetooth | the advertised name (empty = the PC's Bluetooth name; Apply restarts the bridge), and the delay between reports (at once) |
| Debugging | a one-line verdict; the helpers' state; the phone's link (**LE** works, **classic BR/EDR** doesn't), device and which inputs it turned on; the paired and connected Bluetooth devices; the bridge log (without per-report lines unless asked). Buttons: Refresh, Test pointer (a circle, never a tap), Release keys, Restart bridge, Open logs folder, Copy diagnostics (for a bug report) |

When the link is classic, the tab shows the re-pair steps with the phone's
address filled in. The tab refreshes every 2 s while it's open.

Nothing is drawn over the screen except an error line when the bridge isn't
reachable. The close button sits in the bezel's top edge; with `--no-frame` it
sits in the window's top-right corner, over the mirror.

## Run

Phone: AssistiveTouch on, and paired with this PC. Then start ux-glass (menu
entry, or `ux-glass`; see the top-level README to install). It:
1. refuses to start if another ux-glass, or an UxPlay or bridge it didn't start,
   is running;
2. starts `uxplay` (stock, reading `~/.uxplayrc`) and the bridge
   (`bridge/uxhid.py --mode all`) as its children;
3. shows the overlay once the phone starts mirroring.

If a helper exits, ux-glass restarts it after 1, 2 and 4 s. A fourth failure
within a minute stops everything with a message naming the helper's log. The
tray's first menu line shows each helper's state. Quit (tray, or Ctrl+Alt+Q):
- releases any held keys on the phone;
- gives the mirror window back its title bar;
- stops the bridge, then UxPlay.

The children also die if ux-glass itself is killed.

Logs: `~/.local/state/ux-glass/uxplay.log` and `bridge.log`, one run each plus the previous run's `.old`. Closing UxPlay itself (exit code 0) ends ux-glass too.

Options:
- `--attach`: use an UxPlay and bridge that are already running, and don't
  start or stop them;
- `--no-frame`: leave the mirror window's title bar and size alone;
- `--landscape`;
- `--no-ctrl-as-cmd`;
- `--aspect W:H` (default 1320:2868, iPhone 17 Pro Max portrait);
- `--socket PATH`.

## Host changes

While ux-glass runs:

| Change | Revert |
|---|---|
| KWin script `ux-glass-follow` loaded (a filled-in copy in `$XDG_RUNTIME_DIR`) | unloaded on exit (Ctrl+Alt+Q, Quit, Ctrl-C, SIGTERM); after SIGKILL the next start replaces it, or `qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript ux-glass-follow` |
| Frame mode: the UxPlay window loses its title bar, is resized (a new mirror window opens at full screen height) and is kept above other windows while shown | restored on exit by a one-shot `ux-glass-restore` script. After SIGKILL: first unload `ux-glass-follow` (row above), or it re-frames the window; then Alt+F3 › More Actions › No Titlebar and Frame, untick Keep Above, and resize by hand. Starting ux-glass again after a SIGKILL records the framed size as the original, so its quit restores the title bar but not the old size |
| Global shortcut "ux-glass: step aside / back" (Meta+Ctrl+U) | KDE may keep its entry in `~/.config/kglobalshortcutsrc`. It's inert without the script; delete the `uxtouch-overlay-toggle` line to remove it (the id kept its old name so the key binding carried over) |
| Start on login (tray, off by default) | writes `~/.config/autostart/ux-glass.desktop`; untick to remove it |

`~/.uxplayrc` and UxPlay itself are never changed.

## Tests

```
QT_QPA_PLATFORM=offscreen python3 -m unittest test_overlay test_services test_settings -v
```

The tests run headless and cover:
- letterbox and bezel geometry;
- click, drag, wheel, pan and key translation;
- F1/F2;
- the Help contents;
- the bridge client's ordering and coalescing, against a stand-in socket;
- settings, the diagnostics verdicts and the Settings window, against a fake bridge (`test_settings`);
- the supervisor (`test_services`): start, stop, restart after a crash, giving
  up after repeated failures, a child that ignores SIGTERM, the single-instance
  lock and the login toggle, all with stand-in children.

They don't cover KWin following, frame mode on a real window, or the phone.
Those were checked live on 2026-12-13.

## Known limits

- Rotation isn't detected: switch with Ctrl+Alt+R or the menu.
- The phone keyboard layout is assumed to be US.
- Horizontal scroll needs several steps to change a page; a single step doesn't.
