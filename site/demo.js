// The live demo: a mock ux-glass mirror window that answers the mouse and keyboard the way
// overlay/overlay.py does, and logs the exact line it would send the bridge and the Bluetooth
// report the bridge would send the phone. Everything stays in this page; nothing is sent anywhere.
// The key tables come from overlay/keymap.py (site/build.py writes them into data attributes, and
// site/test_site.py checks they match), so the bytes shown are the bytes ux-glass sends.
(() => {
  const box = document.querySelector("[data-demo]");
  if (!box) return;
  const d = document, M = box.querySelector(".mirror"), scr = M.querySelector(".scr");
  const dot = M.querySelector(".dot"), rip = M.querySelector(".rip"), log = box.querySelector(".log");
  const home = M.querySelector('[data-page="home"]'), note = M.querySelector('[data-page="notes"]');
  const txt = note.querySelector(".txt");
  const keys = JSON.parse(box.dataset.keys), mods = JSON.parse(box.dataset.mods);
  const hit = box.dataset.notes.split(",").map(Number);
  const MAX = 32767, HOVER_MS = 1000 / +box.dataset.hz;
  let buttons = 0, held = [], modBits = 0, last = [0.5, 0.5], wheel = [0, 0], fresh = true, live = null, t0 = 0;

  const hex = a => a.map(b => (b & 255).toString(16).padStart(2, "0")).join(" ");
  const u16 = v => [v & 255, v >> 8 & 255];
  const s16 = v => u16(v < 0 ? v + 65536 : v);
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, Math.trunc(v)));
  const absRep = (b, x, y) => [b & 7, ...u16(clamp(x * MAX, 0, MAX)), ...u16(clamp(y * MAX, 0, MAX))];
  const relRep = (w, p) => [0, ...s16(0), ...s16(0), w & 255, p & 255];
  // keymap.ios_modifiers: PC Ctrl is sent as iOS Cmd (left 0x01 -> 0x08, right 0x10 -> 0x80)
  const ios = m => (m & ~0x11) | (m & 1 ? 8 : 0) | (m & 16 ? 128 : 0);
  const kbdRep = () => [ios(modBits), 0, ...held.slice(0, 6), ...Array(6 - Math.min(6, held.length)).fill(0)];

  const row = (line, rep, why) => {
    if (fresh) { log.textContent = ""; fresh = false; }
    const li = d.createElement("li");
    li.innerHTML = '<span class="ln"></span><span class="rp"></span>' + (why ? '<span class="why"></span>' : "");
    li.children[0].innerHTML = "<i>→ bridge</i> ";
    li.children[0].append(line);
    if (rep) { li.children[1].innerHTML = "<b>→ phone</b> "; li.children[1].append(rep); }
    if (why) li.children[2].textContent = why;
    log.prepend(li);
    while (log.children.length > 40) log.lastChild.remove();
    return li;
  };
  const abs = (x, y, b, why) => {
    const xs = x.toFixed(4), ys = y.toFixed(4);
    return row(`abs ${xs} ${ys} ${b}`, "report 3 · " + hex(absRep(b, +xs, +ys)), why);
  };
  const kbd = why => row("kbd " + [ios(modBits), ...held.slice(0, 6)].join(" "), "report 1 · " + hex(kbdRep()), why);

  const show = p => { home.hidden = p !== "home"; note.hidden = p !== "notes"; };
  const onNotes = (x, y) => !home.hidden && x >= hit[0] && x <= hit[2] && y >= hit[1] && y <= hit[3];
  const place = (x, y) => {
    last = [x, y];
    M.classList.add("on");
    dot.style.left = rip.style.left = x * 100 + "%";
    dot.style.top = rip.style.top = y * 100 + "%";
  };
  const ripple = () => { box.classList.remove("play"); void rip.offsetWidth; box.classList.add("play"); rip.classList.remove("go"); void rip.offsetWidth; rip.classList.add("go"); };
  const tap = (x, y) => {
    ripple();
    if (onNotes(x, y)) { show("notes"); return "AssistiveTouch taps Notes, and it opens"; }
    return "AssistiveTouch taps";
  };

  // The screen inside the bezel, as a fraction: only the phone's picture is sent, never the bezel.
  const at = e => {
    const r = scr.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
    return [x, y, x >= 0 && x <= 1 && y >= 0 && y <= 1];
  };
  M.addEventListener("pointermove", e => {
    const [x, y, inside] = at(e);
    if (!inside && !buttons) return;
    const cx = Math.min(1, Math.max(0, x)), cy = Math.min(1, Math.max(0, y));
    place(cx, cy);
    if (performance.now() - t0 < HOVER_MS && live) return;
    t0 = performance.now();
    const xs = cx.toFixed(4), ys = cy.toFixed(4);
    const line = `abs ${xs} ${ys} ${buttons}`, rep = "report 3 · " + hex(absRep(buttons, +xs, +ys));
    if (live && log.firstChild === live) {            // hover: only the latest move is sent
      live.children[0].lastChild.textContent = line;
      live.children[1].lastChild.textContent = rep;
    } else {
      live = row(line, rep, buttons ? "dragging" : `pointer moves (at most ${box.dataset.hz} a second)`);
    }
  });
  const bit = e => ({ 0: 1, 2: 2, 1: 4 })[e.button] || 0;
  M.addEventListener("pointerdown", e => {
    const [x, y, inside] = at(e);
    M.focus({ preventScroll: true });
    if (!inside) return row("(nothing)", "", "the bezel moves the window; it never reaches the phone");
    e.preventDefault();
    M.setPointerCapture(e.pointerId);
    place(x, y);
    live = null;
    abs(x, y, buttons, "position first");
    buttons |= bit(e);
    abs(x, y, buttons, e.button === 2 ? "AssistiveTouch secondary button" : e.button === 1 ? "middle button: App Switcher, once set up" : "press");
  });
  M.addEventListener("pointerup", e => {
    if (!buttons) return;
    const b = bit(e), [x, y] = last;
    buttons &= ~b;
    live = null;
    abs(x, y, buttons, b === 1 ? tap(x, y) : "release");
  });
  M.addEventListener("contextmenu", e => e.preventDefault());
  M.addEventListener("wheel", e => {
    e.preventDefault();
    const k = e.deltaMode === 1 ? 40 : e.deltaMode === 2 ? 800 : 1.2;
    wheel[0] -= e.deltaX * k; wheel[1] -= e.deltaY * k;      // Qt's angleDelta: 120 a notch
    const sx = Math.trunc(wheel[0] / 120), sy = Math.trunc(wheel[1] / 120);
    wheel[0] -= sx * 120; wheel[1] -= sy * 120;
    live = null;
    if (sy) row(`scroll ${-sy}`, `report 2 × ${Math.abs(sy)} · ` + hex(relRep(-sy > 0 ? 1 : -1, 0)), "one wheel step each, 30 ms apart");
    if (sx) row(`pan ${-sx}`, `report 2 × ${Math.abs(sx)} · ` + hex(relRep(0, -sx > 0 ? 1 : -1)), "sideways: AC Pan");
  }, { passive: false });

  const F1 = "F1", F2 = "F2";
  const homekey = () => {
    row("homekey", "report 1 · " + hex([8, 0, 11, 0, 0, 0, 0, 0]) + " , then " + hex(Array(8).fill(0)), "Cmd+H: the Home Screen");
    show("home");
  };
  const appSwitcher = () => {
    const [x, y] = last;
    abs(x, y, 4, "F2: middle click at the pointer");
    abs(x, y, 0, "AssistiveTouch opens the App Switcher, once set up");
  };
  M.addEventListener("keydown", e => {
    if (e.code === "Tab" && !e.ctrlKey && !e.metaKey) return;  // Tab leaves the demo
    e.preventDefault();
    if (e.code === F1 || e.code === F2) { if (!e.repeat) (e.code === F1 ? homekey : appSwitcher)(); return; }
    if (e.code in mods) { modBits |= mods[e.code]; kbd(); return; }
    const u = keys[e.code];
    if (u == null || held.includes(u)) return;              // autorepeat: iOS repeats held keys itself
    held.push(u);
    const ctrl = modBits & 0x11;
    let why = "";
    if (ctrl && e.code === "KeyH") { why = "Ctrl+H is sent as Cmd+H: the Home Screen"; show("home"); }
    else if (ctrl) why = "Ctrl is sent as Cmd";
    else if (!note.hidden && e.key.length === 1) txt.textContent += e.key;
    else if (!note.hidden && e.code === "Backspace") txt.textContent = txt.textContent.slice(0, -1);
    else if (!note.hidden && e.code === "Enter") txt.textContent += "\n";
    kbd(why);
  });
  M.addEventListener("keyup", e => {
    if (e.code === F1 || e.code === F2 || e.code === "Tab") return;
    if (e.code in mods) { modBits &= ~mods[e.code]; kbd(); return; }
    const u = keys[e.code], i = held.indexOf(u);
    if (i < 0) return;
    held.splice(i, 1);
    kbd();
  });
  M.addEventListener("blur", () => {                     // never leave keys or buttons held
    if (held.length || modBits || buttons) { held = []; modBits = 0; buttons = 0; row("release", "every key and button let go", "the window lost focus"); }
  });

  // Buttons for touch screens and keyboards: the same events, made for you.
  const tapNotes = () => {
    const x = (hit[0] + hit[2]) / 2, y = (hit[1] + hit[3]) / 2;
    show("home"); place(x, y); live = null;
    abs(x, y, 0, "position first"); abs(x, y, 1, "press"); abs(x, y, 0, tap(x, y));
  };
  let typing = false;
  const typeLine = async () => {
    if (typing) return;
    typing = true;
    if (note.hidden) tapNotes();
    for (const ch of box.dataset.line) {
      const code = ch === " " ? "Space" : ch === "." ? "Period" : "Key" + ch.toUpperCase();
      const shift = ch !== ch.toLowerCase();
      if (shift) modBits |= mods.ShiftLeft;
      held = [keys[code]]; kbd(); txt.textContent += ch;
      held = []; modBits = 0; kbd();
      await new Promise(r => setTimeout(r, 70));
    }
    typing = false;
  };
  box.querySelectorAll("[data-do]").forEach(b => b.addEventListener("click", () => {
    const what = b.dataset.do;
    if (what === "tap") tapNotes();
    else if (what === "type") typeLine();
    else if (what === "home") homekey();
    else if (what === "scroll") row("scroll 3", "report 2 × 3 · " + hex(relRep(1, 0)), "one wheel step each, 30 ms apart");
    else if (what === "clear") { log.textContent = ""; txt.textContent = ""; show("home"); M.classList.remove("on"); }
  }));
})();
