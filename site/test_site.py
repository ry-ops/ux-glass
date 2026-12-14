"""Checks for ux-glass's GitHub Pages site: python3 -m unittest discover -s site -p "test_*.py"

Standard library only. Builds the site twice into temporary folders and fails when the site and
the repository disagree (README, overlay and bridge docs, the spike's numbers, the key tables, the
report bytes), when the copy slips into the plural, when a link or anchor goes nowhere, when the
page loads anything from another origin, or when the two builds differ.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import art  # noqa: E402
import build as B  # noqa: E402
import source as S  # noqa: E402

PAGES = ["index.html", "404.html"]


class Page(HTMLParser):
    """Collects what the tests look at: ids, links, scripts, metas, headings and visible text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.links: list[tuple[str, str]] = []
        self.scripts: list[dict] = []
        self.meta: dict[str, str] = {}
        self.h1 = 0
        self.svgs: list[dict] = []
        self.text: list[str] = []
        self._skip = 0
        self._script: dict | None = None
        self._template = 0
        self.lang = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "template":
            self._template += 1
        if self._template:
            return
        if tag == "html":
            self.lang = a.get("lang", "")
        if "id" in a:
            self.ids.append(a["id"])
        for k in ("href", "src"):
            if k in a and tag not in ("use",):
                self.links.append((tag, a[k]))
        if tag == "meta":
            key = a.get("name") or a.get("property") or a.get("http-equiv")
            if key and key not in self.meta:
                self.meta[key] = a.get("content", "")
        if tag == "link" and a.get("rel") == "canonical":
            self.meta["canonical"] = a["href"]
        if tag == "h1":
            self.h1 += 1
        if tag == "svg":
            self.svgs.append(a)
        if tag == "script":
            self._script = {**a, "body": ""}
        if tag in ("script", "style", "svg"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "template":
            self._template -= 1
            return
        if self._template:
            return
        if tag == "script" and self._script is not None:
            self.scripts.append(self._script)
            self._script = None
        if tag in ("script", "style", "svg"):
            self._skip -= 1

    def handle_data(self, data):
        if self._script is not None:
            self._script["body"] += data
        elif not self._skip and not self._template:
            self.text.append(data)

    @property
    def visible(self) -> str:
        return re.sub(r"\s+", " ", "".join(self.text))


def parse(path: Path) -> Page:
    p = Page()
    p.feed(path.read_text())
    return p


def graph(page: Page) -> list[dict]:
    blobs = [json.loads(s["body"]) for s in page.scripts if s.get("type") == "application/ld+json"]
    assert len(blobs) == 1, "one JSON-LD block per page"
    return blobs[0]["@graph"]


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "a"
        B.build(cls.out)
        cls.pages = {name: parse(cls.out / name) for name in PAGES}
        cls.index = cls.pages["index.html"]
        cls.html = (cls.out / "index.html").read_text()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    # --- the files ---------------------------------------------------------------------------

    def test_files(self):
        for name in PAGES + ["llms.txt", "llms-full.txt", "ux-glass.json", "sitemap.xml", "robots.txt",
                             "site.webmanifest", "favicon.svg", ".nojekyll", "site.js", "demo.js", "og.png", "ry-ops.png"]:  # fmt: skip
            self.assertTrue((self.out / name).exists(), name)
        fonts = {p.name for p in (self.out / "fonts").iterdir()}
        for f in ("schibsted-grotesk-latin-wght-normal.woff2", "source-serif-4-latin-wght-normal.woff2",
                  "jetbrains-mono-latin-wght-normal.woff2", "OFL-SchibstedGrotesk.txt"):
            self.assertIn(f, fonts)

    def test_build_is_reproducible(self):
        again = Path(self.tmp.name) / "b"
        B.build(again)
        for p in sorted(self.out.rglob("*")):
            if p.is_file():
                self.assertEqual(p.read_bytes(), (again / p.relative_to(self.out)).read_bytes(), p.name)

    # --- search and sharing ------------------------------------------------------------------

    def test_meta(self):
        titles = set()
        for name, page in self.pages.items():
            m = page.meta
            self.assertEqual(page.lang, "en", name)
            self.assertEqual(page.h1, 1, f"{name} has one h1")
            self.assertLessEqual(len(m["description"]), 160, f"{name} description fits in a result")
            if name != "404.html":
                self.assertGreaterEqual(len(m["description"]), 70, name)
            for k in ("canonical", "og:title", "og:image", "og:image:alt", "twitter:card", "robots", "author", "theme-color", "viewport"):
                self.assertTrue(m.get(k), f"{name} {k}")
            self.assertIn("viewport-fit=cover", m["viewport"], "the page can reach under the iPhone's rounded corners")
            self.assertTrue(m["og:image"].startswith(B.SITE))
            titles.add(m["og:title"])
        self.assertEqual(len(titles), len(PAGES), "every page has its own title")
        self.assertIn("noindex", self.pages["404.html"].meta["robots"])
        self.assertNotIn("noindex", self.index.meta["robots"])

    def test_crawler_files(self):
        robots = (self.out / "robots.txt").read_text()
        self.assertIn(B.SITE + "sitemap.xml", robots)
        locs = [e.text for e in ET.parse(self.out / "sitemap.xml").getroot().iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        self.assertEqual(locs, [B.SITE])
        for name in ("llms.txt", "llms-full.txt"):
            t = (self.out / name).read_text()
            self.assertIn("https://ry-ops.dev", t)
            self.assertIn("Not affiliated with Apple", t)
            self.assertIn(S.max_error(), t)
        data = json.loads((self.out / "ux-glass.json").read_text())
        self.assertEqual(data["license"], S.license_id())
        self.assertEqual(data["pointer"]["max"], S.descriptors().ABS_MAX)
        self.assertEqual(len(data["help"]), len(S.commands()))
        self.assertEqual(len(data["reports"]), len(S.report_map()))
        man = json.loads((self.out / "site.webmanifest").read_text())
        self.assertEqual(man["name"], "ux-glass")

    def test_social_card(self):
        self.assertEqual(json.loads((HERE / "og.json").read_text()), B.og_stamp(), "run: python3 site/build.py --og")
        head = (HERE / "og.png").read_bytes()[:24]
        self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", head[16:24]), (1200, 630))

    def test_share_and_stars(self):
        for name, page in self.pages.items():
            hrefs = [h for _, h in page.links]
            for host in ("x.com/intent/tweet", "linkedin.com/sharing", "bsky.app/intent", "news.ycombinator.com/submitlink", "reddit.com/submit"):
                self.assertTrue(any(host in h for h in hrefs), f"{name} shares to {host}")
            self.assertTrue(any(h.rstrip("/") == "https://ry-ops.dev" for h in hrefs), f"{name} links ry-ops.dev")
        self.assertGreaterEqual(self.html.count(f'data-stars="{B.SLUG}"'), 3, "stars in the header, hero and share row")

    # --- answer engines ----------------------------------------------------------------------

    def test_structured_data(self):
        nodes = graph(self.index)
        types = {t for n in nodes for t in ([n["@type"]] if isinstance(n["@type"], str) else n["@type"])}
        for t in ("WebSite", "Organization", "WebPage", "SoftwareApplication", "SoftwareSourceCode", "FAQPage", "HowTo", "ItemList"):
            self.assertIn(t, types)
        ids = {n["@id"] for n in nodes if "@id" in n}

        def refs(x):
            if isinstance(x, dict):
                if set(x) == {"@id"}:
                    yield x["@id"]
                for v in x.values():
                    yield from refs(v)
            elif isinstance(x, list):
                for v in x:
                    yield from refs(v)

        for r in refs(nodes):
            self.assertIn(r, ids, "every @id reference joins up")
        app = next(n for n in nodes if n.get("@id") == B.APP_ID)
        self.assertNotIn("softwareVersion", app, "there's no release yet, so no version is claimed")
        self.assertIn("Plasma 6", app["operatingSystem"])
        page = next(n for n in nodes if n.get("@id") == B.SITE + "#webpage")
        self.assertEqual(page["dateModified"], S.last_commit_date())
        self.assertIn("speakable", page)
        self.assertIn("mentions", page)
        items = next(n for n in nodes if n["@type"] == "ItemList")
        self.assertEqual(items["numberOfItems"], len(S.commands()))

    def test_structured_data_is_visible(self):
        """Every FAQ answer, HowTo step and ItemList URL in the JSON-LD lands on the page."""
        nodes = graph(self.index)
        faq = next(n for n in nodes if n["@type"] == "FAQPage")
        text = self.index.visible
        for q in faq["mainEntity"]:
            self.assertIn(q["name"], text)
            self.assertIn(B.plain(q["acceptedAnswer"]["text"])[:60], text)

        def urls(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k == "url" and isinstance(v, str):
                        yield v
                    else:
                        yield from urls(v)
            elif isinstance(x, list):
                for v in x:
                    yield from urls(v)

        checked = 0
        for url in urls(nodes):
            if "#" in url and url.startswith(B.SITE):
                self.assertIn(url.split("#")[1], self.index.ids, url)
                checked += 1
        self.assertGreater(checked, 15)

    def test_faq_answers_are_the_docs(self):
        # Match word for word, ignoring Markdown line-wrapping and blockquote markers.
        corpus = " ".join(re.sub(r"(?m)^\s*>\s?", "", S.corpus()).split())
        for q, a in B.FAQ:
            self.assertIn(" ".join(a.split()).rstrip("."), corpus, f"FAQ answer to {q!r} isn't in the repo word for word")

    def test_every_readme_section_is_a_question(self):
        _, secs = S.sections()
        for key in secs:
            self.assertIn(key, B.QUESTIONS, f"README section {key!r} isn't on the site")
            aid, q = B.QUESTIONS[key]
            self.assertIn(aid, self.index.ids, key)
            self.assertIn(q, self.index.visible, key)

    def test_answers_follow_their_questions(self):
        for aid in [a for a, _ in B.QUESTIONS.values()] + [a for a in B.EXTRA if a != "faq"]:
            m = re.search(rf'<h2 id="{aid}-h">.*?</h2>(.*?)</section>', self.html, re.S)
            self.assertTrue(m, aid)
            self.assertIn('class="answer', m.group(1)[:400], f"{aid} opens with its answer")

    # --- what the page says ------------------------------------------------------------------

    def test_counts_match_the_source(self):
        for v, dp, _, label in B.facts():
            self.assertIn(f'data-count="{v}" data-dp="{dp}"', self.html, label)
        self.assertEqual(B.facts()[0][0], S.max_error())
        text = self.index.visible
        self.assertIn(f"{S.max_error()}%", text)
        self.assertIn(f"{S.report_map_bytes()} bytes", text)

    def test_demo_keys_are_the_overlays(self):
        """The demo's key tables are overlay/keymap.py's, keyed by the browser's key names."""
        km = S.keymap()
        m = re.search(r"data-keys='([^']+)' data-mods='([^']+)'", self.html)
        keys, mods = json.loads(m.group(1)), json.loads(m.group(2))
        for code, usage in keys.items():
            self.assertEqual(usage, km.EVDEV_TO_HID[B.CODE_TO_EVDEV[code]], code)
        for code, bit in mods.items():
            self.assertEqual(bit, km.EVDEV_MODIFIERS[B.MOD_TO_EVDEV[code]], code)
        self.assertEqual(keys["KeyA"], 0x04, "HID usage for A")
        self.assertIn(f'data-hz="{S.hover_hz()}"', self.html)

    def test_demo_bytes_are_the_bridges(self):
        """The sample transcript's bytes are the ones the bridge's own code packs."""
        line, rep = art.hero_click()
        x, y = (float(v) for v in line.split()[1:3])
        self.assertEqual(rep, S.abs_report(1, x, y))
        self.assertIn(art.spaced(rep), self.html)
        self.assertIn(escape(line), self.html)
        km = S.keymap()
        shift = km.ios_modifiers(km.EVDEV_MODIFIERS[42])
        self.assertIn(art.spaced(S.kbd_report(shift, [km.EVDEV_TO_HID[20]])), self.html)
        self.assertIn(art.spaced(S.kbd_report(0x08, [0x0B])), self.html, "homekey is Cmd+H")

    def test_demo_click_lands_on_notes(self):
        """The hero's click and the demo's Notes target are the same place on the drawn screen."""
        x0, y0, x1, y1 = B.notes_box()
        line, _ = art.hero_click()
        x, y = (float(v) for v in line.split()[1:3])
        self.assertTrue(x0 < x < x1 and y0 < y < y1, (x, y, B.notes_box()))

    def test_mockups_say_what_the_app_says(self):
        for item in S.tray_menu():
            if item and not item.startswith("Starting"):
                self.assertIn(escape(item), self.html, item)
        self.assertIn(escape(S.status_line("running")), self.html)
        for keys, action in S.commands():
            self.assertIn(escape(action), self.html, action)
        self.assertIn(escape(S.help_sub()), self.html)
        self.assertIn(escape(S.failure_title()), self.html)

    def test_says_who_made_it(self):
        text = self.index.visible
        self.assertIn("Not made or endorsed by Apple", text)
        self.assertIn("ux-glass isn't affiliated", text)
        self.assertIn("GPL-3.0", text)
        self.assertNotIn("glasspane", self.html.lower())

    def test_footer_about_is_plain(self):
        """The footer's about text names Ryan and reads for people who don't write code."""
        about = self.html.split('<div class="me">', 1)[1].split("</div>", 1)[0]
        text = re.sub(r"<[^>]+>", "", about)
        self.assertIn("Hi, I'm Ryan, and ry-ops is the name I make things under.", text)
        self.assertIn("ry-ops.dev", text)
        self.assertIn("doesn't make ux-glass", text, "the unofficial note is plain in the footer too")
        for word in ("push", "main", "drift", "repository", "repo", "README", "firmware", "commit", "deploy", "in the open"):
            self.assertNotRegex(text, rf"\b{re.escape(word)}\b", f"footer about uses jargon: {word!r}")

    def test_copy_says_i(self):
        for name, page in self.pages.items():
            hits = re.findall(r"\b(we|We|our|Our|us|We're|we're)\b", page.visible)
            self.assertFalse(hits, f"{name}: ry-ops copy is first person singular, not plural: {hits}")
        self.assertIn("I wrote", self.index.visible)

    def test_no_secrets_or_placeholders(self):
        for p in self.out.rglob("*"):
            if p.suffix in (".html", ".txt", ".json", ".xml", ".js"):
                t = p.read_text()
                for bad in ("TODO", "FIXME", "lorem", "Lorem", "XXX", "undefined", "None</", ">None<", "ghp_", "github_pat_"):
                    self.assertNotIn(bad, t, f"{p.name} contains {bad}")

    def test_private_notes_stay_off(self):
        for bad in ("private for now", "Personal project", "the person"):
            self.assertNotIn(bad, self.index.visible)

    def test_no_raw_markdown(self):
        for name, page in self.pages.items():
            text = page.visible
            for bad in ("**", "](", "[!IMPORTANT]", "<img", "<br"):
                self.assertNotIn(bad, text, f"{name} shows raw Markdown {bad!r}")

    # --- links, ids and code -----------------------------------------------------------------

    def test_links_resolve(self):
        for name, page in self.pages.items():
            here = (self.out / name).parent
            for tag, href in page.links:
                if href.startswith(("mailto:", "data:")) or (href.startswith("http") and not href.startswith(B.SITE)):
                    continue
                url = urlsplit(href)
                if href.startswith(B.SITE):
                    target = self.out / url.path[len("/ux-glass/"):]
                elif url.path:
                    target = (here / url.path).resolve()
                else:
                    target = self.out / name
                if target.is_dir() or str(target).endswith("/"):
                    target = target / "index.html"
                self.assertTrue(target.exists(), f"{name}: {href} goes nowhere")
                if url.fragment:
                    self.assertIn(url.fragment, parse(target).ids if target.suffix == ".html" else [], f"{name}: #{url.fragment} missing")

    def test_repo_links_exist(self):
        for name in PAGES:
            for m in re.finditer(r'href="https://github\.com/ry-ops/ux-glass/(?:blob|tree)/main/([^"#?]+)', (self.out / name).read_text()):
                self.assertTrue((B.ROOT / unescape(m.group(1))).exists(), m.group(1))

    def test_ids_are_unique(self):
        for name, page in self.pages.items():
            dup = {i for i in page.ids if page.ids.count(i) > 1}
            self.assertFalse(dup, f"{name} repeats ids {dup}")

    def test_no_third_party_code(self):
        for name, page in self.pages.items():
            for tag, href in page.links:
                if tag in ("script", "img", "iframe", "source", "video", "audio") or (tag == "link" and "fonts.googleapis" in href):
                    self.assertFalse(href.startswith("http") and not href.startswith(B.SITE), f"{name} loads {href}")
            self.assertNotIn("<iframe", (self.out / name).read_text())
        js = (self.out / "site.js").read_text()
        self.assertEqual(set(re.findall(r"https://[\w.-]+", js)), {"https://api.github.com"})
        demo = (self.out / "demo.js").read_text()
        self.assertFalse(re.findall(r"https?://", demo), "the demo talks to nothing")
        for call in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "localStorage"):
            self.assertNotIn(call, demo, f"the demo doesn't use {call}")

    def test_csp_allows_only_the_theme_script(self):
        digest = base64.b64encode(hashlib.sha256(B.THEME_JS.encode()).digest()).decode()
        for name, page in self.pages.items():
            csp = page.meta["Content-Security-Policy"]
            self.assertIn(f"'sha256-{digest}'", csp)
            self.assertIn("connect-src https://api.github.com", csp)
            for rule in ("object-src 'none'", "frame-src 'none'", "form-action 'none'", "base-uri 'self'"):
                self.assertIn(rule, csp)
            inline = [s for s in page.scripts if "src" not in s and s.get("type") != "application/ld+json"]
            self.assertEqual([s["body"] for s in inline], [B.THEME_JS], f"{name} has one inline script")

    def test_page_weight(self):
        self.assertLess((self.out / "index.html").stat().st_size, 320_000)
        self.assertLess((self.out / "site.js").stat().st_size, 12_000)
        self.assertLess((self.out / "demo.js").stat().st_size, 14_000)
        self.assertLess((self.out / "og.png").stat().st_size, 300_000)

    def test_phone_margins(self):
        """At least 20px a side on phones, and never under the iPhone's rounded corners."""
        css = B.CSS.replace(" ", "")
        for rule in (".wrap{padding-inline:max(20px,env(safe-area-inset-left),env(safe-area-inset-right))}",
                     ".foot{padding-bottom:max(28px,env(safe-area-inset-bottom))}"):
            self.assertTrue(rule in css, rule)

    # --- art and motion ----------------------------------------------------------------------

    def test_svgs_are_labelled(self):
        for name, page in self.pages.items():
            for a in page.svgs:
                if a.get("aria-hidden") == "true" or a.get("x") is not None:
                    continue
                self.assertEqual(a.get("role"), "img", f"{name}: {a.get('class')}")
                self.assertTrue(a.get("aria-label") or a.get("aria-labelledby"), f"{name}: {a.get('class')}")

    def test_motion_plays_once(self):
        anims = re.findall(r"<(?:animate|animateTransform|animateMotion|set)\b[^>]*>", self.html)
        self.assertTrue(anims)
        for a in anims:
            self.assertIn('begin="indefinite"', a)
            self.assertNotIn('repeatCount="indefinite"', a)
        css = B.CSS
        self.assertNotIn("infinite", css, "CSS motion plays once")
        for block in re.findall(r"@media \(prefers-reduced-motion:no-preference\)\{(.*?)\n\}", css, re.S):
            for rule in re.findall(r"[^{}]+\{[^{}]*animation:[^{}]*\}", block):
                if "animation:none" in rule:
                    continue
                self.assertTrue(".play" in rule or "view-transition" in rule, f"motion outside a playing scene: {rule[:80]}")

    def test_scenes(self):
        self.assertGreaterEqual(self.html.count("data-scene"), 8)
        for name in ("hero", "path", "gest", "frame", "acc", "sup", "setupflow"):
            for size in ("wide", "narrow"):
                self.assertIn(f'class="art {name} {size}"', self.html)

    def test_svg_transforms_measure_from_the_drawing(self):
        """style.css gives .art groups transform-box:fill-box, which moves every scaled shape in a
        real browser (librsvg ignores it). ux-glass's art uses transform attributes, so uxglass.css
        puts the box back on the view box, last."""
        self.assertIn(".art g,.art path,.art rect,.art circle{transform-box:view-box}", B.CSS)
        self.assertGreater(B.CSS.rindex("transform-box:view-box"), B.CSS.rindex("transform-box:fill-box"), "the override comes last")

    def test_palette_contrast(self):
        """Text colours pass WCAG AA on both backgrounds, light and dark."""

        def lum(h):
            c = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
            c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

        def ratio(a, b):
            la, lb = sorted((lum(a), lum(b)), reverse=True)
            return (la + 0.05) / (lb + 0.05)

        pal = {k: v for k, v in re.findall(r"(--[\w-]+):light-dark\((#[0-9a-f]{6},#[0-9a-f]{6})\)", B.CSS)}
        for fg in ("--ink", "--ink2", "--stone", "--accent-ink"):
            for bg in ("--bg", "--panel", "--desk", "--accent-wash"):
                for mode in (0, 1):
                    f, b = pal[fg].split(",")[mode], pal[bg].split(",")[mode]
                    self.assertGreaterEqual(ratio(f, b), 4.5, f"{fg} on {bg} ({'dark' if mode else 'light'})")


if __name__ == "__main__":
    unittest.main()
