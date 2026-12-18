// KWin script for the ux-glass overlay. Loaded by overlay/overlay.py through
// org.kde.KWin /Scripting while the overlay runs; overlay.py fills in the
// __PLACEHOLDERS__ and unloads it on exit (then restores the mirror window).
//
// - keeps the overlay over the UxPlay mirror window ("GStreamer"), above it,
//   hidden when the mirror is minimised or gone, or while stepped aside;
// - frame mode (the default): removes the mirror's title bar and
//   sizes it to the phone's aspect (no black bars); the overlay is BEZEL px larger
//   on each side and draws a rounded bezel. Dragging the bezel moves the overlay
//   and the mirror follows it; resizing keeps the phone's aspect;
// - global shortcut Meta+Ctrl+U steps the overlay aside.
// - places the tray's left-click menu window at the pointer.
// It only changes these windows' geometry, border and visibility.

const OVERLAY_CAPTION = "ux-glass";
const ASPECT = __ASPECT__;     // phone width / height as shown in the mirror
const BEZEL = __BEZEL__;       // px of overlay around the mirror in frame mode
const FRAME = __FRAME__;       // true: borderless, aspect-exact mirror + bezel
const OVERLAY_PID = __PID__;   // the overlay process: a window titled "ux-glass" from anyone else is not it
const TAG = "__TAG__";         // per-run tag so overlay.py finds this run's lines
const MIN_H = 240;

let mirror = null;
let overlay = null;
let aside = false;
let applying = false;          // true while this script sets a geometry itself
let origSent = false;

function status(what) { print("UXOVL|" + what); }
function isMirror(w) { return w && w.resourceClass == "GStreamer"; }
function isOverlay(w) { return w && w.caption == OVERLAY_CAPTION && w.pid == OVERLAY_PID; }
const MENU_CAPTION = "ux-glass menu";
function isMenu(w) { return w && w.caption == MENU_CAPTION && w.pid == OVERLAY_PID; }

// The tray's left-click menu is a small window (Wayland won't open a popup from a
// tray click): put it at the pointer, opening up/left where the screen ends.
function placeMenu(w) {
    const c = workspace.cursorPos, g = w.frameGeometry;
    let area = null;
    try { area = workspace.clientArea(KWin.MaximizeArea, workspace.screenAt(c), workspace.currentDesktop); } catch (e) {}
    if (!area) try { area = workspace.clientArea(KWin.MaximizeArea, w); } catch (e) {}
    let x = c.x, y = c.y;
    if (area) {
        if (x + g.width > area.x + area.width) x = c.x - g.width;
        if (y + g.height > area.y + area.height) y = c.y - g.height;
        x = Math.min(Math.max(x, area.x), area.x + area.width - g.width);
        y = Math.min(Math.max(y, area.y), area.y + area.height - g.height);
    }
    setGeo(w, x, y, g.width, g.height);
    workspace.activeWindow = w;
    status("menu|" + geo(w.frameGeometry));
}
function geo(g) { return Math.round(g.x) + "," + Math.round(g.y) + "," + Math.round(g.width) + "," + Math.round(g.height); }
function interactive(w) { return w.move || w.resize; }

function setGeo(w, x, y, width, height) {
    applying = true;
    w.frameGeometry = { x: Math.round(x), y: Math.round(y), width: Math.round(width), height: Math.round(height) };
    applying = false;
}

// frame mode: borderless mirror whose content is exactly the phone's aspect
// first: a newly found mirror window opens at the full usable height (UxPlay's
// own default is small); after that the person's size is kept.
function fitMirror(first) {
    if (!FRAME || !mirror || mirror.minimized) return;
    if (interactive(mirror)) return;             // the person is moving it; fit once on finish
    if (!mirror.noBorder) mirror.noBorder = true;
    const g = mirror.frameGeometry;
    // keep the whole bezel on screen (within the usable area of the mirror's screen)
    let area = null;
    try { area = workspace.clientArea(KWin.MaximizeArea, mirror); } catch (e) {}
    let h = g.height;
    if (area && first === true) h = area.height - 2 * BEZEL;
    if (area) h = Math.min(h, area.height - 2 * BEZEL, (area.width - 2 * BEZEL) / ASPECT);
    const w = Math.round(h * ASPECT);
    let x = g.x + (g.width - w) / 2, y = g.y;
    if (area) {
        x = Math.min(Math.max(x, area.x + BEZEL), area.x + area.width - BEZEL - w);
        y = Math.min(Math.max(y, area.y + BEZEL), area.y + area.height - BEZEL - h);
    }
    if (Math.abs(w - g.width) > 1 || Math.abs(h - g.height) > 1 || Math.abs(x - g.x) > 1 || Math.abs(y - g.y) > 1)
        setGeo(mirror, x, y, w, h);
}

// overlay follows the mirror
function sync() {
    if (!overlay) return;
    const show = mirror && !mirror.minimized && !aside;
    overlay.minimized = !show;
    const front = show && FRAME;                 // the phone stays in front while ux-glass shows it
    if (FRAME && mirror && mirror.keepAbove !== front) mirror.keepAbove = front;
    if (!show) {
        status("hidden|" + (mirror ? (aside ? "aside" : "mirror-minimized") : "no-mirror"));
        return;
    }
    overlay.keepAbove = true;
    keepOverlayOnTop();
    if (interactive(overlay)) return;            // the user is dragging the bezel
    const g = mirror.clientGeometry;
    const b = FRAME ? BEZEL : 0;
    setGeo(overlay, g.x - b, g.y - b, g.width + 2 * b, g.height + 2 * b);
    status("geo|" + geo(g));
}

// the overlay must be over the mirror, or clicks go to UxPlay instead of the phone
function keepOverlayOnTop() {
    if (!overlay || !mirror || overlay.minimized) return;
    const st = workspace.stackingOrder;
    if (st.indexOf(overlay) < st.indexOf(mirror)) {
        workspace.raiseWindow(overlay);
        status("raised-overlay");
    }
}

// mirror follows the overlay while the user drags or resizes the bezel
function overlayChanged() {
    if (applying || !FRAME || !mirror || !overlay || !interactive(overlay)) return;
    const o = overlay.frameGeometry;
    const h = Math.max(MIN_H, o.height - 2 * BEZEL);
    setGeo(mirror, o.x + BEZEL, o.y + BEZEL, h * ASPECT, h);
}

let watched = [];              // windows we wait on: Wayland clients may set their class later

// fresh: the window is new (not one that existed when the script loaded), so a
// mirror gets the full-height default; at load the person's size is kept.
function track(w, fresh) {
    if (!w || w === mirror || w === overlay) return;
    if (isMenu(w)) {
        watched = watched.filter(function (x) { return x !== w; });
        placeMenu(w);
        return;
    }
    if (isMirror(w) && mirror) return;           // one mirror at a time; another is taken when it goes
    if (!isMirror(w) && !isOverlay(w)) {
        if (watched.indexOf(w) < 0) {
            watched.push(w);
            const again = function () { track(w, true); };
            if (w.windowClassChanged) w.windowClassChanged.connect(again);
            if (w.captionChanged) w.captionChanged.connect(again);
        }
        return;
    }
    watched = watched.filter(function (x) { return x !== w; });
    if (isMirror(w)) {
        mirror = w;
        if (!origSent) {                         // before any change, for the restore
            status("orig|" + TAG + "|" + geo(w.frameGeometry) + "|" + w.noBorder);
            origSent = true;
        }
        w.frameGeometryChanged.connect(function () { if (!applying) fitMirror(); sync(); });
        w.minimizedChanged.connect(function () { fitMirror(); sync(); });
        status("mirror-found");
        fitMirror(fresh === true);
    } else if (isOverlay(w)) {
        overlay = w;
        w.frameGeometryChanged.connect(overlayChanged);
        w.interactiveMoveResizeFinished.connect(function () { fitMirror(); sync(); });
        status("overlay-found");
    }
    sync();
}

const all = workspace.windowList ? workspace.windowList() : workspace.clientList();
for (const w of all) track(w, false);
workspace.windowAdded.connect(function (w) { track(w, true); });
if (workspace.stackingOrderChanged) workspace.stackingOrderChanged.connect(keepOverlayOnTop);
workspace.windowRemoved.connect(function (w) {
    if (w === mirror) {
        mirror = null;
        status("mirror-gone");
        // a restarted UxPlay's new window may already be here
        const now = workspace.windowList ? workspace.windowList() : workspace.clientList();
        for (const x of now) if (x !== w && isMirror(x)) { track(x, true); break; }
    }
    if (w === overlay) { overlay = null; status("overlay-gone"); }
    watched = watched.filter(function (x) { return x !== w; });
    sync();
});

// The id stays "uxtouch-overlay-toggle": KDE keeps the key binding on the id it first saw.
registerShortcut("uxtouch-overlay-toggle", "ux-glass: step aside / back", "Meta+Ctrl+U", function () {
    aside = !aside;
    status(aside ? "aside-on" : "aside-off");
    sync();
});
