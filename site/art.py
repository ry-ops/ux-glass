"""Inline SVG art for the ux-glass site.

Every scene tells the story ux-glass's own docs tell, with their words and numbers: the iPhone
mirrors to the PC over AirPlay, which only carries video; the PC answers over Bluetooth LE as a
mouse and keyboard; iOS AssistiveTouch turns the pointer into taps. The click, the socket line, the
report bytes, the gestures, the frame, the measured errors and the restart delays all come from
the code and docs through site/source.py.

Real objects keep fixed colours in both themes (site/uxglass.css, scoped under .art): the iPhone is
a black phone with its own home screen and Notes, the mirror's frame wears the m0n0 ink colours
overlay/ui.py uses, the PC's desktop is a Plasma desktop. Only labels, links and marks follow the
page's theme.

Motion rule, from the ry-ops family: every scene moves once, when it scrolls into view, then holds
still. One shared timeline per scene: every SMIL animation waits with begin="indefinite", site.js
starts them all at once, and the choreography lives in each animation's keyTimes. Each element's
base attributes are its final frame, so reduced motion, "Pause motion", no JavaScript, print,
Safari quirks and the still render all show the finished picture. No CSS transform ever touches an
element that carries an SVG transform attribute (the mr-robot bug).
"""

from __future__ import annotations

import re
import textwrap
from html import escape
from pathlib import Path

import source as S

HERE = Path(__file__).parent

# --- ry-ops mark and small icons (shared with every ry-ops site) ----------------------------------

RYOPS_PATH = re.search(r' d="([^"]+)"', (HERE / "ry-ops.svg").read_text()).group(1)
RYOPS_BOX = "0 0 163.493 180.469"


def ryops(cls: str = "mark", title: str = "") -> str:
    label = f'role="img" aria-label="{escape(title)}"' if title else 'aria-hidden="true"'
    return f'<svg class="{cls}" viewBox="{RYOPS_BOX}" {label} focusable="false"><path fill="currentColor" d="{RYOPS_PATH}"/></svg>'


SUN = (
    '<svg class="sun ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/>'
    '<path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/></svg>'
)
MOON = '<svg class="moon ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>'
STAR = (
    '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.5 9.7l5.9-.9z"/></svg>'
)
DOWN = (
    '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<path d="M12 4v11M7 10.5l5 5 5-5M5 20h14"/></svg>'
)
PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M8 5.5v13l10-6.5z"/></svg>'

INK = S.ink()          # the m0n0 ink colours, from overlay/ui.py
PW, PH = S.aspect()     # the phone's pixels, from overlay/overlay.py's default --aspect
SW = 100.0              # phone-screen drawing units: 100 wide, the phone's own aspect tall
SH = round(SW * PH / PW, 2)


def svg(w: float, h: float, cls: str, tid: str, title: str, desc: str, body: str) -> str:
    return (
        f'<svg class="art {cls}" viewBox="0 0 {w} {h}" role="img" aria-labelledby="{tid}-t {tid}-d" '
        f'xmlns="http://www.w3.org/2000/svg"><title id="{tid}-t">{escape(title)}</title>'
        f'<desc id="{tid}-d">{escape(desc)}</desc>{body}</svg>'
    )


DEFS = (
    '<svg class="defs" width="0" height="0" aria-hidden="true" focusable="false"><defs>'
    '<marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    '<path d="M1 1.5L8.5 5L1 8.5" fill="none" stroke="context-stroke" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></marker>'
    '<linearGradient id="wall" x1="0" y1="0" x2=".35" y2="1"><stop offset="0" stop-color="#2c5560"/>'
    '<stop offset=".55" stop-color="#1d3640"/><stop offset="1" stop-color="#14232b"/></linearGradient>'
    '<linearGradient id="desk" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#d9e3e6"/><stop offset="1" stop-color="#c3d2d7"/></linearGradient>'
    "</defs></svg>"
)


# --- One shared timeline -------------------------------------------------------------------------

def _k(t: float) -> str:
    return f"{min(max(t, 0), 1):.4f}".rstrip("0").rstrip(".") or "0"


def at(attr: str, frames: list[tuple[float, str]], dur: str, *, ease: bool = False, tag: str = "animate", extra: str = "") -> str:
    """A step on a scene's single timeline: frames are (time 0..1, value); the first frame is
    pinned at 0 and the last held to 1. Between frames it moves linearly, or eased with ease."""
    if frames[0][0] > 0:
        frames = [(0.0, frames[0][1])] + frames
    if frames[-1][0] < 1:
        frames = frames + [(1.0, frames[-1][1])]
    kt = ";".join(_k(t) for t, _ in frames)
    vals = ";".join(v for _, v in frames)
    n = len(frames) - 1
    mode = (f'calcMode="spline" keySplines="{";".join(["0.35 0 0.25 1"] * n)}"' if ease else 'calcMode="linear"')
    return (f'<{tag} begin="indefinite" attributeName="{attr}" values="{vals}" keyTimes="{kt}" '
            f'dur="{dur}" {mode} fill="freeze" {extra}/>')


def move(frames: list[tuple[float, float, float]], dur: str) -> str:
    """A translate on the timeline: (time, dx, dy); the last frame should be 0 0, the base."""
    return at("transform", [(t, f"{x:g} {y:g}") for t, x, y in frames], dur, ease=True,
              tag="animateTransform", extra='type="translate"')


def show(t: float, dur: str, *, fade: float = 0.012) -> str:
    """Hidden until t, then shown: the base (final) frame is opacity 1."""
    return at("opacity", [(0, "0"), (t, "0"), (t + fade, "1")], dur)


def hide(t: float, dur: str, *, fade: float = 0.012) -> str:
    """Shown until t, then gone: the base (final) frame is opacity 0."""
    return at("opacity", [(0, "1"), (t, "1"), (t + fade, "0")], dur)


def blink(t0: float, t1: float, dur: str) -> str:
    """Shown only between t0 and t1: the base (final) frame is opacity 0."""
    return at("opacity", [(0, "0"), (t0, "0"), (t0 + 0.004, "1"), (t1, "1"), (t1 + 0.004, "0")], dur)


def ripple(x: float, y: float, t: float, dur: str, *, r0: float = 2, r1: float = 12, span: float = 0.08, cls: str = "ripple") -> str:
    """A tap: a ring that grows and fades from t. Hidden in the final frame."""
    return (f'<circle class="{cls}" cx="{x:g}" cy="{y:g}" r="{r1:g}" opacity="0">'
            + at("r", [(0, f"{r0:g}"), (t, f"{r0:g}"), (t + span, f"{r1:g}")], dur)
            + at("opacity", [(0, "0"), (t, "0"), (t + 0.004, "1"), (t + span, "0")], dur)
            + "</circle>")


def pulse(d: str, t0: float, t1: float, dur: str, *, r: float = 5, cls: str = "pulse") -> str:
    """One dot that runs path d from t0 to t1, then goes."""
    return (f'<circle class="{cls}" r="{r:g}" opacity="0">{blink(t0, t1, dur)}'
            f'<animateMotion begin="indefinite" dur="{dur}" path="{d}" keyPoints="0;0;1;1" '
            f'keyTimes="0;{_k(t0)};{_k(t1)};1" calcMode="linear" fill="freeze"/></circle>')


def ticks(items: list[tuple[float, str, str]], y: float, x0: float, x1: float, dur: str) -> str:
    """A baseline of steps that light in turn: (time, value, label)."""
    n = len(items)
    xs = [x0 + (x1 - x0) * i / (n - 1) for i in range(n)]
    out = [f'<path class="tickline" d="M{x0:g} {y:g}H{x1:g}"/>']
    for (t, val, label), x in zip(items, xs):
        anchor = "start" if x == x0 else "end" if x == x1 else "middle"
        out.append(
            f'<circle class="tickring" cx="{x:g}" cy="{y:g}" r="7"/>'
            f'<circle class="tickdot" cx="{x:g}" cy="{y:g}" r="4">{show(t, dur)}</circle>'
            f'<text class="tickval" x="{x:g}" y="{y - 16:g}" text-anchor="{anchor}">{show(t, dur)}{escape(val)}</text>'
            f'<text class="ticklabel" x="{x:g}" y="{y + 24:g}" text-anchor="{anchor}">{escape(label)}</text>')
    return "".join(out)


# --- The phone's screen, in 100 x SH units -------------------------------------------------------

# Home Screen icons: four columns, five rows, then the dock. Fixed colours: a phone is a phone.
TILE, COLS, ROW0, ROWSTEP = 16, (10, 32, 54, 76), 30, 27
TILES = ["#5b8def", "#f2f1ec", "#64c08a", "#ef7d57",
         "#a58bd8", "#f3c74a", "#58b6d9", "#e8e6e1",
         "#7d8a96", "#f09bb4", "#4fae9b", "#d9a25e",
         "#6f78d9", "#cfd5dc", "#e0605f", "#9fc76b",
         "#57a0a8", "#b88bd6", "#f2b061", "#8aa1b8"]
NOTES_AT = (1, 1)  # column, row of the Notes icon: its centre is CLICK on the screen
DOCK = ["#64c08a", "#5b8def", "#f2f1ec", "#ef7d57"]


def _tile(x: float, y: float, c: str, *, notes: bool = False, s: float = TILE) -> str:
    r = s * 0.24
    if notes:  # Notes: a white page with a yellow band and ruled lines
        return (f'<rect x="{x:g}" y="{y:g}" width="{s:g}" height="{s:g}" rx="{r:g}" fill="#fbfaf5"/>'
                f'<path d="M{x:g} {y + r:g}a{r:g} {r:g} 0 0 1 {r:g} -{r:g}h{s - 2 * r:g}a{r:g} {r:g} 0 0 1 {r:g} {r:g}v{s * 0.12:g}h-{s:g}z" fill="#f3c74a"/>'
                f'<path d="M{x + 3:g} {y + s * 0.52:g}h{s - 6:g}M{x + 3:g} {y + s * 0.7:g}h{s - 6:g}M{x + 3:g} {y + s * 0.86:g}h{s - 9:g}" stroke="#d8d4ca" stroke-width=".8"/>')
    return f'<rect x="{x:g}" y="{y:g}" width="{s:g}" height="{s:g}" rx="{r:g}" fill="{c}"/>'


def notes_centre() -> tuple[float, float]:
    c, r = NOTES_AT
    return COLS[c] + TILE / 2, ROW0 + r * ROWSTEP + TILE / 2


def home(*, page2: bool = False, labels: bool = True) -> str:
    """The iPhone's Home Screen: wallpaper, status bar, a 4 x 5 grid, page dots and the dock."""
    out = [f'<rect width="{SW:g}" height="{SH:g}" fill="url(#wall)"/>',
           '<text class="sbar" x="12" y="12.5">9:41</text>',
           '<path class="sbar" d="M78 9.5h1.4v2.5H78zM80.6 8.6H82v3.4h-1.4zM83.2 7.8h1.4v4.2h-1.4z"/>'
           '<rect class="sbarb" x="87" y="8" width="8" height="4" rx="1.2"/>']
    for i, col in enumerate(TILES):
        c, r = i % 4, i // 4
        x, y = COLS[c], ROW0 + r * ROWSTEP
        notes = (c, r) == NOTES_AT and not page2
        tint = col if not page2 else TILES[(i * 7 + 3) % len(TILES)]
        out.append(_tile(x, y, tint, notes=notes))
        if labels:
            out.append(f'<rect x="{x + 3:g}" y="{y + TILE + 3:g}" width="{TILE - 6:g}" height="1.6" rx=".8" fill="#ffffff" opacity=".55"/>')
    dot = (46, 50) if not page2 else (50, 46)
    out.append(f'<circle cx="{dot[0]}" cy="173" r="1.3" fill="#fff"/><circle cx="{dot[1]}" cy="173" r="1.3" fill="#fff" opacity=".45"/>')
    out.append(f'<rect x="6" y="{SH - 31:g}" width="88" height="24" rx="8" fill="#ffffff" opacity=".18"/>')
    for i, col in enumerate(DOCK):
        out.append(_tile(COLS[i], SH - 27, col))
    out.append(f'<rect x="34" y="{SH - 4.2:g}" width="32" height="1.4" rx=".7" fill="#fff" opacity=".8"/>')
    return "".join(out)


def notes(words: list[tuple[str, str]] | None = None) -> str:
    """Notes, open on a new note. words is [(word, animation)]; each word is its own <tspan> so it
    can arrive on the timeline as it's typed."""
    words = words or [(w, "") for w in TYPED]
    spans = []
    for i, (w, anim) in enumerate(words):
        sep = " " if i else ""
        spans.append(f'<tspan>{anim}{escape(sep + w)}</tspan>')
    return (
        f'<rect width="{SW:g}" height="{SH:g}" fill="#fbfaf7"/>'
        '<text class="sbar dark" x="12" y="12.5">9:41</text>'
        '<path d="M78 9.5h1.4v2.5H78zM80.6 8.6H82v3.4h-1.4zM83.2 7.8h1.4v4.2h-1.4z" fill="#1c1c1e"/>'
        '<rect x="87" y="8" width="8" height="4" rx="1.2" fill="none" stroke="#1c1c1e" stroke-width=".6"/>'
        '<path d="M9 21.5l-2.6-2.8 2.6-2.8" fill="none" stroke="#d9a200" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>'
        '<text class="napp acc" x="11" y="21.4">Notes</text><text class="napp acc b" x="93" y="21.4" text-anchor="end">Done</text>'
        '<text class="nmeta" x="50" y="33" text-anchor="middle">14 December 2026 at 09:41</text>'
        '<text class="ntitle" x="8" y="47">From my PC</text>'
        f'<text class="nbody" x="8" y="59">{"".join(spans)}</text>'
        '<rect class="caret" x="8" y="62.5" width=".7" height="6" fill="#d9a200"/>'
        f'<path d="M0 {SH - 16:g}H{SW:g}" stroke="#e8e5dd" stroke-width=".6"/>'
        f'<circle cx="86" cy="{SH - 8:g}" r="3.6" fill="none" stroke="#d9a200" stroke-width=".9"/>'
        f'<rect x="34" y="{SH - 4.2:g}" width="32" height="1.4" rx=".7" fill="#1c1c1e"/>'
    )


TYPED = ["Typed", "on", "my", "PC."]


def assistive_button(x: float = 81, y: float = 148, s: float = 13) -> str:
    """AssistiveTouch's floating menu button: a translucent rounded square with rings."""
    cx, cy = x + s / 2, y + s / 2
    return (f'<g class="atbtn"><rect x="{x:g}" y="{y:g}" width="{s:g}" height="{s:g}" rx="{s * 0.28:g}" fill="#000" opacity=".5"/>'
            f'<circle cx="{cx:g}" cy="{cy:g}" r="{s * 0.33:g}" fill="#fff" opacity=".28"/>'
            f'<circle cx="{cx:g}" cy="{cy:g}" r="{s * 0.24:g}" fill="#fff" opacity=".42"/>'
            f'<circle cx="{cx:g}" cy="{cy:g}" r="{s * 0.15:g}" fill="#fff" opacity=".9"/></g>')


def pointer_dot(r: float = 2.8) -> str:
    """The AssistiveTouch pointer, the small grey dot the mirror shows too."""
    return f'<circle r="{r:g}" fill="#8e8e93" fill-opacity=".92" stroke="#fff" stroke-opacity=".75" stroke-width=".6"/>'


def screen(pid: str, body: str, *, rx: float = 13) -> str:
    """Screen content clipped to the iPhone's rounded corners, in 100 x SH units."""
    return (f'<clipPath id="{pid}"><rect width="{SW:g}" height="{SH:g}" rx="{rx:g}"/></clipPath>'
            f'<g clip-path="url(#{pid})">{body}</g>')


def iphone(x: float, y: float, k: float, content: str) -> str:
    """The iPhone at x, y: its screen is 100 x SH units scaled by k, the body around it."""
    w, h = SW * k, SH * k
    b = 5.5 * k
    return (
        f'<g class="iphone">'
        f'<ellipse class="shadow" cx="{x + w / 2:g}" cy="{y + h + b + 10:g}" rx="{w * 0.52:g}" ry="{6 + k * 2:g}"/>'
        f'<rect class="phside" x="{x - b - 2:g}" y="{y + h * 0.17:g}" width="3" height="{h * 0.06:g}" rx="1.4"/>'
        f'<rect class="phside" x="{x - b - 2:g}" y="{y + h * 0.26:g}" width="3" height="{h * 0.1:g}" rx="1.4"/>'
        f'<rect class="phside" x="{x + w + b - 1:g}" y="{y + h * 0.24:g}" width="3" height="{h * 0.14:g}" rx="1.4"/>'
        f'<rect class="phbody" x="{x - b:g}" y="{y - b:g}" width="{w + 2 * b:g}" height="{h + 2 * b:g}" rx="{17 * k + b:g}"/>'
        f'<g transform="translate({x:g} {y:g}) scale({k:g})">{content}'
        f'<rect x="{SW / 2 - 14:g}" y="4.5" width="28" height="8.4" rx="4.2" fill="#050505"/></g>'
        "</g>"
    )


def framed(x: float, y: float, k: float, content: str, *, close: bool = True) -> str:
    """The mirror window in frame mode: the phone's picture in a slim rounded bezel in the m0n0 ink
    colours (overlay/ui.py), the close button in the bezel's top edge, the resize grip in its corner."""
    bz = S.bezel()
    w, h = SW * k, SH * k
    b = bz["bezel"] * k / 3.2  # the app's 14 px bezel, at this drawing's scale
    r = bz["corner"] * (w + 2 * b)
    cl = ""
    if close:
        cd = max(bz["close_d"] * k / 2.4, 6)
        cl = (f'<circle cx="{x + w / 2:g}" cy="{y - b / 2:g}" r="{cd / 2:g}" fill="{INK["G2"]}"/>'
              f'<path d="M{x + w / 2 - cd * .2:g} {y - b / 2 - cd * .2:g}l{cd * .4:g} {cd * .4:g}m0 -{cd * .4:g}l-{cd * .4:g} {cd * .4:g}" stroke="{INK["TEXT"]}" stroke-width="{max(.9, k * .5):g}" stroke-linecap="round"/>')
    grip = (f'<path d="M{x + w + b * .55:g} {y + h - b * 1.2:g}q0 {b * 1.7:g} -{b * 1.75:g} {b * 1.75:g}" '
            f'fill="none" stroke="{INK["G5"]}" stroke-width="{max(1, k * .55):g}" stroke-linecap="round"/>')
    return (
        f'<g class="framed"><rect class="fshadow" x="{x - b:g}" y="{y - b + 6:g}" width="{w + 2 * b:g}" height="{h + 2 * b:g}" rx="{r:g}"/>'
        f'<rect x="{x - b:g}" y="{y - b:g}" width="{w + 2 * b:g}" height="{h + 2 * b:g}" rx="{r:g}" fill="{INK["BG"]}" stroke="{INK["G3"]}" stroke-width="1"/>'
        f'<g transform="translate({x:g} {y:g}) scale({k:g})">{content}</g>{cl}{grip}</g>'
    )


def cursor(x: float, y: float, anim: str = "", *, s: float = 1.0, cls: str = "cursor") -> str:
    """The PC's mouse pointer, its tip at x, y. anim moves it on the timeline (a translate whose
    last frame is 0 0)."""
    return (f'<g transform="translate({x:g} {y:g}) scale({s:g})"><g class="{cls}">{anim}'
            '<path d="M0 0v17.5l4.4-4.1 3 6.7 3.1-1.4-3-6.6h6z" fill="#fff" stroke="#111" stroke-width="1.2" stroke-linejoin="round"/></g></g>')


# --- The PC: a monitor showing a Plasma desktop ----------------------------------------------------

def monitor(x: float, y: float, w: float, h: float, desk: str, *, panel_icon: bool = True) -> str:
    """A monitor whose screen (inner w x h at x, y) shows a Plasma desktop with its panel along the
    bottom, the ux-glass phone icon in the tray."""
    b = 10
    ph = 18
    tray = ""
    if panel_icon:
        tx, ty = x + w - 58, y + h - ph / 2
        tray = (f'<g class="trayicon"><rect x="{tx - 3.5:g}" y="{ty - 6:g}" width="7" height="12" rx="1.8" fill="none" stroke="#e6e4e4" stroke-width="1.1"/>'
                f'<circle cx="{tx:g}" cy="{ty + .8:g}" r="1.2" fill="#e6e4e4"/></g>')
    return (
        f'<g class="monitor">'
        f'<path class="stand" d="M{x + w / 2 - 16:g} {y + h + b:g}l-6 34h44l-6 -34z"/>'
        f'<rect class="standbase" x="{x + w / 2 - 62:g}" y="{y + h + b + 33:g}" width="124" height="7" rx="3.5"/>'
        f'<rect class="bezelpc" x="{x - b:g}" y="{y - b:g}" width="{w + 2 * b:g}" height="{h + 2 * b:g}" rx="12"/>'
        f'<clipPath id="mon{int(x)}{int(y)}"><rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="3"/></clipPath>'
        f'<g clip-path="url(#mon{int(x)}{int(y)})"><rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="url(#desk)"/>'
        f'{desk}'
        f'<rect x="{x:g}" y="{y + h - ph:g}" width="{w:g}" height="{ph:g}" fill="#232629" opacity=".94"/>'
        f'<circle cx="{x + 14:g}" cy="{y + h - ph / 2:g}" r="5" fill="none" stroke="#e6e4e4" stroke-width="1.3"/>'
        f'<rect x="{x + 30:g}" y="{y + h - ph + 4:g}" width="20" height="10" rx="2" fill="#e6e4e4" opacity=".25"/>'
        f'<rect x="{x + 56:g}" y="{y + h - ph + 4:g}" width="20" height="10" rx="2" fill="#e6e4e4" opacity=".25"/>'
        f'{tray}<text class="clock" x="{x + w - 10:g}" y="{y + h - ph / 2 + 3.5:g}" text-anchor="end">09:41</text></g>'
        "</g>"
    )


# --- Hero: click the mirror, the phone taps --------------------------------------------------------

HERO_T = "6.4s"
T_AIR0, T_AIR1 = 0.03, 0.13                 # the first frames arrive over AirPlay
T_MOVE0, T_MOVE1 = 0.16, 0.34               # the PC's pointer crosses the mirror to Notes
T_CLICK = 0.40                              # click
T_BT1 = 0.50                                # report 3 reaches the phone: AssistiveTouch taps
T_OPEN = 0.53                               # Notes opens on the phone
T_MIRROR = 0.63                             # ... and in the mirror, one AirPlay frame later
T_TYPE = [0.70, 0.76, 0.82, 0.88]           # each typed word reaches the phone
T_LAG = 0.045                               # the mirror shows it one frame later
T_DONE = 0.95


def _words(lag: float, dur: str) -> list[tuple[str, str]]:
    return [(w, show(t + lag, dur)) for w, t in zip(TYPED, T_TYPE)]


def _screen_story(pid: str, dur: str, *, lag: float) -> str:
    """Home Screen until Notes opens (at T_OPEN on the phone, T_MIRROR in the mirror), then the
    note, typed a word at a time."""
    t_open = T_OPEN if lag == 0 else T_MIRROR
    return screen(pid,
                  f'<g opacity="0">{hide(t_open, dur)}{home()}</g>'
                  f'<g>{show(t_open, dur)}{notes(_words(lag, dur))}</g>')


def hero_click() -> tuple[str, str]:
    """The socket line and report 3's bytes for the hero's click on Notes."""
    nx, ny = notes_centre()  # the Notes icon, as a fraction of the screen
    x, y = round(nx / SW, 4), round(ny / SH, 4)   # the line carries 4 decimals; the bridge reads the line
    return f"abs {x:.4f} {y:.4f} 1", S.abs_report(1, x, y)


def hero_key() -> tuple[str, str]:
    """The overlay's line and report 1's bytes for the first typed key, T held with Shift."""
    km = S.keymap()
    usage = km.EVDEV_TO_HID[20]  # evdev 20 is T
    mods = km.ios_modifiers(km.EVDEV_MODIFIERS[42])  # left Shift
    return f"kbd {mods} {usage}", S.kbd_report(mods, [usage])


def spaced(hexs: str) -> str:
    return " ".join(hexs[i:i + 2] for i in range(0, len(hexs), 2))


HERO_DESC = (
    "An iPhone on the left mirrors its Home Screen to a Linux PC over AirPlay, video only. On the PC, "
    "the mirror sits in a rounded, phone-shaped frame. The PC's pointer moves to Notes in the mirror "
    "and clicks; the click goes back to the phone over Bluetooth LE as an absolute mouse report, the "
    "AssistiveTouch pointer on the phone taps Notes, and Notes opens on the phone and then in the "
    "mirror. Typing on the PC writes Typed on my PC. into the note on the phone."
)


def hero(*, narrow: bool = False) -> str:
    t = HERO_T
    nx, ny = notes_centre()
    line, rep = hero_click()
    kline, krep = hero_key()
    if narrow:
        w, h = 440, 660
        pk, mk = 1.2, 1.0                       # phone and mirror scale
        px, py = 296, 156                       # phone screen origin
        mx, my = 40, 164                        # mirror screen origin, on a slice of desktop
        mon = (f'<rect class="deskcard" x="14" y="124" width="152" height="296" rx="14"/>'
                f'<text class="cap" x="90" y="108" text-anchor="middle">on your PC</text>'
                f'<text class="cap" x="356" y="108" text-anchor="middle">on your iPhone</text>')
        air = "M280 214 C 250 194 210 194 178 212"
        bt = "M178 330 C 210 350 250 350 280 332"
        labels = (f'<text class="lane air" x="229" y="186" text-anchor="middle">AirPlay</text>'
                  f'<text class="lane bt" x="229" y="378" text-anchor="middle">Bluetooth</text>')
        tk = ticks([(T_AIR1, "AirPlay", "mirrored"), (T_CLICK, "click", "on the PC"), (T_OPEN, "tap", "on the phone")],
                   560, 40, 400, t)
    else:
        w, h = 1040, 540
        pk, mk = 1.2, 1.04
        px, py = 80, 92
        mx, my = 762, 86
        mon = monitor(580, 50, 410, 300, "")
        air = "M222 150 C 360 92 520 92 728 150"
        bt = "M728 266 C 520 326 360 326 222 266"
        labels = (f'<text class="lane air" x="400" y="96" text-anchor="middle">AirPlay · video only</text>'
                  f'<text class="lane bt" x="400" y="336" text-anchor="middle">Bluetooth LE · mouse and keys</text>'
                  f'<g>{show(T_CLICK + .01, t)}<text class="mono cap" x="400" y="186" text-anchor="middle">{escape(line)}</text>'
                  f'<text class="mono cap acc" x="400" y="206" text-anchor="middle">report 3 · {spaced(rep)}</text></g>'
                  f'<g>{show(T_TYPE[0] - .02, t)}<text class="mono cap" x="400" y="238" text-anchor="middle">{escape(kline)}</text>'
                  f'<text class="mono cap acc" x="400" y="258" text-anchor="middle">report 1 · {spaced(krep)}</text></g>')
        tk = ticks([(T_AIR1, "AirPlay", "the phone mirrors"), (T_CLICK, "click", "you click the window"),
                    (T_BT1, "report 3", "sent over Bluetooth"), (T_OPEN, "tap", "AssistiveTouch taps"),
                    (T_TYPE[-1] + T_LAG, "typed", "the keys follow")], 486, 40, 1000, t)

    # the PC's pointer and the phone's AssistiveTouch dot travel from the lower right to Notes
    sx, sy = 72 - nx, 150 - ny                   # start offset, in screen units
    cur = cursor(mx + nx * mk, my + ny * mk,
                 move([(T_MOVE0, sx * mk, sy * mk), (T_MOVE1, 0, 0)], t))
    dot = (f'<g transform="translate({px + nx * pk:g} {py + ny * pk:g})"><g>'
           + move([(T_MOVE0 + 0.03, sx * pk, sy * pk), (T_MOVE1 + 0.03, 0, 0)], t)
           + f'<g transform="scale({pk:g})">{pointer_dot()}</g></g></g>')
    phone_screen = _screen_story(("hn" if narrow else "hw") + "p", t, lag=0) + assistive_button()
    mirror_screen = _screen_story(("hn" if narrow else "hw") + "m", t, lag=T_LAG) + assistive_button()

    flows = (
        f'<path class="flow air" d="{air}" marker-end="url(#arrow)"/>'
        f'<path class="flow bt" d="{bt}" marker-end="url(#arrow)"/>'
        + pulse(air, T_AIR0, T_AIR1, t, cls="pulse air")
        + pulse(bt, T_CLICK, T_BT1, t, cls="pulse bt")
        + pulse(air, T_OPEN, T_MIRROR, t, cls="pulse air")
        + "".join(pulse(bt, tt - 0.06, tt, t, r=4, cls="pulse bt") for tt in T_TYPE)
        + pulse(air, T_TYPE[-1], T_TYPE[-1] + T_LAG, t, r=4, cls="pulse air")
    )
    body = (
        f'<rect class="bg" width="{w}" height="{h}"/>'
        + mon
        + iphone(px, py, pk, phone_screen)
        + framed(mx, my, mk, mirror_screen)
        + flows + labels
        + dot
        + ripple(px + nx * pk, py + ny * pk, T_BT1, t, r1=18 if narrow else 16)
        + cur
        + ripple(mx + nx * mk, my + ny * mk, T_CLICK, t, r1=14, cls="ripple pc")
        + tk
    )
    title = "Click the iPhone's mirror on the PC, and the phone taps"
    return svg(w, h, "hero " + ("narrow" if narrow else "wide"), "heron" if narrow else "herow", title, HERO_DESC, body)


# --- How a click travels ------------------------------------------------------------------------

PATH_T = "5.2s"


def _node(x: float, y: float, w: float, h: float, title: str, lines: list[str], t_on: float, dur: str, *, mono_from: int = 1) -> str:
    out = [f'<g class="node"><rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="12"/>'
           f'<rect class="lit" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="12">{show(t_on, dur)}</rect>'
           f'<text class="boxtitle" x="{x + 14:g}" y="{y + 26:g}">{escape(title)}</text>']
    for i, ln in enumerate(lines):
        cls = "boxline" if i + 1 >= mono_from else "boxsub"
        out.append(f'<text class="{cls}" x="{x + 14:g}" y="{y + 48 + 18 * i:g}">{escape(ln)}</text>')
    out.append("</g>")
    return "".join(out)


def click_path(*, narrow: bool = False) -> str:
    """The overlay turns a click into a socket line; the bridge turns it into report 3 over
    Bluetooth LE; AssistiveTouch taps; AirPlay carries the picture back to the mirror."""
    t = PATH_T
    line, rep = hero_click()
    nodes = [
        ("Mirror window", ["the overlay owns the", "mouse and keyboard"]),
        ("Local socket", [S.socket_name(), line]),
        ("The bridge", ["bridge/uxhid.py", "BlueZ, over D-Bus"]),
        ("Bluetooth LE", ["report 3, over GATT", spaced(rep)]),
        ("iPhone", ["AssistiveTouch", "pointer, then a tap"]),
    ]
    back = ["AirPlay, video only", "stock UxPlay", "the mirror shows the tap"]
    times = [0.04, 0.18, 0.32, 0.46, 0.60]
    if narrow:
        w, h = 440, 620
        nw, nh, x0 = 232, 84, 20
        ys = [24 + i * 112 for i in range(5)]
        out = []
        for (title, lines), y, tt in zip(nodes, ys, times):
            out.append(_node(x0, y, nw, nh, title, lines, tt, t, mono_from=1 if title in ("Local socket", "Bluetooth LE") else 9))
        fwd = f"M{x0 + nw / 2:g} {ys[0] + nh:g}V{ys[-1]:g}"
        ret = f"M{x0 + nw:g} {ys[-1] + nh / 2:g}H{w - 84:g}V{ys[0] + nh / 2:g}H{x0 + nw:g}"
        pills = "".join(
            f'<g class="pill">{show(0.7 + i * 0.08, t)}<rect x="{w - 168:g}" y="{ys[3] - 6 - i * 150:g}" width="164" height="26" rx="13"/>'
            f'<text x="{w - 86:g}" y="{ys[3] + 11.5 - i * 150:g}" text-anchor="middle">{escape(b)}</text></g>'
            for i, b in enumerate(back))
        tail = f'<text class="cap" x="{w / 2:g}" y="{h - 22:g}" text-anchor="middle">back to the mirror over AirPlay</text>'
    else:
        w, h = 1040, 330
        nw, nh, gap = 182, 96, 24
        xs = [20 + i * (nw + gap) for i in range(5)]
        y = 40
        out = []
        for (title, lines), x, tt in zip(nodes, xs, times):
            out.append(_node(x, y, nw, nh, title, lines, tt, t, mono_from=1 if title in ("Local socket", "Bluetooth LE") else 9))
        fwd = f"M{xs[0] + nw:g} {y + nh / 2:g}H{xs[-1]:g}"
        ret = f"M{xs[-1] + nw / 2:g} {y + nh:g}V{y + nh + 74:g}H{xs[0] + nw / 2:g}V{y + nh + 6:g}"
        pills = "".join(
            f'<g class="pill">{show(0.7 + i * 0.08, t)}<rect x="{xs[3 - i] + nw / 2 - 92:g}" y="{y + nh + 61:g}" width="184" height="26" rx="13"/>'
            f'<text x="{xs[3 - i] + nw / 2:g}" y="{y + nh + 78.5:g}" text-anchor="middle">{escape(b)}</text></g>'
            for i, b in enumerate(back))
        tail = (f'<text class="cap" x="{w / 2:g}" y="{h - 26:g}" text-anchor="middle">'
                "Pointing, clicks and keys go out over Bluetooth; the picture comes back over AirPlay.</text>")
    body = (
        f'<rect class="bg" width="{w}" height="{h}"/>'
        f'<path class="flow bt" d="{fwd}"/><path class="flow air" d="{ret}" marker-end="url(#arrow)"/>'
        + "".join(out)
        + pulse(fwd, 0.04, 0.60, t, r=6, cls="pulse bt")
        + pulse(ret, 0.64, 0.96, t, r=6, cls="pulse air")
        + pills + tail
    )
    desc = ("A click in the mirror window becomes the line " + line + " on the local socket " + S.socket_name()
            + ". The Bluetooth bridge turns it into absolute mouse report 3, bytes " + spaced(rep)
            + ", sent over Bluetooth LE as HID over GATT. On the iPhone, AssistiveTouch moves its pointer "
            "and taps. The picture comes back over AirPlay to stock UxPlay, so the mirror shows the tap.")
    return svg(w, h, "path " + ("narrow" if narrow else "wide"), "pathn" if narrow else "pathw",
               "How a click in the mirror reaches the iPhone", desc, body)


# --- Gestures: four things the mouse and keyboard do -------------------------------------------------

GEST_T = "6s"


def _mini(pid: str, x: float, y: float, k: float, body: str) -> str:
    w, h = SW * k, SH * k
    return (f'<rect class="miniframe" x="{x - 4:g}" y="{y - 4:g}" width="{w + 8:g}" height="{h + 8:g}" rx="{14 * k + 4:g}"/>'
            f'<g transform="translate({x:g} {y:g}) scale({k:g})">{screen(pid, body)}</g>')


def _list(n: int = 14) -> str:
    rows = "".join(
        f'<rect x="7" y="{30 + i * 15:g}" width="86" height="12" rx="3" fill="#ffffff"/>'
        f'<rect x="11" y="{33.5 + i * 15:g}" width="{30 + (i * 13) % 40:g}" height="2.2" rx="1.1" fill="#2a2a2c"/>'
        f'<rect x="11" y="{37.6 + i * 15:g}" width="{22 + (i * 7) % 30:g}" height="1.8" rx=".9" fill="#a3a3a8"/>'
        for i in range(n))
    return f'<rect width="{SW:g}" height="{SH * 2:g}" fill="#f1f0ec"/>{rows}'


def _gesture(i: int, x: float, y: float, k: float, dur: str, t0: float, span: float) -> str:
    """One of the four panels: what you do on the PC, above; what the phone does, below."""
    pid = f"g{i}{int(x)}{int(y)}"
    nx, ny = notes_centre()
    a, b = t0, t0 + span
    w, h = SW * k, SH * k
    if i == 0:  # click -> tap
        body = (home() + assistive_button()
                + f'<g transform="translate({nx:g} {ny:g})"><g>{move([(a, 30, 60), (a + span * .45, 0, 0)], dur)}{pointer_dot(3.2)}</g></g>'
                + ripple(nx, ny, a + span * .55, dur, r0=3, r1=13, span=span * .3))
        extra = ""
    elif i == 1:  # quick drag sideways -> next page: page 1 slides out, page 2 in
        body = (f'<g transform="translate({-SW:g} 0)"><g>{move([(a + span * .3, SW, 0), (a + span * .62, 0, 0)], dur)}'
                f'{home()}<g transform="translate({SW:g} 0)">{home(page2=True)}</g></g></g>')
        body += f'<g transform="translate(26 120)"><g>{move([(a, 54, 0), (a + span * .3, 54, 0), (a + span * .62, 0, 0)], dur)}{pointer_dot(3.2)}</g></g>'
        extra = ""
    elif i == 2:  # scroll -> the list moves
        body = (f'<g transform="translate(0 -96)"><g>{move([(a, 0, 96), (a + span * .25, 0, 96), (a + span * .8, 0, 0)], dur)}{_list()}</g></g>'
                f'<rect width="{SW:g}" height="22" fill="#f1f0ec"/><text class="napp" x="8" y="17" style="font-weight:700;font-size:8px;fill:#1c1c1e">Notes</text>')
        extra = ""
    else:  # F1 -> Home Screen
        body = (home()
                + f'<g opacity="0">{hide(a + span * .5, dur, fade=.03)}'
                + f'<g transform="translate({nx:g} {ny:g})"><g>'
                + at("transform", [(0, "1"), (a + span * .3, "1"), (a + span * .52, "0.16")], dur, ease=True, tag="animateTransform", extra='type="scale"')
                + f'<g transform="translate({-nx:g} {-ny:g})">{notes()}</g></g></g></g>')
        extra = ""
    return _mini(pid, x, y, k, body) + extra


GESTURES = [
    ("Click", "tap"),
    ("Quick drag sideways", "next page"),
    ("Scroll", "the list scrolls"),
    ("F1", "Home Screen"),
]


def _glyph(i: int, cx: float, cy: float, t: float, dur: str) -> str:
    """What the hand does on the PC: a mouse button, a flick, the wheel, the F1 key."""
    if i == 3:
        return (f'<g class="keycap"><rect x="{cx - 17:g}" y="{cy - 15:g}" width="34" height="30" rx="6"/>'
                f'<rect class="press" x="{cx - 17:g}" y="{cy - 15:g}" width="34" height="30" rx="6" opacity="0">{blink(t, t + .05, dur)}</rect>'
                f'<text x="{cx:g}" y="{cy + 5:g}" text-anchor="middle">F1</text></g>')
    mouse = (f'<g class="mouse"><rect x="{cx - 12:g}" y="{cy - 17:g}" width="24" height="34" rx="12"/>'
             f'<path d="M{cx:g} {cy - 17:g}v12M{cx - 12:g} {cy - 5:g}h24"/>')
    if i == 0:
        mouse += f'<path class="press" d="M{cx - 11:g} {cy - 5:g}V{cy - 6:g}a11 11 0 0 1 11 -11v11z" opacity="0">{blink(t, t + .05, dur)}</path>'
    if i == 2:
        mouse += f'<rect class="wheel" x="{cx - 1.8:g}" y="{cy - 14:g}" width="3.6" height="7" rx="1.8"/>'
    mouse += "</g>"
    if i == 1:
        mouse += f'<path class="flick" d="M{cx - 18:g} {cy:g}h-24" marker-end="url(#arrow)"/>'
    if i == 2:
        mouse += f'<path class="flick" d="M{cx - 24:g} {cy + 12:g}v-24" marker-end="url(#arrow)"/>'
    return mouse


def gestures(*, narrow: bool = False) -> str:
    t = GEST_T
    span = 0.22
    if narrow:
        w, h = 440, 760
        k = 1.12
        pos = [(64, 74), (276, 74), (64, 444), (276, 444)]
    else:
        w, h = 1040, 420
        k = 1.18
        pos = [(64 + i * 252, 96) for i in range(4)]
    out = [f'<rect class="bg" width="{w}" height="{h}"/>']
    for i, ((x, y), (doing, result)) in enumerate(zip(pos, GESTURES)):
        t0 = 0.04 + i * 0.235
        cx = x + SW * k / 2
        out.append(f'<text class="gtitle" x="{cx:g}" y="{y - 52:g}" text-anchor="middle">{escape(doing)}</text>')
        out.append(_glyph(i, cx - 52 if narrow else cx - 58, y - 26, t0 + span * .45, t))
        out.append(f'<path class="flow bt" d="M{cx - 30:g} {y - 26:g}H{cx + 30:g}" marker-end="url(#arrow)"/>')
        out.append(_gesture(i, x, y, k, t, t0, span))
        out.append(f'<text class="gres" x="{cx:g}" y="{y + SH * k + 30:g}" text-anchor="middle">{show(t0 + span * .6, t)}{escape(result)}</text>')
    desc = ("Four panels. A click on the PC becomes a tap on the iPhone. A quick drag sideways swipes to the "
            "next Home Screen page. The scroll wheel scrolls a list. F1 goes to the Home Screen.")
    return svg(w, h, "gest " + ("narrow" if narrow else "wide"), "gestn" if narrow else "gestw",
               "What the mouse and keyboard do on the iPhone", desc, "".join(out))


# --- Frame mode: the mirror window becomes the phone ------------------------------------------------

FRAME_T = "4.6s"


def frame(*, narrow: bool = False) -> str:
    """UxPlay's window with its title bar and black bars, then frame mode: no title bar, the phone's
    exact aspect, a slim rounded bezel in the m0n0 ink colours, the close button in the top edge."""
    t = FRAME_T
    bz = S.bezel()
    if narrow:
        w, h = 440, 610
        cx, top = 220, 40
        ph = 380
    else:
        w, h = 1040, 540
        cx, top = 520, 56
        ph = 380
    k = ph / SH
    pw = SW * k
    px, py = cx - pw / 2, top + 30
    b = bz["bezel"] * 0.62
    # the unframed window: title bar 30 tall, content as wide as a laptop's window, letterboxed
    uw = pw * 2.05
    ux = cx - uw / 2
    fx, fy, fw, fh = px - b, py - b, pw + 2 * b, ph + 2 * b
    rx = bz["corner"] * fw
    T0, T1 = 0.22, 0.6
    win = (
        f'<rect class="fshadow" x="{fx:g}" y="{fy + 8:g}" width="{fw:g}" height="{fh:g}" rx="{rx:g}">'
        + at("x", [(T0, f"{ux:g}"), (T1, f"{fx:g}")], t, ease=True) + at("width", [(T0, f"{uw:g}"), (T1, f"{fw:g}")], t, ease=True)
        + at("y", [(T0, f"{top + 8:g}"), (T1, f"{fy + 8:g}")], t, ease=True) + at("height", [(T0, f"{ph + 30:g}"), (T1, f"{fh:g}")], t, ease=True)
        + at("rx", [(T0, "8"), (T1, f"{rx:g}")], t, ease=True) + "</rect>"
        f'<rect x="{fx:g}" y="{fy:g}" width="{fw:g}" height="{fh:g}" rx="{rx:g}" fill="{INK["BG"]}" stroke="{INK["G3"]}">'
        + at("x", [(T0, f"{ux:g}"), (T1, f"{fx:g}")], t, ease=True) + at("width", [(T0, f"{uw:g}"), (T1, f"{fw:g}")], t, ease=True)
        + at("y", [(T0, f"{top:g}"), (T1, f"{fy:g}")], t, ease=True) + at("height", [(T0, f"{ph + 30:g}"), (T1, f"{fh:g}")], t, ease=True)
        + at("rx", [(T0, "8"), (T1, f"{rx:g}")], t, ease=True) + at("fill", [(T0, "#000000"), (T1, INK["BG"])], t) + "</rect>"
        # the title bar: it goes first
        f'<g class="titlebar" opacity="0">{hide(T0, t, fade=.06)}'
        f'<rect x="{ux:g}" y="{top:g}" width="{uw:g}" height="30" rx="8" fill="#e9ebee"/>'
        f'<rect x="{ux:g}" y="{top + 20:g}" width="{uw:g}" height="10" fill="#e9ebee"/>'
        f'<text class="wtitle" x="{cx:g}" y="{top + 20:g}" text-anchor="middle">UxPlay</text>'
        + "".join(f'<circle cx="{ux + uw - 16 - i * 20:g}" cy="{top + 15:g}" r="5.5" fill="{c}"/>' for i, c in enumerate(("#d9534f", "#c5c8cc", "#c5c8cc")))
        + "</g>"
        f'<g transform="translate({px:g} {py:g}) scale({k:g})">{screen("frm" + ("n" if narrow else "w"), home() + assistive_button())}</g>'
    )
    cd = bz["close_d"] * 0.95
    marks = (
        f'<g>{show(T1 + .02, t)}'
        f'<circle cx="{cx:g}" cy="{fy + b / 2:g}" r="{cd / 2:g}" fill="{INK["G2"]}"/>'
        f'<path d="M{cx - cd * .2:g} {fy + b / 2 - cd * .2:g}l{cd * .4:g} {cd * .4:g}m0 -{cd * .4:g}l-{cd * .4:g} {cd * .4:g}" stroke="{INK["TEXT"]}" stroke-width="1.3" stroke-linecap="round"/>'
        f'<path d="M{fx + fw - b * .45:g} {fy + fh - b * 2.3:g}q0 {b * 1.9:g} -{b * 1.9:g} {b * 1.9:g}" fill="none" stroke="{INK["G5"]}" stroke-width="1.6" stroke-linecap="round"/></g>'
    )
    bullets_ = [
        (fy + 4, "no title bar", -1),
        (py + ph * 0.36, "the phone's exact aspect, no black bars", -1),
        (py + ph * 0.02 - 4, "close button in the top edge", 1),
        (py + ph * 0.5, "a slim rounded bezel in the m0n0 ink colours", 1),
        (fy + fh - 10, "drag the corner to resize", 1),
    ]
    notes_ = []
    if narrow:
        lab = ["no title bar", "the phone's exact aspect", "rounded bezel, m0n0 ink", "close in the top edge", "drag the corner to resize"]
        for i, s in enumerate(lab):
            col, row = i % 2, i // 2
            xx, yy = 30 + col * 200, top + ph + 70 + row * 26
            notes_.append(f'<g>{show(T1 + .06 + i * .05, t)}<circle class="tickdot" cx="{xx:g}" cy="{yy - 4:g}" r="3.5"/>'
                          f'<text class="flabel" x="{xx + 10:g}" y="{yy:g}">{escape(s)}</text></g>')
    else:
        for i, (yy, s, side) in enumerate(bullets_):
            x0 = (fx - 14) if side < 0 else (fx + fw + 14)
            x1 = x0 + 40 * side
            anchor = "end" if side < 0 else "start"
            notes_.append(f'<g>{show(T1 + .06 + i * .06, t)}<path class="leader" d="M{x0:g} {yy:g}H{x1:g}"/>'
                          f'<circle class="tickdot" cx="{x0:g}" cy="{yy:g}" r="3"/>'
                          f'<text class="flabel" x="{x1 + 8 * side:g}" y="{yy + 5:g}" text-anchor="{anchor}">{escape(s)}</text></g>')
    caption = (f'<text class="cap" x="{cx:g}" y="{h - 22:g}" text-anchor="middle" opacity="0">'
               f'{hide(T0, t)}UxPlay\'s own window: title bar and black bars</text>'
               f'<text class="cap" x="{cx:g}" y="{h - 22:g}" text-anchor="middle">{show(T1, t)}Frame mode, the default</text>')
    body = f'<rect class="bg" width="{w}" height="{h}"/>' + win + marks + "".join(notes_) + caption
    desc = ("UxPlay's mirror window, with a title bar and black bars on both sides of the phone's picture, turns "
            "into frame mode: the title bar goes, the window takes the phone's exact aspect so there are no "
            "black bars, and a slim rounded bezel in the m0n0 ink colours gives it the iPhone's rounded "
            "corners, with the close button in its top edge and a resize grip in the bottom-right corner.")
    return svg(w, h, "frame " + ("narrow" if narrow else "wide"), "framen" if narrow else "framew",
               "Frame mode turns the mirror window into the phone", desc, body)


# --- Accuracy: the measured 3 x 3 grid, and absolute vs relative ------------------------------------

ACC_T = "5.6s"
MAG = 10  # errors drawn ten times larger


def accuracy(*, narrow: bool = False) -> str:
    t = ACC_T
    grid = S.accuracy()
    pts = []
    if narrow:
        w, h = 440, 900
        sw_ = 200
        sx, sy = 120, 30
    else:
        w, h = 1040, 520
        sw_ = 200
        sx, sy = 70, 24
    sh_ = sw_ * PH / PW
    hop = 0.62 / len(grid)
    out = [f'<rect class="bg" width="{w}" height="{h}"/>',
           f'<rect class="scr" x="{sx:g}" y="{sy:g}" width="{sw_:g}" height="{sh_:g}" rx="{sw_ * .14:g}"/>']
    for i, (tx, ty, ex, ey) in enumerate(grid):
        x, y = sx + tx * sw_, sy + ty * sh_
        mx, my = x + ex * MAG * sw_, y + ey * MAG * sh_
        tt = 0.05 + i * hop
        out.append(f'<circle class="target" cx="{x:g}" cy="{y:g}" r="9"/><path class="cross" d="M{x - 13:g} {y:g}h26M{x:g} {y - 13:g}v26"/>')
        out.append(f'<g>{show(tt + hop * .6, t)}<path class="err" d="M{x:g} {y:g}L{mx:g} {my:g}"/>'
                   f'<circle class="hit" cx="{mx:g}" cy="{my:g}" r="3.6"/></g>')
        pts.append((mx, my, tt))
    # the pointer hops from target to target
    lx, ly, _ = pts[-1]
    frames = [(0, pts[0][0] - lx, pts[0][1] - ly)] + [(tt + hop * .6, mx - lx, my - ly) for mx, my, tt in pts]
    out.append(f'<g transform="translate({lx:g} {ly:g})"><g>{move(frames, t)}<g transform="scale(1.6)">{pointer_dot()}</g></g></g>')
    worst = S.max_error()
    out.append(f'<text class="cap" x="{sx + sw_ / 2:g}" y="{sy + sh_ + 28:g}" text-anchor="middle">errors drawn {MAG}× larger</text>')
    if narrow:
        bx, by, anchor = sx + sw_ / 2, sy + sh_ + 84, "middle"
    else:
        bx, by, anchor = 400, 420, "start"
    out.append(f'<text class="bignum" x="{bx:g}" y="{by:g}" text-anchor="{anchor}">{show(0.7, t)}{worst}%</text>')
    out.append(f'<text class="cap" x="{bx:g}" y="{by + 26:g}" text-anchor="{anchor}">the worst miss over the 3×3 grid, one run</text>')

    # absolute vs relative, on one time axis
    secs = S.relative_seconds()
    fast, slow = S.report_interval()
    if narrow:
        ax0, ax1, ay = 40, 400, sy + sh_ + 190
    else:
        ax0, ax1, ay = 400, 990, 90
    scale = (ax1 - ax0) / 20
    tick = "".join(f'<path class="hair" d="M{ax0 + s * scale:g} {ay + 150:g}v8"/><text class="axis" x="{ax0 + s * scale:g}" y="{ay + 176:g}" text-anchor="middle">{s} s</text>'
                   for s in range(0, 21, 5))
    out.append(
        f'<text class="lanelabel" x="{ax0:g}" y="{ay - 30:g}">pointing at a far target</text>'
        f'<text class="rowlabel" x="{ax0:g}" y="{ay + 8:g}">Absolute mouse, report 3: one report</text>'
        f'<rect class="barbg" x="{ax0:g}" y="{ay + 20:g}" width="{ax1 - ax0:g}" height="20" rx="10"/>'
        f'<circle class="hit big" cx="{ax0 + 6:g}" cy="{ay + 30:g}" r="7">{show(0.08, t)}</circle>'
        f'<text class="axisv" x="{ax0 + 22:g}" y="{ay + 35:g}">{show(0.1, t)}there at once</text>'
        f'<text class="rowlabel" x="{ax0:g}" y="{ay + 88:g}">Relative mouse, report 2: two counts every {slow} ms</text>'
        f'<rect class="barbg" x="{ax0:g}" y="{ay + 100:g}" width="{ax1 - ax0:g}" height="20" rx="10"/>'
        f'<rect class="barfill" x="{ax0:g}" y="{ay + 100:g}" width="{secs * scale:g}" height="20" rx="10">'
        + at("width", [(0.08, "20"), (0.92, f"{secs * scale:g}")], t) + "</rect>"
        f'<text class="axisv inv" x="{ax0 + secs * scale - 12:g}" y="{ay + 115:g}" text-anchor="end">{show(0.9, t)}≈ {secs} s</text>'
        f'<path class="hair" d="M{ax0:g} {ay + 150:g}H{ax1:g}"/>{tick}'
    )
    note = [f"Reports every {fast} ms get dropped on the way; {slow} ms is reliable."]
    if narrow:
        note = [f"Reports every {fast} ms get dropped on the way;", f"{slow} ms is reliable."]
    out.extend(f'<text class="cap" x="{ax0:g}" y="{ay + 214 + 20 * i:g}">{escape(n)}</text>' for i, n in enumerate(note))
    desc = (f"A phone screen with nine targets on a 3 by 3 grid at 20, 50 and 80 percent. The pointer hops to "
            f"each; the measured spots sit just above and to the left of the targets, the errors drawn {MAG} "
            f"times larger. The worst miss is {worst} percent. Beside it, an absolute mouse report reaches a "
            f"far target at once, while the relative mouse, at two counts every {slow} milliseconds, takes "
            f"about {secs} seconds.")
    return svg(w, h, "acc " + ("narrow" if narrow else "wide"), "accn" if narrow else "accw",
               "How accurate the pointer is", desc, "".join(out))


# --- The supervisor: restarts after 1, 2 and 4 s; the fourth failure stops ---------------------------

SUP_T = "5s"


def supervisor(*, narrow: bool = False) -> str:
    t = SUP_T
    delays = S.restart_delays()
    window = S.fail_window()
    crashes = [8, 21, 35, 47]  # an example run: four crashes inside one minute
    if narrow:
        w, h = 440, 400
        x0, x1, y = 30, 410, 150
    else:
        w, h = 1040, 330
        x0, x1, y = 60, 980, 130
    sc = (x1 - x0) / window
    X = lambda s: x0 + s * sc  # noqa: E731
    out = [f'<rect class="bg" width="{w}" height="{h}"/>',
           f'<text class="lanelabel" x="{x0:g}" y="{y - 64:g}">an example: the Bluetooth helper keeps crashing</text>',
           f'<path class="hair" d="M{x0:g} {y + 44:g}H{x1:g}"/>']
    for s in range(0, window + 1, 10):
        out.append(f'<path class="hair" d="M{X(s):g} {y + 44:g}v7"/><text class="axis" x="{X(s):g}" y="{y + 70:g}" text-anchor="middle">{s} s</text>')
    start = 0.0
    for i, c in enumerate(crashes):
        t_run = 0.04 + 0.9 * start / window
        t_crash = 0.04 + 0.9 * c / window
        out.append(f'<rect class="run" x="{X(start):g}" y="{y - 12:g}" width="{X(c) - X(start):g}" height="24" rx="6">'
                   + at("width", [(t_run, "0"), (t_crash, f"{X(c) - X(start):g}")], t) + "</rect>")
        out.append(f'<g>{show(t_crash, t)}<path class="crash" d="M{X(c) - 7:g} {y - 7:g}l14 14m0 -14l-14 14"/></g>')
        if i < len(delays):
            d = delays[i]
            out.append(f'<g>{show(t_crash + .02, t)}<path class="wait" d="M{X(c) + 10:g} {y - 24:g}H{X(c + d) - 2:g}"/>'
                       f'<text class="waitl" x="{X(c) + 6:g}" y="{y - 32:g}">{d} s</text></g>')
            start = c + d
        else:
            out.append(f'<g>{show(t_crash + .03, t)}<text class="stopl" x="{X(c) + 18:g}" y="{y + 6:g}">stops</text></g>')
    msg = S.failure_message(S.helper_labels()[1], S.log_dir() + "/bridge.log")
    lines = textwrap.wrap(msg, 46 if narrow else 74, break_on_hyphens=False)
    if narrow:
        dx, dy, dw = 20, y + 96, 400
    else:
        dx, dy, dw = X(26), y + 96, X(60) - X(26)
        out.append(f'<text class="cap" x="{x0:g}" y="{y + 122:g}">restarts after {", ".join(str(d) for d in delays[:-1])} and {delays[-1]} s;</text>'
                   f'<text class="cap" x="{x0:g}" y="{y + 142:g}">a fourth failure within a minute stops everything</text>')
    out.append(f'<g>{show(0.9, t)}<rect class="dlg" x="{dx:g}" y="{dy:g}" width="{dw:g}" height="{40 + 19 * len(lines):g}" rx="10"/>'
               f'<text class="dlgt" x="{dx + 16:g}" y="{dy + 26:g}">{escape(S.failure_title())}</text>'
               + "".join(f'<text class="dlgm" x="{dx + 16:g}" y="{dy + 48 + 19 * i:g}">{escape(ln)}</text>' for i, ln in enumerate(lines))
               + "</g>")
    desc = (f"A timeline of one minute. A helper runs, crashes, and ux-glass restarts it after {delays[0]} second, "
            f"then after {delays[1]}, then after {delays[2]}. The fourth crash within {window} seconds stops "
            f"ux-glass, with a message naming the helper's log: {msg}")
    return svg(w, h, "sup " + ("narrow" if narrow else "wide"), "supn" if narrow else "supw",
               "What happens when a helper keeps crashing", desc, "".join(out))


# --- Phone setup: three screens in Settings --------------------------------------------------------

SET_T = "5s"


def _settings(title: str, rows: list[tuple[str, str]], back: str) -> str:
    """An iOS Settings page: rows of (label, kind), kind 'on', 'off', 'chev', 'check', 'conn' or ''."""
    out = [f'<rect width="{SW:g}" height="{SH:g}" fill="#f2f2f7"/>',
           '<text class="sbar dark" x="12" y="12.5">9:41</text>',
           f'<path d="M8 23.5l-2.6-2.8 2.6-2.8" fill="none" stroke="#007aff" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>'
           f'<text class="napp" x="10" y="23.4" style="fill:#007aff">{escape(back)}</text>',
           f'<text class="stitle" x="7" y="40">{escape(title)}</text>',
           f'<rect x="5" y="48" width="90" height="{len(rows) * 15:g}" rx="5" fill="#fff"/>']
    for i, (label, kind) in enumerate(rows):
        y = 48 + i * 15
        if i:
            out.append(f'<path d="M10 {y:g}H95" stroke="#e3e3e8" stroke-width=".5"/>')
        out.append(f'<text class="srow" x="10" y="{y + 9.6:g}">{escape(label)}</text>')
        if kind in ("on", "off"):
            out.append(f'<rect class="sw{kind}" x="80" y="{y + 3.5:g}" width="12" height="7.6" rx="3.8"/>'
                       f'<circle cx="{88.2 if kind == "on" else 83.8:g}" cy="{y + 7.3:g}" r="3.2" fill="#fff"/>')
        elif kind == "chev":
            out.append(f'<path d="M89.5 {y + 5:g}l2.2 2.4-2.2 2.4" fill="none" stroke="#c4c4c9" stroke-width=".9"/>')
        elif kind == "check":
            out.append(f'<path d="M84 {y + 7.6:g}l2.4 2.4 4.4-5" fill="none" stroke="#007aff" stroke-width="1.2" stroke-linecap="round"/>')
        elif kind == "conn":
            out.append(f'<text class="srow dim" x="90" y="{y + 9.6:g}" text-anchor="end">Connected</text>')
    return "".join(out)


def setup(*, narrow: bool = False) -> str:
    t = SET_T
    steps = [
        ("AssistiveTouch: on", "Touch", [("AssistiveTouch", "on"), ("Reachability", "off"), ("Haptic Touch", "chev"), ("Touch Accommodations", "chev")]),
        ("Pair the PC", "Settings", [("Bluetooth", "on"), ("my-pc", "conn"), ("AirPods", "chev")]),
        ("F2 = App Switcher", "Buttons", [("Single-Tap", "chev"), ("Long Press", "chev"), ("Button 3 (F2)", "chev"), ("App Switcher", "check")]),
    ]
    titles = ["AssistiveTouch", "Bluetooth", "Customize Additional Buttons"]
    if narrow:
        w, h = 440, 396
        k = 1.18
        xs = [22 + i * 140 for i in range(3)]
        y = 86
    else:
        w, h = 1040, 470
        k = 1.7
        xs = [90 + i * 330 for i in range(3)]
        y = 70
    out = [f'<rect class="bg" width="{w}" height="{h}"/>']
    for i, ((cap, back, rows), x, ttl) in enumerate(zip(steps, xs, titles)):
        t0 = 0.08 + i * 0.3
        page = _settings(ttl if len(ttl) < 16 else "Buttons", rows, back)
        # the moment each step completes: the switch turns on, Connected shows, the tick lands
        if i == 0:
            page += (f'<g opacity="0">{hide(t0 + .12, t)}<rect class="swoff" x="80" y="51.5" width="12" height="7.6" rx="3.8"/>'
                     '<circle cx="83.8" cy="55.3" r="3.2" fill="#fff"/></g>')
        elif i == 1:
            page += f'<rect x="60" y="63.5" width="34" height="13" fill="#fff" opacity="0">{hide(t0 + .12, t)}</rect>'
        else:
            page += f'<rect x="80" y="94" width="14" height="13" fill="#fff" opacity="0">{hide(t0 + .14, t)}</rect>'
        cx = x + SW * k / 2
        if narrow:  # a column is only 118 wide: the number above its caption
            out.append(f'<text class="stepn" x="{x:g}" y="{y - 40:g}">{i + 1:02d}</text>'
                       f'<text class="stephead" x="{x:g}" y="{y - 16:g}">{escape(cap)}</text>')
        else:
            out.append(f'<text class="stepn" x="{x:g}" y="{y - 30:g}">{i + 1:02d}</text>'
                       f'<text class="stephead" x="{x + 33:g}" y="{y - 30:g}">{escape(cap)}</text>')
        out.append(f'<g>{show(t0, t, fade=.04)}' + _mini(f"st{i}{'n' if narrow else 'w'}", x, y, k, page) + "</g>")
        del cx
    desc = ("Three iPhone Settings screens: AssistiveTouch switched on; Bluetooth with the PC connected; "
            "and AssistiveTouch's Customize Additional Buttons with the button F2 sends set to App Switcher.")
    return svg(w, h, "setupflow " + ("narrow" if narrow else "wide"), "setn" if narrow else "setw",
               "Phone setup, once", desc, "".join(out))


# --- Icons for the four parts -------------------------------------------------------------------

ICONS = {
    "mirror": '<rect x="5" y="9" width="34" height="23" rx="3"/><path d="M17 38h10M22 32v6"/><rect x="18" y="12" width="8" height="17" rx="2.2" class="a"/>',
    "bt": '<path d="M15 14l14 13-7 6V11l7 6-14 13"/>',
    "frame": '<rect x="13" y="4" width="18" height="36" rx="6"/><rect x="16.5" y="7.5" width="11" height="29" rx="3.5" class="a"/><path d="M30 36q0 3-3 3"/>',
    "tray": '<rect x="4" y="30" width="36" height="9" rx="2"/><rect x="31" y="32" width="5" height="5" rx="1" class="a"/><path d="M12 6h20v18H12zM16 12h12M16 17h8"/>',
    "restart": '<path d="M34 16a12 12 0 1 0 2 9"/><path d="M35 8v8h-8"/>',
    "keys": '<rect x="4" y="12" width="36" height="22" rx="3"/><path d="M10 19h3M17 19h3M24 19h3M31 19h3M12 27h20" class="a"/>',
}


def icon(name: str) -> str:
    return f'<svg class="ico" viewBox="0 0 44 44" aria-hidden="true" focusable="false">{ICONS[name]}</svg>'


LOGO_PATHS = ('<rect x="12" y="3" width="20" height="38" rx="6.5"/><rect x="15.5" y="6.5" width="13" height="31" rx="3.5"/>'
              '<circle cx="22" cy="22" r="2.6"/>')


# --- Social card (rsvg has no CSS variables, so it carries its own paint) --------------------------

LIGHT = {"--bg": "#f2f0e9", "--panel": "#faf9f5", "--ink": "#161514", "--stone": "#5f5d57",
         "--rule": "#d8d4c9", "--accent": "#127a7f", "--accent-ink": "#0d6266", "--desk": "#e7dcc8"}


def social_card(stats: list[tuple[str, str]]) -> str:
    L = LIGHT
    cells = []
    for i, (n, label) in enumerate(stats):
        x = 70 + i * 175
        cells.append(
            f'<text x="{x}" y="540" font-family="Schibsted Grotesk" font-weight="700" font-size="42" fill="{L["--ink"]}">{escape(n)}</text>'
            f'<text x="{x}" y="568" font-family="JetBrains Mono" font-size="14" fill="{L["--stone"]}">{escape(label)}</text>')
    k = 1.56
    mx, my = 926, 96
    phone = framed(mx, my, k, screen("ogm", notes()) + "", close=True)
    dot = f'<g transform="translate({mx + notes_centre()[0] * k:g} {my + 62 * k:g}) scale({k * 1.1:g})">{pointer_dot()}</g>'
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">'
        f"<defs>{DEFS[DEFS.index('<defs>') + 6:DEFS.index('</defs>')]}</defs>"
        f"<style>{OG_CSS}</style>"
        f'<rect width="1200" height="630" fill="{L["--bg"]}"/>'
        f'<rect x="840" width="360" height="630" fill="url(#desk)"/>'
        f'<path d="M840 0V630" stroke="{L["--rule"]}"/>'
        f'<g transform="translate(70 62)" fill="{L["--ink"]}"><svg width="33" height="37" viewBox="{RYOPS_BOX}"><path d="{RYOPS_PATH}"/></svg></g>'
        f'<text x="116" y="91" font-family="Schibsted Grotesk" font-weight="650" font-size="26" fill="{L["--ink"]}">ry-ops.dev</text>'
        f'<text x="70" y="214" font-family="Schibsted Grotesk" font-weight="700" font-size="108" letter-spacing="-4" fill="{L["--ink"]}">ux-glass</text>'
        f'<text x="70" y="272" font-family="Source Serif 4" font-size="32" fill="{L["--ink"]}">Your iPhone in a window on Linux.</text>'
        f'<text x="70" y="314" font-family="Source Serif 4" font-size="32" fill="{L["--ink"]}">Click, type and scroll, and the phone</text>'
        f'<text x="70" y="356" font-family="Source Serif 4" font-size="32" fill="{L["--ink"]}">does it.</text>'
        f'<text x="70" y="404" font-family="Source Serif 4" font-size="21" fill="{L["--stone"]}">AirPlay mirror · Bluetooth LE mouse and keyboard · KDE Plasma 6</text>'
        f'<path d="M70 474H790" stroke="{L["--rule"]}"/>'
        + "".join(cells) + phone + dot
        + f'<text x="1160" y="610" text-anchor="end" font-family="JetBrains Mono" font-size="14" fill="{L["--stone"]}">ry-ops.github.io/ux-glass</text>'
        + "</svg>"
    )


OG_CSS = (
    ".sbar{font:600 6.2px 'Schibsted Grotesk';fill:#fff}.sbar.dark{fill:#1c1c1e}.sbarb{fill:none;stroke:#fff;stroke-width:.6}"
    ".napp{font:500 5.6px 'Schibsted Grotesk';fill:#1c1c1e}.napp.acc{fill:#d9a200}.napp.b{font-weight:650}"
    ".nmeta{font:400 3.6px 'Schibsted Grotesk';fill:#8e8e93}.ntitle{font:700 8px 'Schibsted Grotesk';fill:#1c1c1e}"
    ".nbody{font:400 5.6px 'Schibsted Grotesk';fill:#1c1c1e}.fshadow{fill:#000;opacity:.18}"
)
