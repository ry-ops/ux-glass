"""Build ux-glass's GitHub Pages site: python3 site/build.py [OUTDIR] (default: _site).

Standard library only, so the Pages workflow needs nothing but Python. It writes one page,
index.html, whose facts come from the repository through site/source.py: the README's sections,
overlay/README.md (keys, gestures, frame mode, the supervisor, what changes on the host),
bridge/README.md (the reports, the commands), docs/spike-findings.md (the measured accuracy) and the
code's own constants (the phone's aspect, the bezel, the hover rate, the restart delays, the m0n0 ink
colours, the tray menu, the Help window, the key tables). The pictures (site/art.py) show what those
say; the live demo (site/demo.js) answers the mouse and keyboard with the lines and Bluetooth reports
the code sends, from key tables this script copies out of overlay/keymap.py.

ry-ops copy is first person singular. ux-glass's docs say "you" and "the PC", never "we", so the FAQ
quotes them word for word and site/test_site.py checks every answer is in the repo. There are no
releases yet, so the page has no version, releases link or feed; it points at the source and the
install script.

python3 site/build.py --og redraws site/og.png from site/art.py (rsvg-convert, or librsvg through
ctypes) and stamps site/og.json; site/test_site.py fails when the stamp is stale. site/PLAYBOOK.md
is the benchmark every ry-ops project site matches.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import art  # noqa: E402
import source as S  # noqa: E402

NAME = "ux-glass"
SLUG = "ry-ops/ux-glass"
SITE = "https://ry-ops.github.io/ux-glass/"
REPO = "https://github.com/ry-ops/ux-glass"
BLOB = REPO + "/blob/main/"
TREE = REPO + "/tree/main/"
BRAND = "ry-ops"
BRAND_URL = "https://ry-ops.dev"
TITLE = "ux-glass: use your iPhone from your Linux PC, through its AirPlay mirror"
DESC = ("ux-glass mirrors your iPhone on a KDE Plasma desktop. Click, swipe, type and scroll in the mirror, and "
        "the PC passes it on as a Bluetooth mouse and keyboard.")
STAR = art.STAR
LICENSE_URL = "https://www.gnu.org/licenses/gpl-3.0.html"

# Each README section maps to the question it answers and its anchor on the page. A README section
# that isn't listed here fails the build, so a new section can't silently go missing.
QUESTIONS = {
    "Status and limits": ("limits", "What doesn't ux-glass do yet?"),
    "Install": ("install", "How do I install ux-glass?"),
    "Phone setup, once": ("phone", "How do I set up the iPhone?"),
    "Layout": ("layout", "What's in the code?"),
}

# Anchors for bands that aren't README sections.
EXTRA = {
    "what": "What is ux-glass?",
    "demo": "What does a click in the mirror send to the phone?",
    "path": "How does a click reach the iPhone?",
    "gestures": "What can I do with the mouse and keyboard?",
    "frame": "What does the mirror window look like?",
    "accuracy": "How precise is the pointer?",
    "run": "What happens when I start ux-glass?",
    "changes": "What does ux-glass change on my PC?",
    "faq": "ux-glass FAQ",
}

# FAQ answers are passages from the README, overlay/README.md, bridge/README.md and the spike's
# findings, word for word. ux-glass's docs carry no we/our/us, so the first-person site shows them as
# they stand; site/test_site.py checks each.
FAQ = [
    ("Why Bluetooth, when the phone already talks to the PC over AirPlay?",
     "AirPlay only carries video from the phone, so the control path is Bluetooth."),
    ("Which desktops does ux-glass work on?",
     "**KDE Plasma 6 on Wayland only.** Following the mirror window, framing it and stepping aside are done "
     "with KWin scripts."),
    ("Why does it need AssistiveTouch?",
     "iOS ignores touch-screen input from Bluetooth devices, so everything goes through the AssistiveTouch pointer"),
    ("What happens if AssistiveTouch is off?",
     "Without it, iOS pairs, subscribes to every report and then ignores all pointer input."),
    ("Does the Bluetooth bridge need sudo or a change to the system's Bluetooth setup?",
     "No sudo, no change to `/etc/bluetooth`, bluetoothd's `input` plugin left enabled (Classic BR/EDR HID "
     "device mode would have needed it disabled)."),
    ("How precise is the pointer?",
     "**Max error 0.53%** over a 3×3 grid (absolute mouse), one run, one capture per point"),
    ("Does ux-glass change UxPlay or my UxPlay settings?",
     "`~/.uxplayrc` and UxPlay itself are never changed."),
    ("What if UxPlay or the bridge crashes?",
     "If a helper exits, ux-glass restarts it after 1, 2 and 4 s. A fourth failure within a minute stops "
     "everything with a message naming the helper's log."),
    ("Is there a way to open the App Switcher without any setup?",
     "Another way that needs no setup: the AssistiveTouch menu, Device › More."),
    ("Which keyboard layout does it assume?",
     "The phone keyboard layout is assumed to be US."),
    ("Can I run two at once?",
     "Only one ux-glass runs at a time. It won't start while an UxPlay or bridge it didn't start is running; "
     "quit those first."),
    ("Where are the logs?",
     "Logs: `~/.local/state/ux-glass/uxplay.log` and `bridge.log`, one run each plus the previous run's `.old`."),
    ("What has it been tested with?",
     "Tested with UxPlay 1.73 from apt, KDE Plasma 6 on Wayland, BlueZ 5.85 and an iPhone 17 Pro Max."),
]


# --- Markdown (only what the quoted passages and tables need) -----------------------------------

ITALIC = r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])"
ANCHORS = {a for a, _ in list(QUESTIONS.values())} | set(EXTRA)


def _link(url: str) -> str:
    if url.startswith(("http://", "https://")):
        return url
    if url.startswith("#"):
        return url if url[1:] in ANCHORS else BLOB + "README.md" + url
    path = url.split("#")[0]
    return (TREE if (ROOT / path).is_dir() else BLOB) + url


def inline(md: str) -> str:
    codes: list[str] = []

    def stash(m: re.Match) -> str:
        codes.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"

    s = re.sub(r"`([^`]+)`", stash, md)
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*\*(.+?)\*\*\*", r"<strong><em>\1</em></strong>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(ITALIC, r"<em>\1</em>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
               lambda m: f'<a href="{html.escape(_link(html.unescape(m.group(2))))}">{m.group(1)}</a>', s)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], s)


def plain(md: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", md)
    s = s.replace("***", "").replace("**", "").replace("`", "")
    s = re.sub(ITALIC, r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def code_block(code: str, lang: str = "") -> str:
    cls = f' class="language-{lang}"' if lang else ""
    return f"<pre><code{cls}>{html.escape(code)}</code></pre>"


def sentence(md: str) -> str:
    md = md.strip().rstrip(";")
    return md if md.endswith((".", "!", "?", ")")) else md + "."


def cap(md: str) -> str:
    md = md.strip()
    return md[:1].upper() + md[1:]


def table(caption: str, heads: list[str], rows: list[list[str]], *, cls: str = "tbl stack") -> str:
    th = "".join(f'<th scope="col">{html.escape(h)}</th>' for h in heads)
    body = "".join(
        "<tr>" + f'<th scope="row">{inline(r[0])}</th>' + "".join(f"<td>{inline(c)}</td>" for c in r[1:]) + "</tr>"
        for r in rows)
    return (f'<table class="{cls}"><caption class="sr">{html.escape(caption)}</caption>'
            f"<thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>")


# --- Shared page parts --------------------------------------------------------------------------

CSS = (HERE / "style.css").read_text() + (HERE / "uxglass.css").read_text()
FONT = "fonts/schibsted-grotesk-latin-wght-normal.woff2"
ORG_ID = SITE + "#ry-ops"
APP_ID = SITE + "#app"
ORG = {
    "@type": "Organization", "@id": ORG_ID, "name": BRAND, "url": BRAND_URL,
    "logo": {"@type": "ImageObject", "url": SITE + "ry-ops.png", "width": 512, "height": 512},
    "sameAs": ["https://github.com/ry-ops"],
}  # fmt: skip
THEME_JS = (
    'try{var t=localStorage.getItem("theme");if(t)document.documentElement.dataset.theme=t;'
    'if(localStorage.getItem("motion")==="off")document.documentElement.classList.add("still")}catch(e){}'
    'document.documentElement.classList.add("js")'
)


def csp() -> str:
    digest = base64.b64encode(hashlib.sha256(THEME_JS.encode()).digest()).decode()
    return (
        f"default-src 'self'; script-src 'self' 'sha256-{digest}'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; font-src 'self'; connect-src https://api.github.com; object-src 'none'; "
        "frame-src 'none'; base-uri 'self'; form-action 'none'"
    )


def ld_script(graph: list[dict]) -> str:
    blob = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
    return '<script type="application/ld+json">' + blob.replace("</", "<\\/") + "</script>"


OG_ALT = ("ux-glass by ry-ops: an iPhone's Notes app shown in a rounded, phone-shaped mirror window on a Linux "
          "desktop, with the AssistiveTouch pointer on it, and the worst pointer miss, the pointer's steps, its "
          "update rate and the number of keys in Help.")


def head(*, title: str, desc: str, url: str, depth: int, graph: list[dict], robots: str = "", demo: bool = False) -> str:
    up = "../" * depth
    css = CSS.replace("url(fonts/", f"url({up}fonts/")
    robots = robots or "index, follow, max-image-preview:large, max-snippet:-1"
    demo_js = f'\n<script src="{up}demo.js" defer></script>' if demo else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="{csp()}">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="{robots}">
<meta name="author" content="{BRAND}">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#f2f0e9">
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#181715">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{NAME} by {BRAND}">
<meta property="og:locale" content="en_US">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}og.png">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{html.escape(OG_ALT)}">
<meta property="og:logo" content="{SITE}ry-ops.png">
<meta property="article:author" content="{BRAND_URL}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title)}">
<meta name="twitter:description" content="{html.escape(desc)}">
<meta name="twitter:image" content="{SITE}og.png">
<meta name="twitter:image:alt" content="{html.escape(OG_ALT)}">
<link rel="icon" href="{up}favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{up}ry-ops.png">
<link rel="manifest" href="{up}site.webmanifest">
<link rel="author" href="{BRAND_URL}">
<link rel="alternate" type="text/plain" title="llms.txt" href="{up}llms.txt">
<link rel="alternate" type="application/json" title="ux-glass, as JSON" href="{up}ux-glass.json">
<link rel="preload" href="{up}{FONT}" as="font" type="font/woff2" crossorigin>
<script>{THEME_JS}</script>
{ld_script(graph)}
<style>{css}</style>
<script src="{up}site.js" defer></script>{demo_js}
</head>"""


NAV = [
    ("#demo", "Try it", False),
    ("#path", "How it works", True),
    ("#gestures", "Gestures", True),
    ("#install", "Install", False),
    ("#faq", "FAQ", False),
]


def logo() -> str:
    """ux-glass's mark: the tray icon from overlay/ui.py, a rounded phone outline with a dot."""
    return ('<svg class="logo" viewBox="0 0 44 44" aria-hidden="true" focusable="false">'
            f'<g fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">{art.LOGO_PATHS}</g></svg>')


def header() -> str:
    out = []
    for href, label, opt in NAV:
        out.append(f'<li{" class=opt" if opt else ""}><a href="{href}">{label}</a></li>')
    return f"""<body>
<a class="skip" href="#main">Skip to content</a>
{art.DEFS}
<header class="top">
<div class="wrap">
<a class="by" href="{BRAND_URL}" title="ry-ops.dev">{art.ryops("mark", "ry-ops")}</a>
<span class="sep" aria-hidden="true">/</span>
<a class="brand" href="./">{logo()}<span>{NAME}</span></a>
<nav aria-label="Main"><ul>
{chr(10).join(out)}
</ul></nav>
<a class="star" href="{REPO}" title="Star {NAME} on GitHub">{STAR}<span class="w">Star</span><span class="n" data-stars="{SLUG}"></span></a>
<button class="toggle" type="button" aria-label="Dark theme" aria-pressed="false">{art.SUN}{art.MOON}</button>
</div>
</header>"""


def share(url: str, text: str) -> str:
    u, t = quote(url, safe=""), quote(text, safe="")
    links = [
        ("X", f"https://x.com/intent/tweet?text={t}&url={u}"),
        ("LinkedIn", f"https://www.linkedin.com/sharing/share-offsite/?url={u}"),
        ("Bluesky", f"https://bsky.app/intent/compose?text={t}%20{u}"),
        ("Hacker News", f"https://news.ycombinator.com/submitlink?u={u}&t={t}"),
        ("Reddit", f"https://www.reddit.com/submit?url={u}&title={t}"),
    ]
    a = "".join(
        f'<a href="{html.escape(h)}" target="_blank" rel="noopener noreferrer">{n}<span class="sr"> (opens in a new tab)</span></a>'
        for n, h in links)
    return (
        f'<aside class="share" aria-label="Share this page"><span class="lbl">Share</span>{a}'
        f'<button class="copylink" type="button" data-url="{url}">Copy link</button>'
        f'<button class="native" type="button" data-url="{url}">Share…</button>'
        f'<a class="star" href="{REPO}">{STAR}Star on GitHub<span class="n" data-stars="{SLUG}"></span></a></aside>'
    )


def footer() -> str:
    project = [
        ("Source on GitHub", REPO),
        ("README", BLOB + "README.md"),
        ("Keys and gestures", BLOB + "overlay/README.md"),
        ("The Bluetooth bridge", BLOB + "bridge/README.md"),
        ("What iOS accepts", BLOB + "docs/spike-findings.md"),
        ("License (GPL-3.0)", BLOB + "LICENSE"),
    ]
    machine = [
        ("llms.txt", "llms.txt"),
        ("llms-full.txt", "llms-full.txt"),
        ("ux-glass.json", "ux-glass.json"),
        ("sitemap.xml", "sitemap.xml"),
    ]
    upstream = [
        ("UxPlay", S.uxplay_url()),
        ("BlueZ", "https://www.bluez.org/"),
        ("KDE Plasma", "https://kde.org/plasma-desktop/"),
        ("PyQt6", "https://www.riverbankcomputing.com/software/pyqt/"),
        ("AssistiveTouch", "https://support.apple.com/en-us/111794"),
    ]

    def col(title: str, links: list[tuple[str, str]]) -> str:
        lis = "".join(f'<li><a href="{h}">{t}</a></li>' for t, h in links)
        return f"<div><h2>{title}</h2><ul>{lis}</ul></div>"

    return f"""<footer class="foot">
<div class="wrap">
{share(SITE, TITLE)}
<div class="cols">
<div class="me">
<a class="by big" href="{BRAND_URL}">{art.ryops("mark")}<span>ry-ops</span></a>
<p>Hi, I'm Ryan, and ry-ops is the name I make things under. I build small tools for gadgets I own and share them openly, so anyone can see how they work. ux-glass is one of my side projects: it lets me use my iPhone from my Linux computer. Apple makes the iPhone, but it doesn't make ux-glass. You'll find more of my work at <a href="{BRAND_URL}">ry-ops.dev</a>.</p>
<p>This page rebuilds itself from ux-glass's own instructions and code every time I make a change, so it always matches the latest version.</p>
</div>
{col("Project", project)}
{col("Built on", upstream)}
{col("For machines", machine)}
</div>
<p class="legal">ux-glass by <a href="{BRAND_URL}">ry-ops</a>, under the GPL-3.0. {html.escape(S.trademark().split(" UxPlay is")[0])} UxPlay is a separate project by its own authors; ux-glass runs it as it comes from apt. KDE and Plasma are trademarks of KDE e.V.; Bluetooth is a trademark of the Bluetooth SIG; Linux is a trademark of Linus Torvalds. ux-glass isn't affiliated with any of them. Fonts: Schibsted Grotesk, Source Serif 4 and JetBrains Mono (SIL Open Font License).</p>
</div>
</footer>
</body>
</html>
"""


# --- Facts -------------------------------------------------------------------------------------

def facts() -> list[tuple[str, int, str, str]]:
    """(value, decimals, unit, label) for the hero's row, all from the code and the spike."""
    D = S.descriptors()
    return [
        (S.max_error(), 2, "%", "the worst pointer miss on a 3×3 grid"),
        (str(D.ABS_MAX), 0, "", "steps across the screen, each way"),
        (str(S.hover_hz()), 0, "", "pointer updates a second, at most"),
        (str(len(S.commands())), 0, "", "keys and gestures in Help"),
    ]


OG_LABELS = ("worst miss", "steps per axis", "updates a second", "keys in Help")


def og_facts() -> list[tuple[str, str]]:
    return [(v + u, label) for (v, _, u, _), label in zip(facts(), OG_LABELS)]


def og_stamp() -> dict:
    return {"facts": [[n, label] for n, label in og_facts()], "line": art.hero_click()[0]}


# --- Landing bands -----------------------------------------------------------------------------

def band(aid: str, q: str, n: int, run: str, body: str, *, alt: bool = False) -> str:
    return (
        f'<section class="band{" alt" if alt else ""}" id="{aid}" aria-labelledby="{aid}-h">'
        f'<div class="wrap"><span class="run"><b>{n:03d}</b> / {html.escape(run)}</span>'
        f'<h2 id="{aid}-h">{html.escape(q)}</h2>{body}</div></section>'
    )


def scene(fig_cls: str, *svgs: str, cap: str = "") -> str:
    fc = f'<figcaption class="sr">{html.escape(cap)}</figcaption>' if cap else ""
    return f'<figure class="{fig_cls} scene" data-scene>{"".join(svgs)}{fc}</figure>'


def hero() -> str:
    stats = "".join(
        f'<li><b><span data-count="{v}" data-dp="{dp}">{v}</span>{u}</b><span>{html.escape(label)}</span></li>'
        for v, dp, u, label in facts())
    return f"""<section class="hero" aria-labelledby="top-h">
<div class="wrap">
<span class="run"><b>000</b> / ux-glass · iPhone · KDE Plasma 6 · Bluetooth LE<span class="exp">Experimental</span></span>
<h1 id="top-h">Your iPhone, in a window on Linux<em>.</em> Click it, and the phone taps.</h1>
<p class="lede">{inline(S.tagline())} {inline(S.why_bluetooth())}</p>
<ul class="cta">
<li><a class="btn on" href="#demo">{art.PLAY}Try it here</a></li>
<li><a class="btn" href="{REPO}">{STAR}Star on GitHub<span class="n" data-stars="{SLUG}"></span></a></li>
<li><a class="btn ghost" href="#install">{art.DOWN}Install</a></li>
</ul>
<figure class="heroart scene" data-scene>
{art.hero()}
{art.hero(narrow=True)}
<figcaption class="sr">{html.escape(art.HERO_DESC)}</figcaption>
<button class="motion" type="button" aria-pressed="false">Pause motion</button>
</figure>
<ul class="facts">{stats}</ul>
<p class="lab">{art.ryops("mark")}<span>Made by <a href="{BRAND_URL}">ry-ops</a>. Free and open, under the GPL-3.0. Not made or endorsed by Apple.</span></p>
</div>
</section>"""


CARDS = [
    ("mirror", "One window, both directions",
     "Stock UxPlay receives the AirPlay picture. ux-glass lays its own window over it and sends what you do there back to the phone."),
    ("bt", "A Bluetooth mouse and keyboard",
     "The PC pairs with the iPhone as a Bluetooth LE mouse and keyboard, through BlueZ, with no sudo."),
    ("frame", "Shaped like the phone",
     "The mirror loses its title bar and black bars and gets a slim rounded bezel, with the close button in its top edge."),
    ("keys", "Keys where your fingers expect",
     "Keys are sent by position. Ctrl works as Cmd, F1 is the Home Screen and F2 opens the App Switcher."),
    ("restart", "It looks after itself",
     "It starts UxPlay and the bridge, restarts one that stops, and gives your window its title bar back when it quits."),
    ("tray", "A tray menu",
     "Help, step aside, landscape, reverse sideways swipe, start on login and Quit, with each helper's state on top."),
]


def what() -> str:
    lead, items, tail = S.one_app()
    lis = []
    for k, (ic, title, text) in enumerate(CARDS):
        lis.append(f'<li style="--i:{k}"><span class="n">{k + 1:02d}</span>{art.icon(ic)}'
                   f'<h3>{html.escape(title)}</h3><p>{html.escape(text)}</p></li>')
    answer = ("ux-glass is an app I wrote for Linux. It shows my iPhone's screen in a window on my KDE desktop and "
              "lets me use the phone from there: I click, drag, scroll and type in that window, and the phone does it. "
              "The picture comes over AirPlay, and the clicks and keys go back over Bluetooth.")
    parts = "".join(f"<li>{inline(sentence(cap(i)))}</li>" for i in items)
    return band("what", EXTRA["what"], 1, "What it is",
                f'<p class="answer lede">{html.escape(answer)}</p>'
                f'<p>{inline(lead)}</p><ul class="plainlist">{parts}</ul><p>{inline(tail)}</p>'
                f'<ul class="cards scene" data-scene="quiet">{"".join(lis)}</ul>', alt=True)


# --- The live demo -----------------------------------------------------------------------------

# KeyboardEvent.code to Linux evdev key code, for the keys a US keyboard has. The demo only needs
# the codes keymap.py knows; build() fails if one of these isn't in keymap.py.
CODE_TO_EVDEV = {
    "Escape": 1, "Digit1": 2, "Digit2": 3, "Digit3": 4, "Digit4": 5, "Digit5": 6, "Digit6": 7, "Digit7": 8,
    "Digit8": 9, "Digit9": 10, "Digit0": 11, "Minus": 12, "Equal": 13, "Backspace": 14, "Tab": 15,
    "KeyQ": 16, "KeyW": 17, "KeyE": 18, "KeyR": 19, "KeyT": 20, "KeyY": 21, "KeyU": 22, "KeyI": 23,
    "KeyO": 24, "KeyP": 25, "BracketLeft": 26, "BracketRight": 27, "Enter": 28, "KeyA": 30, "KeyS": 31,
    "KeyD": 32, "KeyF": 33, "KeyG": 34, "KeyH": 35, "KeyJ": 36, "KeyK": 37, "KeyL": 38, "Semicolon": 39,
    "Quote": 40, "Backquote": 41, "Backslash": 43, "KeyZ": 44, "KeyX": 45, "KeyC": 46, "KeyV": 47,
    "KeyB": 48, "KeyN": 49, "KeyM": 50, "Comma": 51, "Period": 52, "Slash": 53, "Space": 57,
    "CapsLock": 58, "ArrowUp": 103, "ArrowLeft": 105, "ArrowRight": 106, "ArrowDown": 108,
    "Home": 102, "End": 107, "PageUp": 104, "PageDown": 109, "Delete": 111,
}
MOD_TO_EVDEV = {"ControlLeft": 29, "ShiftLeft": 42, "AltLeft": 56, "MetaLeft": 125,
                "ControlRight": 97, "ShiftRight": 54, "AltRight": 100, "MetaRight": 126}
DEMO_LINE = "Typed on my PC."


def demo_tables() -> tuple[dict, dict]:
    km = S.keymap()
    keys = {c: km.EVDEV_TO_HID[e] for c, e in CODE_TO_EVDEV.items() if e in km.EVDEV_TO_HID}
    mods = {c: km.EVDEV_MODIFIERS[e] for c, e in MOD_TO_EVDEV.items()}
    S.need(all(c in keys for c in ("KeyT", "Space", "Period", "KeyH", "Enter")), "keymap.py maps the demo's keys")
    return keys, mods


def notes_box() -> tuple[float, float, float, float]:
    c, r = art.NOTES_AT
    x0, y0 = art.COLS[c], art.ROW0 + r * art.ROWSTEP
    return (round(x0 / art.SW, 4), round(y0 / art.SH, 4),
            round((x0 + art.TILE) / art.SW, 4), round((y0 + art.TILE) / art.SH, 4))


def sample_log() -> str:
    """What the demo shows before you touch it (and all it shows without JavaScript): the hero's
    story, as ux-glass sends it."""
    km = S.keymap()
    line, rep = art.hero_click()
    x, y = (float(v) for v in line.split()[1:3])
    rows = [
        (f"abs {x:.4f} {y:.4f} 0", "report 3 · " + art.spaced(S.abs_report(0, x, y)), "pointer moves to Notes"),
        (line, "report 3 · " + art.spaced(rep), "press"),
        (f"abs {x:.4f} {y:.4f} 0", "report 3 · " + art.spaced(S.abs_report(0, x, y)), "AssistiveTouch taps Notes, and it opens"),
    ]
    shift = km.ios_modifiers(km.EVDEV_MODIFIERS[42])
    t = km.EVDEV_TO_HID[20]
    rows += [
        (f"kbd {shift}", "report 1 · " + art.spaced(S.kbd_report(shift, [])), "Shift down"),
        (f"kbd {shift} {t}", "report 1 · " + art.spaced(S.kbd_report(shift, [t])), "T: the note says T"),
        ("homekey", "report 1 · " + art.spaced(S.kbd_report(0x08, [0x0B])) + " , then " + art.spaced(S.kbd_report(0, [])),
         "F1, sent as Cmd+H: the Home Screen"),
    ]
    out = []
    for ln, rp, why in reversed(rows):
        out.append(f'<li><span class="ln"><i>→ bridge</i> {html.escape(ln)}</span><span class="rp"><b>→ phone</b> {html.escape(rp)}</span>'
                   f'<span class="why">{html.escape(why)}</span></li>')
    return "".join(out)


def demo_band() -> str:
    keys, mods = demo_tables()
    box = ",".join(f"{v:g}" for v in notes_box())
    home_svg = (f'<svg class="art" viewBox="0 0 {art.SW:g} {art.SH:g}" preserveAspectRatio="none" aria-hidden="true" focusable="false">'
                f'{art.home()}{art.assistive_button()}</svg>')
    notes_html = ('<div class="page note" data-page="notes" hidden><div class="nav"><span>‹ Notes</span><span>Done</span></div>'
                  '<p class="when">14 December 2026 at 09:41</p><h4>From my PC</h4><div class="txt"></div></div>')
    pad = "".join(f'<button type="button" data-do="{k}">{html.escape(v)}</button>' for k, v in
                  [("tap", "Tap Notes"), ("type", "Type a line"), ("scroll", "Scroll"), ("home", "Home (F1)")])
    body = (
        '<p class="answer">Each click, scroll and key in the mirror window becomes one short line to the Bluetooth '
        "bridge, and the bridge turns it into a few bytes for the phone. The window below answers the way ux-glass does "
        "and shows those exact lines and bytes. It's a simulation in this page, so nothing is sent anywhere.</p>"
        f'<div class="demo" data-demo data-keys=\'{json.dumps(keys, separators=(",", ":"))}\' '
        f'data-mods=\'{json.dumps(mods, separators=(",", ":"))}\' data-notes="{box}" data-hz="{S.hover_hz()}" '
        f'data-line="{html.escape(DEMO_LINE)}">'
        '<div class="stage">'
        '<div class="mirror" tabindex="0" role="application" aria-roledescription="mock mirror window" '
        'aria-label="A mock ux-glass mirror window. Point, click, scroll or type here." aria-describedby="demo-hint">'
        f'<div class="scr"><div class="page" data-page="home">{home_svg}</div>{notes_html}'
        '<span class="dot"></span><span class="rip"></span></div>'
        '<span class="x" aria-hidden="true"></span><span class="grip" aria-hidden="true"></span></div>'
        f'<div class="pad" aria-label="Do it for me">{pad}</div></div>'
        '<div class="wire"><div class="hd"><b>What ux-glass sends</b><button type="button" data-do="clear">Clear</button></div>'
        f'<ol class="log" reversed>{sample_log()}</ol>'
        '<p class="hint" id="demo-hint">Click the window, then type: the keys go to the phone. Tab leaves the window. '
        "Click the Notes icon to open Notes, F1 goes home, F2 opens the App Switcher once it's set up. Newest line on top.</p>"
        "</div></div>"
    )
    return band("demo", EXTRA["demo"], 2, "Try it", body)


def path_band() -> str:
    lead, items = S.bridge_approach()
    ticks = "".join(f"<li>{inline(sentence(cap(i.rstrip(','))))}</li>" for i in items)
    rows = [[r[0], r[1], r[2], r[3]] for r in S.report_map()]
    line, rep = art.hero_click()
    body = (
        f'<p class="answer">{inline(S.why_bluetooth())}</p>'
        + scene("routeart", art.click_path(), art.click_path(narrow=True),
                cap=f"A click becomes {line} on the local socket, then report 3, bytes {art.spaced(rep)}, over Bluetooth LE.")
        + f'<p>{inline(S.overlay_lead())}</p>'
        + f'<h3 class="sub">The Bluetooth side</h3><p>{inline(lead)}</p><ul class="ticks">{ticks}</ul>'
        + table("The four reports the bridge offers the iPhone", ["Report", "What it is", "Bytes", "On the iPhone"], rows)
        + f'<p class="aside">The bridge\'s whole report map is {S.report_map_bytes()} bytes, and ux-glass uses '
          "the keyboard, the scroll wheel and the absolute mouse.</p>"
    )
    return band("path", EXTRA["path"], 3, "How it works", body, alt=True)


def gestures_band() -> str:
    lead, steps, other = S.app_switcher()
    rows = [[g, cap(r)] for g, r in S.gestures()]
    krows = [[k, cap(v)] for k, v in S.keys()]
    body = (
        '<p class="answer">Click to tap, flick sideways to change pages, scroll to scroll, and type. '
        "F1 goes to the Home Screen and F2 opens the App Switcher.</p>"
        + scene("routeart", art.gestures(), art.gestures(narrow=True),
                cap="A click taps, a quick drag sideways changes the Home Screen page, the wheel scrolls, F1 goes home.")
        + table("Mouse and trackpad over the mirror, and what the phone does", ["On the PC", "On the iPhone"], rows)
        + f'<p class="aside">{inline(S.bezel_note())}</p>'
        + '<h3 class="sub">Keys ux-glass keeps for itself</h3>'
        + table("ux-glass's own keys", ["Keys", "What they do"], krows)
        + f'<h3 class="sub">The App Switcher</h3><p>{inline(lead)}</p>'
        + '<ol class="plainlist">' + "".join(f"<li>{inline(s)}</li>" for s in steps) + "</ol>"
        + f'<p>{inline(other)}</p>'
    )
    return band("gestures", EXTRA["gestures"], 4, "Mouse and keyboard", body)


def _pills(keys: str) -> str:
    out = []
    for alt in re.split(r"\s{2}or\s{2}", keys):
        out.append("+".join(f'<span class="k">{html.escape(k.strip())}</span>' for k in alt.split(" + ")))
    return " or ".join(out)


def mocks() -> str:
    """ux-glass's own tray menu, Help window and stop message, as overlay/ui.py draws them."""
    checks = S.tray_checkable()
    lis = []
    for item in S.tray_menu():
        if item is None:
            lis.append('<li class="sep" role="separator"></li>')
        elif item.startswith("Starting"):
            lis.append(f'<li class="dim">{html.escape(S.status_line("running"))}</li>')
        else:
            on = item == "Start on login" and False
            cls = ["chk"] if item in checks else []
            if on:
                cls.append("on")
            if item == "Help":
                cls.append("sel")
            lis.append(f'<li{" class=" + chr(34) + " ".join(cls) + chr(34) if cls else ""}>{html.escape(item)}</li>')
    tray = (f'<div><div class="mock tray" role="img" aria-label="The ux-glass tray menu: {html.escape(", ".join(i for i in S.tray_menu() if i and not i.startswith("Starting")))}">'
            f'<ul>{"".join(lis)}</ul></div>'
            f'<p class="trayat"><svg viewBox="0 0 44 44" aria-hidden="true" focusable="false"><g fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round">{art.LOGO_PATHS}</g></svg>the tray icon</p></div>')
    rows = "".join(f'<tr><td>{_pills(k)}</td><td>{html.escape(v)}</td></tr>' for k, v in S.commands())
    helpw = (
        f'<div><div class="mock help"><div class="bar"><span>{html.escape(S.help_window_title())}</span><span></span></div>'
        f'<h4 class="mt">{html.escape(S.help_title())}</h4><p class="sub">{html.escape(S.help_sub())}</p>'
        f'<table><caption class="sr">Every key and gesture, as ux-glass\'s Help window lists them</caption><tbody>{rows}</tbody></table>'
        f'<p class="hn">{html.escape(S.app_switcher_setup())}</p><div class="close"><span>Close</span></div></div>'
        f'<div class="mock dialog" role="img" aria-label="The message ux-glass shows when a helper keeps failing">'
        f'<span class="mt">{html.escape(S.failure_title())}</span>'
        f'<p>{html.escape(S.failure_message(S.helper_labels()[1], S.log_dir() + "/bridge.log"))}</p>'
        '<div class="close"><span>OK</span></div></div></div>'
    )
    return f'<div class="mocks">{tray}{helpw}</div>'


def frame_band() -> str:
    lead, items = S.frame_mode()
    lis = "".join(f"<li>{inline(sentence(cap(i)))}</li>" for i in items)
    body = (
        f'<p class="answer">{inline(lead.rstrip(":"))}. It drops the title bar and the black bars and wears a slim '
        "rounded bezel in the m0n0 ink colours, so it looks like the iPhone sitting on your desktop.</p>"
        + scene("routeart", art.frame(), art.frame(narrow=True),
                cap="UxPlay's window with its title bar and black bars turns into frame mode: the phone's exact shape in a rounded bezel.")
        + f'<ul class="ticks">{lis}</ul>'
        + '<h3 class="sub">The tray menu, Help and the stop message</h3>'
          "<p>These are ux-glass's own windows, drawn here from the same words and colours the app uses. "
          "Help lists every key and gesture.</p>"
        + mocks()
    )
    return band("frame", EXTRA["frame"], 5, "Frame mode", body, alt=True)


def accuracy_band() -> str:
    rows = [[a, b] for a, b in S.requirements()]
    slow = S.report_interval()[1]
    body = (
        f'<p class="answer">Within about half a percent of the screen. Over a 3×3 grid, the worst miss was '
        f"{S.max_error()}%, because ux-glass points with an absolute mouse: one report puts the pointer exactly "
        "where you clicked, with no acceleration to fight.</p>"
        + scene("routeart", art.accuracy(), art.accuracy(narrow=True),
                cap=f"Nine targets, each hit within {S.max_error()}%. An absolute report gets there at once; the relative mouse takes about {S.relative_seconds()} s.")
        + f"<p>A relative mouse would have to creep there two counts at a time, one report every {slow} ms, to keep iOS "
          "from speeding it up. I measured that path too, and it's in the findings.</p>"
        + '<h3 class="sub">What the first test proved</h3>'
        + f'<p>{inline(S.spike_answer())}</p>'
        + table("What iOS accepts, from the spike's findings", ["Question", "Result"], rows)
        + f'<p class="aside">{inline(S.pointer_note().split(" Slice 2")[0])}</p>'
    )
    return band("accuracy", EXTRA["accuracy"], 6, "Accuracy", body)


def run_band() -> str:
    steps = "".join(f"<li>{inline(sentence(cap(s)))}</li>" for s in S.run_steps())
    quits = "".join(f"<li>{inline(sentence(cap(s)))}</li>" for s in S.quit_steps())
    opts = "".join(f"<li>{inline(o)}</li>" for o in S.options())
    body = (
        '<p class="answer">It checks nothing else is in the way, starts UxPlay and the Bluetooth bridge, and shows its '
        "window once the phone starts mirroring. If a helper stops, it brings it back, and when it quits it leaves your "
        "desktop as it found it.</p>"
        + f'<ol class="plainlist">{steps}</ol>'
        + scene("routeart", art.supervisor(), art.supervisor(narrow=True),
                cap="A helper that keeps crashing is restarted after 1, 2 and 4 seconds; the fourth failure in a minute stops ux-glass with a message.")
        + f'<p>{inline(S.restart_note())}</p>'
        + f'<div class="cols2"><div><h3>When it quits, it</h3><ul class="plainlist">{quits}</ul>'
          f'<p class="aside">{inline(S.logs_note())}</p></div>'
          f'<div><h3>Options</h3><ul class="plainlist">{opts}</ul></div></div>'
    )
    return band("run", EXTRA["run"], 7, "Running it", body, alt=True)


def limits_band() -> str:
    aid, q = QUESTIONS["Status and limits"]
    lead, items = S.limits()
    lis = "".join(f"<li>{inline(sentence(x))}</li>" for x in items)
    said = " ".join(plain(x).lower() for x in items)
    known = "".join(f"<li>{inline(x)}</li>" for x in S.known_limits() if "keyboard layout" not in plain(x).lower() or "keyboard layout" not in said)
    return band(aid, q, 8, "Status and limits",
                f'<p class="answer">{inline(lead)} It runs on one desktop, KDE Plasma 6 on Wayland, and I\'ve tested '
                "it with one iPhone and one PC.</p>"
                f'<ul class="plainlist">{lis}</ul><h3 class="sub">Known limits in the app</h3><ul class="plainlist">{known}</ul>')


def install_band() -> str:
    aid, q = QUESTIONS["Install"]
    after = "".join(f"<p>{inline(p)}</p>" for p in S.install_after())
    body = (
        '<p class="answer">Install four packages, run one script, then start ux-glass from the app menu. No sudo for '
        "ux-glass itself.</p>"
        + f'<p><strong>Needs:</strong> {inline(S.needs())}</p>'
        + code_block("git clone https://github.com/ry-ops/ux-glass.git\ncd ux-glass\n" + S.install_code(), "bash")
        + after
        + f'<p class="aside">{inline(S.tested_with())}</p>'
    )
    return band(aid, q, 9, "Install", body)


def phone_band() -> str:
    aid, q = QUESTIONS["Phone setup, once"]
    steps = "".join(f"<li>{inline(s)}</li>" for s in S.phone_steps())
    repair = "".join(f"<li>{inline(s)}</li>" for s in S.repair_steps())
    body = (
        '<p class="answer">Three things, once: turn on AssistiveTouch, pair the PC over Bluetooth, and, if you want F2 '
        "for the App Switcher, give that button its job.</p>"
        + scene("routeart", art.setup(), art.setup(narrow=True),
                cap="Three iPhone Settings screens: AssistiveTouch on, the PC paired over Bluetooth, and F2 set to the App Switcher.")
        + f'<ol class="steps">{steps}</ol>'
        + f'<h3 class="sub">If the phone stops answering</h3><p>Pair it again from scratch:</p><ol class="plainlist">{repair}</ol>'
    )
    return band(aid, q, 10, "Phone setup", body, alt=True)


def changes_band() -> str:
    rows = [[a, b] for a, b in S.host_changes()]
    brows = [[a, b, c] for a, b, c in S.bridge_host_changes()]
    body = (
        f'<p class="answer">Very little, and each change is undone when it quits. {inline(S.never_changed())}</p>'
        + table("What ux-glass changes on the PC, and how it's undone", ["What changes", "How it's undone"], rows)
        + '<h3 class="sub">On the Bluetooth side</h3>'
        + table("What the Bluetooth bridge changes, when, and how to undo it", ["What changes", "When", "How to undo it"], brows)
    )
    return band("changes", EXTRA["changes"], 11, "On your PC", body)


def layout_band() -> str:
    aid, q = QUESTIONS["Layout"]
    rows = [[a, b] for a, b in S.layout()]
    covers = "".join(f"<li>{inline(sentence(cap(c)))}</li>" for c in S.test_covers())
    body = (
        '<p class="answer">Python and a KWin script: the app in <code>overlay/</code>, the Bluetooth bridge in '
        "<code>bridge/</code>, a launcher, and the notes from building it in <code>docs/</code>.</p>"
        + table("ux-glass's folders", ["Folder", "What it is"], rows)
        + '<h3 class="sub">Tests</h3><p>The overlay and the supervisor have their own tests, run headless:</p>'
        + code_block("cd overlay\n" + S.test_command(), "bash")
        + f'<ul class="plainlist">{covers}</ul>'
        + f'<p class="aside">License: {inline(S.license_line())}</p>'
    )
    return band(aid, q, 12, "The code", body, alt=True)


def faq_band() -> str:
    items = []
    for k, (q, a) in enumerate(FAQ):
        items.append(
            f'<div class="qa" id="faq-{k + 1}"><h3 class="q">{inline(q)}</h3>'
            f'<div class="a">{inline(sentence(" ".join(a.split())))}</div></div>')
    return band("faq", EXTRA["faq"], 13, "FAQ", f'<div class="faq">{"".join(items)}</div>')


# --- JSON-LD -----------------------------------------------------------------------------------

def howtos() -> list[dict]:
    install = [
        ("Install the packages", plain(S.needs())),
        ("Run the install script", "Run ./install.sh from the ux-glass folder. It installs ~/.local/bin/ux-glass and a menu entry, with no sudo."),
        ("Start ux-glass", plain(S.install_after()[0])),
    ]
    phone = [plain(s) for s in S.phone_steps()]
    return [
        {
            "@type": "HowTo", "@id": SITE + "#howto-install", "name": "Install ux-glass on KDE Plasma 6",
            "tool": [{"@type": "HowToTool", "name": "KDE Plasma 6 on Wayland"}, {"@type": "HowToTool", "name": "BlueZ"}],
            "step": [{"@type": "HowToStep", "position": i + 1, "name": n, "text": t, "url": SITE + "#install"}
                     for i, (n, t) in enumerate(install)],
        },
        {
            "@type": "HowTo", "@id": SITE + "#howto-phone", "name": "Set up the iPhone for ux-glass",
            "supply": [{"@type": "HowToSupply", "name": "An iPhone with AssistiveTouch"}],
            "step": [{"@type": "HowToStep", "position": i + 1, "text": t, "url": SITE + "#phone"} for i, t in enumerate(phone)],
        },
    ]


def graph() -> list[dict]:
    when = S.last_commit_date()
    feats = [t for _, t, _ in CARDS]
    return [
        {"@type": "WebSite", "@id": SITE + "#website", "url": SITE, "name": NAME, "inLanguage": "en", "publisher": {"@id": ORG_ID}},
        ORG,
        {
            "@type": "WebPage", "@id": SITE + "#webpage", "url": SITE, "name": TITLE, "description": DESC,
            "isPartOf": {"@id": SITE + "#website"}, "about": {"@id": APP_ID}, "inLanguage": "en",
            "primaryImageOfPage": {"@type": "ImageObject", "url": SITE + "og.png", "width": 1200, "height": 630},
            "breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "ry-ops", "item": BRAND_URL},
                {"@type": "ListItem", "position": 2, "name": NAME, "item": SITE}]},
            "speakable": {"@type": "SpeakableSpecification", "cssSelector": [".hero .lede", ".answer", ".faq .a"]},
            "mentions": [
                {"@type": "SoftwareApplication", "name": "UxPlay", "url": S.uxplay_url()},
                {"@type": "SoftwareApplication", "name": "KDE Plasma", "url": "https://kde.org/plasma-desktop/"},
                {"@type": "SoftwareApplication", "name": "BlueZ", "url": "https://www.bluez.org/"},
                {"@type": "Product", "name": "iPhone"},
                {"@type": "Thing", "name": "AirPlay"},
                {"@type": "Thing", "name": "AssistiveTouch"},
                {"@type": "Thing", "name": "Bluetooth LE HID over GATT"},
            ],
            "dateModified": when, "author": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID},
        },
        {
            "@type": "SoftwareApplication", "@id": APP_ID, "name": NAME, "description": DESC,
            "applicationCategory": "UtilitiesApplication", "operatingSystem": "Linux (KDE Plasma 6 on Wayland)",
            "softwareRequirements": plain(S.needs()), "downloadUrl": REPO, "installUrl": SITE + "#install",
            "license": LICENSE_URL, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
            "isAccessibleForFree": True, "featureList": feats, "image": SITE + "og.png", "url": SITE, "sameAs": [REPO],
            "author": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID},
        },
        {
            "@type": "SoftwareSourceCode", "@id": SITE + "#source", "name": NAME, "codeRepository": REPO,
            "programmingLanguage": ["Python", "JavaScript"], "runtimePlatform": "Python 3, PyQt6, BlueZ over D-Bus, KWin",
            "license": LICENSE_URL, "targetProduct": {"@id": APP_ID}, "author": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID},
        },
        {
            "@type": "ItemList", "@id": SITE + "#commands", "name": "ux-glass's keys and gestures",
            "numberOfItems": len(S.commands()),
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": f"{k}: {v}", "url": SITE + "#gestures"}
                for i, (k, v) in enumerate(S.commands())],
        },
        {
            "@type": "FAQPage", "@id": SITE + "#faq",
            "mainEntity": [
                {"@type": "Question", "name": plain(q), "acceptedAnswer": {"@type": "Answer", "text": plain(sentence(a))},
                 "url": SITE + f"#faq-{k + 1}"}
                for k, (q, a) in enumerate(FAQ)],
        },
    ] + howtos()


# --- Page --------------------------------------------------------------------------------------

def landing() -> str:
    return (
        head(title=TITLE, desc=DESC, url=SITE, depth=0, graph=graph(), demo=True)
        + header()
        + '<main id="main">'
        + hero() + what() + demo_band() + path_band() + gestures_band() + frame_band() + accuracy_band()
        + run_band() + limits_band() + install_band() + phone_band() + changes_band() + layout_band() + faq_band()
        + "</main>" + footer()
    )


def page_404() -> str:
    page = (
        head(title="Page not found · ux-glass", desc="This page isn't on the ux-glass site.",
             url=SITE + "404.html", depth=0,
             graph=[{"@type": "WebPage", "@id": SITE + "404.html", "url": SITE + "404.html",
                     "name": "Page not found", "isPartOf": {"@id": SITE + "#website"}, "publisher": {"@id": ORG_ID}},
                    {"@type": "WebSite", "@id": SITE + "#website", "url": SITE, "name": NAME, "publisher": {"@id": ORG_ID}}, ORG],
             robots="noindex")
        + header()
        + '<main id="main"><section class="hero slim"><div class="wrap"><span class="run"><b>404</b> / Nothing mirrored</span>'
          '<h1>Nothing on this screen.</h1><p class="lede">The page you asked for isn\'t on this site. The mirror is back on the home page.</p>'
          f'<ul class="cta"><li><a class="btn on" href="{SITE}">Back to ux-glass</a></li>'
          f'<li><a class="btn" href="{SITE}#faq">FAQ</a></li></ul></div></section></main>'
        + footer()
    )
    page = re.sub(r'(href|src)="(?!https?:|#)(?:\./)?([^"]*)"', lambda m: f'{m.group(1)}="{SITE}{m.group(2)}"', page)
    page = re.sub(r'(href|src)="#(?!main)([^"]+)"', lambda m: f'{m.group(1)}="{SITE}#{m.group(2)}"', page)
    return page.replace("url(fonts/", f"url({SITE}fonts/")


# --- Machine-readable files --------------------------------------------------------------------

def llms_txt() -> str:
    pw, ph = S.aspect()
    return "\n".join([
        f"# {NAME}", "",
        f"> {plain(S.tagline())} {plain(S.why_bluetooth())}", "",
        f"Made by ry-ops ({BRAND_URL}). Free and open source under the GPL-3.0. Experimental. Runs on KDE Plasma 6 "
        f"on Wayland only; uses stock UxPlay for the AirPlay mirror and BlueZ for a Bluetooth LE HID mouse and keyboard "
        f"(HID over GATT). The pointer is an absolute mouse (0..{S.descriptors().ABS_MAX} per axis); worst measured "
        f"miss {S.max_error()}% over a 3x3 grid. Default phone aspect {pw}:{ph}. Not affiliated with Apple.", "",
        "## Pages", "",
        f"- [{NAME}]({SITE}): what it is, a live demo of the bytes it sends, how a click reaches the phone, gestures and "
        "keys, frame mode, accuracy, running it, limits, install, phone setup, what it changes on the PC, the code, FAQ",
        f"- [Everything in one file]({SITE}llms-full.txt)",
        f"- [ux-glass as JSON]({SITE}ux-glass.json)", "",
        "## Links", "",
        f"- [Source]({REPO})",
        f"- [README]({BLOB}README.md)",
        f"- [Keys and gestures]({BLOB}overlay/README.md)",
        f"- [The Bluetooth bridge]({BLOB}bridge/README.md)",
        f"- [What iOS accepts]({BLOB}docs/spike-findings.md)",
        f"- [ry-ops]({BRAND_URL})", "",
    ])


def llms_full() -> str:
    out = [llms_txt(), "", "## README", "", S.strip_html(S.readme()).strip(), "",
           "## overlay/README.md", "", S.overlay_md().strip(), "",
           "## bridge/README.md", "", S.bridge_md().strip(), "",
           "## FAQ", ""]
    out += [f"Q: {plain(q)}\nA: {plain(sentence(a))}\n" for q, a in FAQ]
    return "\n".join(out)


def uxglass_json() -> str:
    pw, ph = S.aspect()
    data = {
        "name": NAME, "url": SITE, "source": REPO, "license": S.license_id(), "status": "experimental",
        "by": {"name": BRAND, "url": BRAND_URL},
        "summary": plain(S.tagline()), "why_bluetooth": plain(S.why_bluetooth()),
        "needs": plain(S.needs()), "tested_with": S.versions(),
        "desktop": "KDE Plasma 6 on Wayland",
        "phone_aspect": f"{pw}:{ph}", "pointer": {"type": "absolute mouse", "max": S.descriptors().ABS_MAX,
                                                 "worst_miss_percent": float(S.max_error()), "hover_per_second": S.hover_hz()},
        "reports": [{"id": int(r[0]), "what": plain(r[1]), "bytes": plain(r[2]), "on_iphone": plain(r[3])} for r in S.report_map()],
        "socket": S.socket_name(),
        "gestures": [{"pc": plain(g), "iphone": plain(r)} for g, r in S.gestures()],
        "keys": [{"keys": plain(k), "does": plain(v)} for k, v in S.keys()],
        "help": [{"keys": k, "does": v} for k, v in S.commands()],
        "restart_after_seconds": list(S.restart_delays()), "fail_window_seconds": S.fail_window(),
        "options": [plain(o) for o in S.options()],
        "phone_setup": [plain(s) for s in S.phone_steps()],
        "limits": [plain(x) for x in S.limits()[1]] + [plain(x) for x in S.known_limits()],
    }
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def manifest() -> str:
    return json.dumps({
        "name": "ux-glass", "short_name": "ux-glass", "description": DESC,
        "start_url": "./", "scope": "./", "display": "browser",
        "background_color": "#f2f0e9", "theme_color": "#f2f0e9",
        "icons": [{"src": "ry-ops.png", "sizes": "512x512", "type": "image/png"},
                  {"src": "favicon.svg", "sizes": "any", "type": "image/svg+xml"}],
    }, indent=2) + "\n"


def sitemap() -> str:
    when = S.last_commit_date()
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"<url><loc>{SITE}</loc><lastmod>{when}</lastmod></url></urlset>\n")


def favicon() -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 44 44">'
            '<style>g{stroke:#161514}@media (prefers-color-scheme:dark){g{stroke:#f2f0e9}}</style>'
            f'<g fill="none" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">{art.LOGO_PATHS}</g></svg>\n')


# --- Social card -------------------------------------------------------------------------------

def draw_og() -> None:
    svg = art.social_card(og_facts()).encode()
    out = HERE / "og.png"
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        subprocess.run([rsvg, "-w", "1200", "-h", "630", "-o", str(out)], input=svg, check=True)
    else:
        import ctypes

        lib, cairo = ctypes.CDLL("librsvg-2.so.2"), ctypes.CDLL("libcairo.so.2")

        class Rect(ctypes.Structure):
            _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double), ("w", ctypes.c_double), ("h", ctypes.c_double)]

        lib.rsvg_handle_new_from_data.restype = ctypes.c_void_p
        lib.rsvg_handle_new_from_data.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_void_p]
        lib.rsvg_handle_render_document.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(Rect), ctypes.c_void_p]
        cairo.cairo_image_surface_create.restype = ctypes.c_void_p
        cairo.cairo_create.restype = ctypes.c_void_p
        cairo.cairo_create.argtypes = [ctypes.c_void_p]
        cairo.cairo_surface_write_to_png.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        h = lib.rsvg_handle_new_from_data(svg, len(svg), None)
        assert h, "librsvg couldn't read the social card"
        surf = cairo.cairo_image_surface_create(0, 1200, 630)
        assert lib.rsvg_handle_render_document(h, cairo.cairo_create(surf), ctypes.byref(Rect(0, 0, 1200, 630)), None)
        assert cairo.cairo_surface_write_to_png(surf, str(out).encode()) == 0
    (HERE / "og.json").write_text(json.dumps(og_stamp()) + "\n")


# --- Build -------------------------------------------------------------------------------------

def build(out: Path) -> None:
    secs = S.sections()[1]
    unknown = [k for k in secs if k not in QUESTIONS]
    S.need(not unknown, f"README has sections the site doesn't show: {unknown} (add them to QUESTIONS in site/build.py)")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    files = {
        "index.html": landing(),
        "404.html": page_404(),
        "llms.txt": llms_txt(),
        "llms-full.txt": llms_full(),
        "ux-glass.json": uxglass_json(),
        "site.webmanifest": manifest(),
        "sitemap.xml": sitemap(),
        "robots.txt": f"User-agent: *\nAllow: /\n\nSitemap: {SITE}sitemap.xml\n",
        "favicon.svg": favicon(),
        ".nojekyll": "",
    }
    for name, text in files.items():
        (out / name).write_text(text)
    for name in ("site.js", "demo.js", "og.png", "ry-ops.png"):
        shutil.copy(HERE / name, out / name)
    shutil.copytree(HERE / "fonts", out / "fonts")


if __name__ == "__main__":
    if sys.argv[1:] == ["--og"]:
        draw_og()
        print("drew", HERE / "og.png")
    else:
        dest = Path(sys.argv[1]) if sys.argv[1:] else ROOT / "_site"
        build(dest)
        print("built", dest)
