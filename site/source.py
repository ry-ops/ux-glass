"""Read ux-glass's repository for the site.

Everything the site states comes through here: the three READMEs (the app, the overlay and the
Bluetooth bridge), docs/SPEC.md and docs/spike-findings.md, and the app's own code. The code is
read two ways. The two modules that are plain Python with no desktop dependencies are imported and
used as they are: overlay/keymap.py (how a PC key becomes an iPhone key) and bridge/descriptors.py
(the HID reports the phone receives). The rest (overlay/overlay.py, overlay/ui.py,
overlay/services.py) need Qt or a desktop session, so their constants are read with the ast module
without running them.

If something this reads moves or is renamed, need() stops the build and names it, so the site
can't quietly ship a gap.
"""

from __future__ import annotations

import ast
import importlib.util
import re
import subprocess
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SourceError(SystemExit):
    pass


def need(cond: object, what: str) -> None:
    if not cond:
        raise SourceError(f"site/source.py: couldn't read {what} from the repository")


@cache
def text(rel: str) -> str:
    p = ROOT / rel
    need(p.exists(), rel)
    return p.read_text()


def readme() -> str:
    return text("README.md")


def overlay_md() -> str:
    return text("overlay/README.md")


def bridge_md() -> str:
    return text("bridge/README.md")


def spike_md() -> str:
    return text("docs/spike-findings.md")


def spec_md() -> str:
    return text("docs/SPEC.md")


def corpus() -> str:
    """Every doc the site quotes, for the tests that check a quote is really there."""
    return "\n".join((readme(), overlay_md(), bridge_md(), spike_md(), spec_md()))


# --- Markdown structure ------------------------------------------------------------------------

def split_sections(md: str, level: int = 2) -> tuple[str, dict[str, str]]:
    parts = re.split(rf"(?m)^{'#' * level} (.+)$", md)
    intro, rest = parts[0], parts[1:]
    return intro, {rest[i].strip(): rest[i + 1].strip() for i in range(0, len(rest), 2)}


@cache
def sections() -> tuple[str, dict[str, str]]:
    intro, secs = split_sections(readme())
    need(len(secs) >= 4, "the README's sections")
    return intro, secs


def section(name: str, md: str | None = None, what: str = "README") -> str:
    secs = split_sections(md)[1] if md is not None else sections()[1]
    need(name in secs, f"{what} section '## {name}'")
    return secs[name]


def osection(name: str) -> str:
    return section(name, overlay_md(), "overlay/README.md")


def bsection(name: str) -> str:
    return section(name, bridge_md(), "bridge/README.md")


def ssection(name: str) -> str:
    return section(name, spike_md(), "docs/spike-findings.md")


def table(md: str, n: int = 0) -> list[list[str]]:
    """The nth Markdown table in md, as rows of cells (header row dropped)."""
    tables = re.findall(r"((?:^\|.*\|[ \t]*\n?)+)", md, re.M)
    need(len(tables) > n, f"table {n + 1}")
    rows = [r.strip() for r in tables[n].strip().splitlines()]
    out = []
    for r in rows[2:]:
        cells = re.split(r"(?<!\\)\|", r.strip().strip("|"))
        out.append([c.strip().replace("\\|", "|") for c in cells])
    return out


def bullets(md: str) -> list[str]:
    """Top-level '- ' items, with their wrapped lines joined. A blank line or any other
    unindented line ends the list."""
    items: list[str] = []
    open_ = False
    for line in md.splitlines():
        if line.startswith("- "):
            items.append(line[2:].strip())
            open_ = True
        elif open_ and line.startswith("  ") and line.strip() and not line.lstrip().startswith(("- ", "|")):
            items[-1] += " " + line.strip()
        else:
            open_ = False
    return items


def numbered(md: str) -> list[str]:
    """'1. ' items, with their wrapped lines joined."""
    items: list[str] = []
    for line in md.splitlines():
        m = re.match(r"^\d+\. (.+)$", line)
        if m:
            items.append(m.group(1).strip())
        elif items and line.startswith("   ") and line.strip():
            items[-1] += " " + line.strip()
    return items


def paragraphs(md: str) -> list[str]:
    """Plain paragraphs (not lists, tables, code or headings), with lines joined."""
    md = re.sub(r"```.*?```", "", md, flags=re.S)
    out = []
    for block in re.split(r"\n\s*\n", md):
        b = block.strip()
        if not b or b.startswith(("- ", "|", "#", "1. ", ">")):
            continue
        out.append(" ".join(line.strip() for line in b.splitlines()))
    return out


def code(md: str, n: int = 0) -> str:
    blocks = re.findall(r"```\w*\n(.*?)```", md, re.S)
    need(len(blocks) > n, f"code block {n + 1}")
    return blocks[n].rstrip("\n")


# --- The top-level README ------------------------------------------------------------------------

def tagline() -> str:
    """The README's first paragraph: what ux-glass does."""
    intro, _ = sections()
    paras = paragraphs(intro.split("\n", 1)[1])
    need(paras and "iPhone" in paras[0], "the README's opening paragraph")
    return paras[0]


def why_bluetooth() -> str:
    """The README's second paragraph: AirPlay is video only, so control goes over Bluetooth."""
    intro, _ = sections()
    paras = paragraphs(intro.split("\n", 1)[1])
    need(len(paras) >= 2 and "Bluetooth" in paras[1], "the README's AirPlay/Bluetooth paragraph")
    return paras[1]


def one_app() -> tuple[str, list[str], str]:
    """'ux-glass is one app. It starts and watches the other pieces:', its two pieces, and the
    paragraph about the frame and the tray."""
    intro, _ = sections()
    # Bullet lines are matched one line at a time ([^\n]*, not .* under re.S): a "- " line or an
    # indented "  " continuation, so no line can be read two ways (no exponential backtracking).
    m = re.search(r"(ux-glass is one app\..*?:)\n((?:- [^\n]*\n(?:  [^\n]*\n)*)+)\n(.+?)(?:\n\n|$)", intro, re.S)
    need(m, "the README's 'one app' paragraph")
    return " ".join(m.group(1).split()), bullets(m.group(2)), " ".join(m.group(3).split())


def limits() -> tuple[str, list[str]]:
    sec = section("Status and limits")
    lead = sec.split("\n", 1)[0].strip()
    items = bullets(sec)
    need(len(items) >= 4, "the README's limits")
    return lead, items


def needs() -> str:
    m = re.search(r"Needs: (.+?)\.\n", section("Install"), re.S)
    need(m, "the README's 'Needs:' line")
    return " ".join(m.group(1).split()) + "."


def install_code() -> str:
    return code(section("Install"))


def install_after() -> list[str]:
    paras = paragraphs(section("Install"))
    need(len(paras) >= 3, "the README's install notes")
    return paras[1:]


def phone_steps() -> list[str]:
    steps = numbered(section("Phone setup, once"))
    need(len(steps) == 3, "the README's three phone setup steps")
    return steps


def layout() -> list[list[str]]:
    return table(section("Layout"))


def tested_with() -> str:
    m = re.search(r"(Tested with UxPlay [^\n]+(?:\n[^\n]+)*?\.)\n", section("Layout"))
    need(m, "the README's 'Tested with' line")
    return " ".join(m.group(1).split())


def history() -> str:
    m = re.search(r"History: (.+?)\n", section("Layout"))
    need(m, "the README's history line")
    return m.group(1).strip()


def license_line() -> str:
    m = re.search(r"License: (.+?)\n", section("Layout"))
    need(m, "the README's licence line")
    return m.group(1).strip()


def license_id() -> str:
    lic = text("LICENSE")
    need("GNU GENERAL PUBLIC LICENSE" in lic and "Version 3" in lic, "the GPL-3.0 LICENSE file")
    return "GPL-3.0"


def trademark() -> str:
    m = re.search(r"(ux-glass is not affiliated with.+)$", section("Layout").rstrip(), re.S)
    need(m, "the README's trademark line")
    return " ".join(m.group(1).split())


def uxplay_url() -> str:
    m = re.search(r"\((https://github\.com/FDH2/UxPlay)\)", readme())
    need(m, "UxPlay's upstream link")
    return m.group(1)


def versions() -> dict[str, str]:
    """What it was tested with: UxPlay, Plasma, BlueZ and the phone, from the README's line."""
    t = tested_with()
    m = re.search(r"UxPlay ([\d.]+).*?KDE Plasma (\d+).*?BlueZ ([\d.]+).*?an (iPhone [\w ]+?)\.$", t)
    need(m, "the versions in the 'Tested with' line")
    return {"uxplay": m.group(1), "plasma": m.group(2), "bluez": m.group(3), "phone": m.group(4)}


# --- The overlay README (the app) ----------------------------------------------------------------

def overlay_lead() -> str:
    intro = split_sections(overlay_md())[0]
    paras = paragraphs(intro.split("\n", 1)[1])
    need(len(paras) >= 3, "overlay/README.md's opening")
    return paras[1]


def frame_mode() -> tuple[str, list[str]]:
    intro = split_sections(overlay_md())[0]
    m = re.search(r"(In \*\*frame mode\*\*[^:]+:)\n((?:- [^\n]*\n(?:  [^\n]*\n)*)+)", intro)
    need(m, "overlay/README.md's frame mode list")
    return " ".join(m.group(1).split()), bullets(m.group(2))


def gestures() -> list[tuple[str, str]]:
    """'On the PC | On the iPhone', every row."""
    intro = split_sections(overlay_md())[0]
    rows = table(intro)
    need(len(rows) >= 10 and rows[0][1].startswith("AssistiveTouch pointer"), "overlay/README.md's gestures table")
    return [(a, b) for a, b in rows]


def bezel_note() -> str:
    intro = split_sections(overlay_md())[0]
    m = re.search(r"(Clicks on the bezel are never sent to the phone\.[^\n]*(?:\n[^\n]+)*)", intro)
    need(m, "overlay/README.md's bezel note")
    return " ".join(m.group(1).split())


def app_switcher() -> tuple[str, list[str], str]:
    intro = split_sections(overlay_md())[0]
    m = re.search(r"\*\*App Switcher setup \(once\)\.\*\* (.+?)\n1\.", intro, re.S)
    need(m, "overlay/README.md's App Switcher setup")
    steps = numbered(intro[intro.index("**App Switcher setup"):])[:3]
    tail = re.search(r"(Another way that needs no setup: .+?)\n", intro)
    need(tail and len(steps) == 3, "the App Switcher steps")
    return " ".join(m.group(1).split()), steps, tail.group(1).strip()


def menu() -> list[str]:
    items = bullets(osection("Menu and keys").split("| Key |")[0])
    need("Step aside;" in items, "the tray menu")
    return [i.rstrip(";.") for i in items]


def keys() -> list[tuple[str, str]]:
    rows = table(osection("Menu and keys"))
    need(len(rows) == 3, "the overlay's key table")
    return [(a, b) for a, b in rows]


def run_steps() -> list[str]:
    steps = numbered(osection("Run"))
    need(len(steps) == 3, "overlay/README.md's three start steps")
    return steps


def restart_note() -> str:
    paras = paragraphs(osection("Run"))
    hit = [p for p in paras if p.startswith("If a helper exits")]
    need(hit, "the restart paragraph")
    return hit[0].split(" Quit (")[0]


def quit_steps() -> list[str]:
    sec = osection("Run")
    part = sec[sec.index("If a helper exits"):sec.index("The children also die")]
    items = bullets(part)
    need(len(items) == 3, "what Quit does")
    return items


def logs_note() -> str:
    m = re.search(r"(Logs: .+?)\n\n", osection("Run"), re.S)
    need(m, "the logs line")
    return " ".join(m.group(1).split())


def options() -> list[str]:
    sec = osection("Run")
    items = bullets(sec[sec.index("Options:"):])
    need(len(items) >= 5, "the app's options")
    return [i.rstrip(";.") for i in items]


def host_changes() -> list[list[str]]:
    return table(osection("Host changes"))


def never_changed() -> str:
    m = re.search(r"(`~/\.uxplayrc` and UxPlay itself are never changed\.)", osection("Host changes"))
    need(m, "the 'never changed' line")
    return m.group(1)


def test_command() -> str:
    return code(osection("Tests"))


def test_covers() -> list[str]:
    return bullets(osection("Tests"))


def known_limits() -> list[str]:
    return bullets(osection("Known limits"))


# --- The bridge README ---------------------------------------------------------------------------

def bridge_answer() -> str:
    intro = split_sections(bridge_md())[0]
    m = re.search(r"\*\*Answer: (.+?)\*\*", intro)
    need(m, "the bridge README's answer")
    return m.group(1)


def bridge_approach() -> tuple[str, list[str]]:
    sec = bsection("Approach")
    lead = paragraphs(sec)[0]
    return lead, bullets(sec)


def bridge_host_changes() -> list[list[str]]:
    return table(bsection("Host changes"))


def hidctl() -> list[list[str]]:
    rows = table(bsection("Commands (`hidctl.py`)"))
    need(len(rows) >= 10, "hidctl's commands")
    return rows


def modes() -> str:
    m = re.search(r"Modes \(`--mode`\): (.+?)\.", bsection("Run"))
    need(m, "the bridge's modes")
    return m.group(1)


def repair_steps() -> list[str]:
    sec = bsection("Phone setup")
    part = sec[sec.index("### If the phone"):]
    steps = numbered(part)
    need(len(steps) == 3, "the re-pair steps")
    return steps


# --- Spike findings ------------------------------------------------------------------------------

def spike_answer() -> str:
    m = re.search(r"\*\*(Yes, the PC can drive the iPhone precisely)\*\*, (.+?)\n\n", ssection("Answer"), re.S)
    need(m, "the spike's answer")
    return f"{m.group(1)}, {' '.join(m.group(2).split())}"


def requirements() -> list[tuple[str, str]]:
    rows = table(ssection("Answer"))
    need(len(rows) == 7, "the spike's requirement table")
    return [(a, b) for a, b in rows]


@cache
def accuracy() -> list[tuple[float, float, float, float]]:
    """(target x, target y, error x, error y) as fractions of the screen, all nine points."""
    sec = ssection("Measurements")
    rows = table(sec)
    out = []
    for t, ex, ey in rows:
        m = re.fullmatch(r"\(([\d.]+), ([\d.]+)\)", t)
        need(m, f"accuracy target {t}")
        f = lambda s: float(s.replace("−", "-"))  # noqa: E731
        out.append((float(m.group(1)), float(m.group(2)), f(ex), f(ey)))
    need(len(out) == 9, "the nine accuracy points")
    return out


def max_error() -> str:
    m = re.search(r"\*\*Max error ([\d.]+)%\*\*", ssection("Answer"))
    need(m, "the spike's max error")
    return m.group(1)


def phone_px() -> tuple[int, int]:
    m = re.search(r"iPhone 17 Pro\s+Max: (\d+)×(\d+) px", spike_md())
    need(m, "the phone's pixel size")
    return int(m.group(1)), int(m.group(2))


def report_map() -> list[list[str]]:
    rows = table(ssection("Approach and HID descriptor"), 0)
    need(len(rows) == 4, "the spike's report map table")
    return rows


def report_map_bytes() -> int:
    m = re.search(r"mode `all`, (\d+) bytes", ssection("Approach and HID descriptor"))
    need(m, "the report map size")
    return int(m.group(1))


def relative_notes() -> list[str]:
    sec = ssection("Measurements")
    part = sec[sec.index("### Relative mouse"):sec.index("### Other observations")]
    items = bullets(part)
    need(len(items) == 3, "the relative mouse notes")
    return items


def relative_seconds() -> int:
    m = re.search(r"far target takes ~(\d+) s", spike_md())
    need(m, "how long a far relative move takes")
    return int(m.group(1))


def report_interval() -> tuple[int, int]:
    m = re.search(r"Reports sent every (\d+) ms are dropped.+?(\d+) ms is reliable", spike_md(), re.S)
    need(m, "the report interval finding")
    return int(m.group(1)), int(m.group(2))


def rounds() -> list[tuple[str, str]]:
    """The spike's five test rounds: (time span, what happened)."""
    sec = ssection("Rounds (chronological, for the record)")
    items = numbered(sec)
    need(len(items) == 5, "the five rounds")
    out = []
    for it in items:
        m = re.match(r"([\d:–]+Z), (.+)", it)
        need(m, f"round '{it[:30]}'")
        out.append((m.group(1), m.group(2)))
    return out


def risks() -> list[str]:
    return bullets(ssection("Risks and open questions for Slice 2"))


def pointer_note() -> str:
    m = re.search(r"- (The AssistiveTouch pointer \*\*is rendered in the AirPlay mirror\*\*.+?)\n- ", ssection("Measurements"), re.S)
    need(m, "the pointer-in-the-mirror note")
    return " ".join(m.group(1).split())


# --- SPEC ----------------------------------------------------------------------------------------

def intent() -> list[str]:
    paras = paragraphs(section("Intent", spec_md(), "docs/SPEC.md"))
    need(len(paras) >= 2, "the spec's intent")
    return paras


def out_of_scope() -> str:
    return " ".join(section("Out of scope", spec_md(), "docs/SPEC.md").split())


def slices() -> list[str]:
    _, secs = split_sections(spec_md())
    out = [k for k in secs if k.startswith("Slice")]
    need(len(out) == 2, "the spec's two slices")
    return out


# --- The app's own code --------------------------------------------------------------------------

@cache
def _module(rel: str) -> ast.Module:
    return ast.parse(text(rel))


def const(rel: str, name: str, cls: str | None = None):
    """A module-level (or class-level) constant, evaluated without running the module."""
    tree = _module(rel)
    body = tree.body
    if cls:
        hits = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls]
        need(hits, f"class {cls} in {rel}")
        body = hits[0].body
    for node in body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == name:
                    return eval(compile(ast.Expression(node.value), rel, "eval"), {"__builtins__": {}})  # noqa: S307
                if isinstance(tgt, ast.Tuple):
                    names = [e.id for e in tgt.elts if isinstance(e, ast.Name)]
                    if name in names:
                        vals = eval(compile(ast.Expression(node.value), rel, "eval"), {"__builtins__": {}})  # noqa: S307
                        return vals[names.index(name)]
    need(False, f"{name} in {rel}")


def aspect() -> tuple[int, int]:
    """The phone's portrait pixel size the overlay maps to (PHONE_ASPECT = W / H)."""
    m = re.search(r"PHONE_ASPECT = (\d+) / (\d+)", text("overlay/overlay.py"))
    need(m, "PHONE_ASPECT in overlay/overlay.py")
    return int(m.group(1)), int(m.group(2))


def hover_hz() -> int:
    return round(1 / const("overlay/overlay.py", "HOVER_MIN_INTERVAL"))


def bezel() -> dict:
    return {k.lower(): const("overlay/overlay.py", k, "Overlay") for k in ("BEZEL", "CORNER", "GRIP", "CLOSE_D")}


def restart_delays() -> tuple[int, ...]:
    return tuple(const("overlay/services.py", "RESTART_DELAYS"))


def fail_window() -> int:
    return int(const("overlay/services.py", "FAIL_WINDOW"))


def stop_grace() -> float:
    return float(const("overlay/services.py", "STOP_GRACE"))


def ink() -> dict[str, str]:
    """The m0n0 ink palette ux-glass draws its bezel, menu and Help window in (overlay/ui.py)."""
    names = ("BG", "TEXT", "WHITE", "G1", "G2", "G3", "G4", "G5", "G6")
    return {n: const("overlay/ui.py", n) for n in names}


def commands() -> list[tuple[str, str]]:
    """The Help window's list (overlay/ui.py COMMANDS): keys, what it does on the phone."""
    rows = const("overlay/ui.py", "COMMANDS")
    need(len(rows) >= 10, "COMMANDS in overlay/ui.py")
    return [tuple(r) for r in rows]


def help_sub() -> str:
    m = re.search(r'sub = QLabel\("(.+?)"\)', text("overlay/ui.py"))
    need(m, "the Help window's subtitle")
    return m.group(1)


def socket_name() -> str:
    m = re.search(r'"(ux-glass-hid\.sock)"', text("overlay/overlay.py"))
    need(m, "the bridge socket's name")
    return m.group(1)


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    need(spec and spec.loader, rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@cache
def keymap():
    """overlay/keymap.py, imported as it is (plain dicts and one function)."""
    return _load("overlay/keymap.py", "uxg_keymap")


@cache
def descriptors():
    """bridge/descriptors.py, imported as it is (report descriptors and struct builders)."""
    return _load("bridge/descriptors.py", "uxg_descriptors")


def abs_report(buttons: int, x: float, y: float) -> str:
    """What the bridge sends for 'abs X Y BTN': report 3's bytes, as its log prints them."""
    return descriptors().abs_mouse(buttons, x, y).hex()


def kbd_report(mods: int, keys: list[int]) -> str:
    return descriptors().keyboard(mods, keys).hex()


# --- git -----------------------------------------------------------------------------------------

def git(*args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def last_commit_date() -> str:
    """The day of the last commit, so two builds of one commit are identical."""
    d = git("log", "-1", "--format=%cs")
    need(re.fullmatch(r"\d{4}-\d{2}-\d{2}", d or ""), "the last commit's date (git log)")
    return d


def strip_html(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s)


# --- The tray and its windows (overlay/ui.py, overlay/overlay.py) ----------------------------------

def tray_menu() -> list[str | None]:
    """The tray menu as Tray.__init__ builds it: action labels in order, None for a separator."""
    src = text("overlay/ui.py")
    labels = dict(re.findall(r'self\.(a_\w+) = QAction\("([^"]+)"', src))
    m = re.search(r"for a in \(([^)]+)\):\s*\n\s*menu\.addSeparator\(\)", src)
    need(m and labels, "the tray menu in overlay/ui.py")
    out: list[str | None] = []
    for name in (x.strip() for x in m.group(1).replace("\n", " ").split(",")):
        if name == "None":
            out.append(None)
        else:
            out.append(labels[name.removeprefix("self.")])
    return out


def tray_checkable() -> set[str]:
    src = text("overlay/ui.py")
    return set(re.findall(r'QAction\("([^"]+)", menu, checkable=True', src))


def helper_labels() -> list[str]:
    """The two helpers' labels as the tray's first line names them (overlay/overlay.py)."""
    labels = re.findall(r'services\.Service\("\w+", services\.\w+\([^()]*\), log, changed,\s*label="([^"]+)"',
                        text("overlay/overlay.py"))
    need(len(labels) == 2, "the helpers' labels in overlay/overlay.py")
    return labels


def status_line(state: str = "running") -> str:
    """The tray's first menu line: ", ".join(f"{h.label}: {h.state}")."""
    return ", ".join(f"{label}: {state}" for label in helper_labels())


def failure_message(label: str, log_path: str) -> str:
    m = re.search(r'f"\{svc\.label\} (stopped working.+?)"\s*\n\s*f"(ux-glass has stopped\. Its log: )\{svc\.log_path\}"',
                  text("overlay/overlay.py"))
    need(m, "the failure dialog's words in overlay/overlay.py")
    return f"{label} {m.group(1)}{m.group(2)}{log_path}"


def failure_title() -> str:
    m = re.search(r'QMessageBox\.critical\(None, "([^"]+)"', text("overlay/overlay.py"))
    need(m, "the failure dialog's title")
    return m.group(1)


def help_title() -> str:
    m = re.search(r'title = QLabel\("([^"]+)"\)', text("overlay/ui.py"))
    need(m, "the Help window's title")
    return m.group(1)


def help_window_title() -> str:
    m = re.search(r'self\.setWindowTitle\("([^"]+)"\)', text("overlay/ui.py"))
    need(m, "the Help window's window title")
    return m.group(1)


def app_switcher_setup() -> str:
    """The Help window's note, as it reads before the PC's Bluetooth name is known."""
    src = text("overlay/ui.py")
    m = re.search(r'name = f\'.+?\' if pc_name else "([^"]+)"\s*\n\s*return \((.+?)\)\n', src, re.S)
    need(m, "app_switcher_setup in overlay/ui.py")
    parts = re.findall(r'f?"((?:[^"\\]|\\.)*)"', m.group(2))
    return "".join(parts).replace("{name}", m.group(1))


def log_dir() -> str:
    m = re.search(r"`(~/\.local/state/ux-glass)/uxplay\.log`", overlay_md())
    need(m, "the log folder in overlay/README.md")
    return m.group(1)
