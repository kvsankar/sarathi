"""Category colours, the site theme, content blocks and HTML figures.

    python -m unittest discover -s tools -p "test_*.py"

The requirement IDs (PAL, THEME, BLK, HFIG) are in the skill's
references/presentation.md and references/figures.md. The palette checks read
templates/static/site.css as text. The build checks need pandoc; the browser
checks need Playwright for Python with Chromium, and skip without them.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
TEMPLATES = TOOLS.parent / "templates"
STATIC = TEMPLATES / "static"
COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)

HUES = ["c1", "c2", "c3", "c4", "c5", "c6", "n"]
ROLES = ["", "-tint", "-ink", "-line"]
BLOCKS = ["cols", "panel", "callout", "steps", "flow", "legend", "chip", "key"]


def css_text() -> str:
    css = COMMENT_RE.sub("", (STATIC / "site.css").read_text(encoding="utf-8"))
    return re.sub(r"@charset[^;]*;", "", css)


def blocks_of(css: str, selector: str) -> list[str]:
    """The declaration bodies of every rule whose selector is exactly
    `selector`, at any nesting depth."""
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        if m.group(1).strip() == selector:
            out.append(m.group(2))
    return out


def props(body: str) -> dict[str, str]:
    decls = {}
    for d in body.split(";"):
        if ":" in d:
            k, v = d.split(":", 1)
            decls[k.strip()] = v.strip()
    return decls


def theme_tokens(css: str) -> dict[str, dict[str, str]]:
    """Custom properties per theme: light (:root), dark (data-theme), and the
    dark values used when the system asks for dark."""
    light, dark, system = {}, {}, {}
    for body in blocks_of(css, ":root"):
        light.update(props(body))
    for body in blocks_of(css, 'html[data-theme="dark"]'):
        dark.update(props(body))
    for body in blocks_of(css, 'html:not([data-theme="light"])'):
        system.update(props(body))
    return {"light": light, "dark": dark, "system": system}


def luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    channels = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted([luminance(a), luminance(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class CategoryColours(unittest.TestCase):
    """PAL-1 and PAL-2: seven colours, four roles, two themes, contrast."""

    def setUp(self):
        self.tokens = theme_tokens(css_text())

    def test_every_token_in_every_theme(self):
        for theme in ("light", "dark", "system"):
            for hue in HUES:
                for role in ROLES:
                    name = f"--{hue}{role}"
                    self.assertRegex(self.tokens[theme].get(name, ""), r"^#[0-9a-fA-F]{6}$",
                                     f"{theme} theme has no hex value for {name}")

    def test_system_dark_matches_manual_dark(self):
        for hue in HUES:
            for role in ROLES:
                name = f"--{hue}{role}"
                self.assertEqual(self.tokens["dark"].get(name), self.tokens["system"].get(name),
                                 f"{name} differs between the dark theme and the system dark theme")

    def test_contrast(self):
        problems = []
        for theme in ("light", "dark"):
            t = self.tokens[theme]
            if theme == "dark":
                base = {**self.tokens["light"], **t}
            else:
                base = t
            page, surface = base["--bg"], base["--surface"]
            for hue in HUES:
                solid = t.get(f"--{hue}")
                tint = t.get(f"--{hue}-tint")
                ink = t.get(f"--{hue}-ink")
                if not (solid and tint and ink):
                    problems.append(f"{theme} {hue}: missing tokens")
                    continue
                checks = [
                    ("solid on page", solid, page, 3.0),
                    ("solid on surface", solid, surface, 3.0),
                    ("ink on tint", ink, tint, 4.5),
                    ("ink on page", ink, page, 4.5),
                    ("ink on surface", ink, surface, 4.5),
                    ("text on tint", base["--text"], tint, 4.5),
                    ("dim text on tint", base["--text-dim"], tint, 4.5),
                    ("link on tint", base["--link"], tint, 4.5),
                ]
                for label, fg, bg, need in checks:
                    got = contrast(fg, bg)
                    if got < need:
                        problems.append(f"{theme} {hue} {label}: {got:.2f} < {need}")
        self.assertEqual(problems, [])

    def test_contrast_check_can_fail(self):
        # The same arithmetic flags a pair that is known to be too faint.
        self.assertLess(contrast("#999999", "#ffffff"), 3.0)
        self.assertGreater(contrast("#000000", "#ffffff"), 20.9)


class ColourClasses(unittest.TestCase):
    """PAL-3: a colour class sets the block colour properties; figures have
    classes for every hue."""

    def test_colour_class_sets_block_properties(self):
        css = css_text()
        for hue in HUES:
            bodies = blocks_of(css, f".{hue}")
            self.assertTrue(bodies, f"no rule for .{hue}")
            p = {}
            for b in bodies:
                p.update(props(b))
            for prop, role in (("--k", ""), ("--k-tint", "-tint"), ("--k-ink", "-ink"),
                               ("--k-line", "-line")):
                self.assertEqual(p.get(prop), f"var(--{hue}{role})", f".{hue} {prop}")

    def test_figure_classes_for_every_hue(self):
        css = css_text()
        for hue in HUES:
            for cls, prop in ((f"{hue}-fill", "fill"), (f"{hue}-tint", "fill"),
                              (hue, "stroke"), (f"{hue}-label", "fill")):
                bodies = blocks_of(css, f".figsvg .{cls}")
                self.assertTrue(bodies, f"no rule .figsvg .{cls}")
                self.assertIn(f"var(--{hue}", props(bodies[0]).get(prop, ""),
                              f".figsvg .{cls} {prop}")


class BlockStyles(unittest.TestCase):
    """BLK-1: every block has a rule, and colours come from tokens."""

    def test_every_block_has_a_rule(self):
        css = css_text()
        for block in BLOCKS:
            self.assertTrue(blocks_of(css, f".doc .{block}"), f"no rule .doc .{block}")

    def test_page_tags_keep_their_style(self):
        # The line of page facts already has .tag chips; a block class of
        # the same name would restyle them (compare_layout found it).
        self.assertFalse(blocks_of(css_text(), ".doc .tag"))

    def test_block_rules_use_no_literal_colours(self):
        css = css_text()
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
            sel = m.group(1).strip()
            if not any(re.search(rf"\.{b}\b", sel) for b in BLOCKS + ["fightml", "fr-"]):
                continue
            self.assertNotRegex(m.group(2), r"#[0-9a-fA-F]{3,6}\b|rgba?\(",
                                f"literal colour in {sel}")


# --------------------------------------------------------------------------- #
# a built sample corpus
# --------------------------------------------------------------------------- #

BLOCKS_PAGE = """---
title: Blocks
description: Every content block.
status: working
updated: 2026-12-04
---

::: summary
- One finding.
:::

## Columns

:::: cols
::: {.panel .c1}
#### On a drone
One ESC per motor.
:::
::: {.panel .c2}
#### On a humanoid
One servo drive per joint.
:::
::::

::: {.callout .c2}
Part of the actuator.
:::

::: {.callout .warn}
A warning.
:::

::: steps
1. Plan.
2. Fly.
:::

::: flow
- Sense
- Decide
- Act
:::

::: legend
[Software]{.key .c1} [Drive]{.key .c2} [Bought in]{.key .n}
:::

A line with a [chip]{.chip .c3} inside it, and a [local kind]{.mykind}.

## Chart

![Each layer runs its own loop.](img/ladder.html)
"""

FIGURE_SCRIPT = '''
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import HtmlFigure

f = HtmlFigure(title="Loop rates", desc="Rows of bars on a log axis.")
f.range_chart(
    rows=[
        {"label": "6 Applications", "sub": "What job to do", "lo": 0.01, "hi": 1,
         "value": "seconds", "cls": "c1", "href": "#columns"},
        {"label": "3 Robot OS", "sub": "Messages", "lo": 10, "hi": 1000,
         "value": "carries messages", "cls": "c1", "pattern": "hatch"},
        {"label": "1 Motor drive", "sub": "Current", "lo": 10000, "hi": 40000,
         "value": "10 to 40 kHz", "cls": "c2"},
    ],
    lo=0.01, hi=100000, log=True,
    ticks=[(0.1, "0.1 Hz"), (1, "1 Hz"), (100, "100 Hz"), (10000, "10 kHz")],
    head=("Layer", "Rate"),
)
f.save(__file__, "../../content/05-primer/img/ladder.html")
'''

THEME_CSS = """@font-face { font-family: "Sample"; src: url("fonts/sample.woff2") format("woff2"); }
:root { --software: var(--c1); }
.doc .mykind { font-weight: 600; }
"""


def make_corpus(root: Path, *, page: str = BLOCKS_PAGE, theme: str | None = THEME_CSS,
                font_row: bool = True) -> subprocess.CompletedProcess:
    """Build a sample corpus under `root` from these tools and templates."""
    shutil.copytree(TOOLS, root / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(TEMPLATES, root / "templates")
    content = root / "content"
    files = {
        "_index.md": "---\ntitle: Home\ndescription: A sample corpus.\n---\n\nHome.\n",
        "05-primer/_index.md": "---\ntitle: Primer\ndescription: Background.\norder: 5\n---\n\nPrimer.\n",
        "05-primer/blocks.md": page,
        "05-primer/images.tsv": ("# path\tkind\tlicence\tsource\tnote\ttitle\n"
                                 "05-primer/img/ladder.html\town\tOriginal generated chart\t"
                                 "tools/figures/ladder.py\tA test chart\tLoop rates chart\n"),
        "00-meta/_index.md": "---\ntitle: Meta\ndescription: Meta.\norder: 0\n---\n\nMeta.\n",
        "00-meta/figure-index.md": ("---\ntitle: Figure index\ndescription: Every picture.\n"
                                    "order: 1\ntoc: false\n---\n\n<!--FIGURES-->\n"),
    }
    for rel, text in files.items():
        path = content / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    if theme is not None:
        (content / "theme.css").write_bytes(theme.encode("utf-8"))
        (content / "fonts").mkdir()
        (content / "fonts" / "sample.woff2").write_bytes(b"wOF2 not a real font")
        if font_row:
            (content / "fonts.tsv").write_bytes(
                b"file\tfamily\tlicence\tsource\n"
                b"sample.woff2\tSample\tSIL Open Font License 1.1\thttps://example.org/sample\n")
    (root / "url-names.tsv").write_bytes(b"folder\turl\n")
    (root / "tools" / "figures" / "ladder.py").write_text(FIGURE_SCRIPT, encoding="utf-8")
    subprocess.run([sys.executable, str(root / "tools" / "figures" / "ladder.py")],
                   cwd=root, check=True, capture_output=True)
    subprocess.run([sys.executable, str(root / "tools" / "merge_refs.py")],
                   cwd=root, check=True, capture_output=True)
    return subprocess.run([sys.executable, str(root / "tools" / "build.py"), "--quiet"],
                          cwd=root, capture_output=True, text=True, encoding="utf-8")


def needs_pandoc(test):
    return unittest.skipIf(shutil.which("pandoc") is None, "needs pandoc")(test)


@needs_pandoc
class BuiltSite(unittest.TestCase):
    """THEME-1, THEME-2, BLK-2, HFIG-1 to HFIG-3 on a built sample corpus."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.proc = make_corpus(cls.root)
        cls.page = cls.root / "site" / "primer" / "blocks.html"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_build_succeeds(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)

    def test_theme_linked_after_site_css(self):
        html = self.page.read_text(encoding="utf-8")
        site = html.index('href="../assets/site.css"')
        theme = html.index('href="../assets/theme.css"')
        self.assertLess(site, theme)
        self.assertTrue((self.root / "site" / "assets" / "theme.css").exists())

    def test_no_theme_link_without_theme(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = make_corpus(Path(tmp), theme=None,
                               page=BLOCKS_PAGE.replace(", and a [local kind]{.mykind}", ""))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            html = (Path(tmp) / "site" / "primer" / "blocks.html").read_text(encoding="utf-8")
            self.assertNotIn("theme.css", html)

    def test_fonts_copied(self):
        self.assertTrue((self.root / "site" / "assets" / "fonts" / "sample.woff2").exists())

    def test_font_without_row_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = make_corpus(Path(tmp), font_row=False)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("sample.woff2", proc.stderr)

    def test_unknown_block_class_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = make_corpus(Path(tmp), page=BLOCKS_PAGE.replace("::: steps", "::: stpes"))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("stpes", proc.stderr)

    def test_unknown_span_class_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = make_corpus(Path(tmp), page=BLOCKS_PAGE.replace("{.chip .c3}", "{.chipp .c3}"))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("chipp", proc.stderr)

    def test_theme_class_is_allowed(self):
        # .mykind is defined only in theme.css, and the build accepted it.
        self.assertIn('class="mykind"', self.page.read_text(encoding="utf-8"))

    def test_blocks_render_as_divs_and_spans(self):
        html = self.page.read_text(encoding="utf-8")
        # Pandoc writes a block that opens with a heading as a <section>.
        self.assertRegex(html, r'<(div|section)[^>]* class="panel c1"')
        for needle in ('<div class="cols">', '<div class="callout c2">',
                       '<div class="steps">', '<div class="flow">', '<div class="legend">',
                       '<span class="chip c3">', '<span class="key c1">'):
            self.assertIn(needle, html)

    def test_html_figure_inlined(self):
        html = self.page.read_text(encoding="utf-8")
        self.assertNotIn('src="img/ladder.html"', html)
        self.assertNotIn("ladder.html", re.sub(r'data-figpath="[^"]*"', "", html))
        m = re.search(r'<div class="fightml"([^>]*)>', html)
        self.assertIsNotNone(m, "no div.fightml")
        attrs = m.group(1)
        self.assertIn('id="fig-ladder"', attrs)
        self.assertIn('data-figpath="05-primer/img/ladder.html"', attrs)
        self.assertIn('data-figtitle="Loop rates chart"', attrs)
        self.assertIn('role="group"', attrs)
        self.assertIn('aria-label="Each layer runs its own loop."', attrs)
        self.assertIn('href="#columns"', html)

    def test_figure_index_lists_chart_with_page_links(self):
        index = (self.root / "site" / "meta" / "figure-index.html").read_text(encoding="utf-8")
        self.assertIn('<div class="fightml"', index)
        self.assertIn("chart", index)
        self.assertNotIn('href="#columns"', index)
        self.assertIn('href="../primer/blocks.html#columns"', index)


class HtmlFigureLibrary(unittest.TestCase):
    """HFIG-4 and HFIG-5: the range chart, deterministic and literal-free."""

    def chart(self):
        sys.path.insert(0, str(TOOLS / "figures"))
        try:
            from figlib import HtmlFigure
        finally:
            sys.path.pop(0)
        f = HtmlFigure(title="T", desc="D")
        f.range_chart(rows=[{"label": "A", "sub": "a", "lo": 1, "hi": 100, "value": "1 to 100 Hz",
                             "cls": "c1", "href": "#a"},
                            {"label": "B", "lo": 1000, "hi": 1000, "value": "1 kHz",
                             "cls": "c2", "pattern": "hatch"}],
                      lo=0.1, hi=10000, log=True, ticks=[(1, "1 Hz"), (1000, "1 kHz")])
        return f.markup()

    def test_deterministic(self):
        self.assertEqual(self.chart(), self.chart())

    def test_rows_positions_and_classes(self):
        out = self.chart()
        self.assertEqual(out.count('class="fr-row'), 2)
        self.assertIn('href="#a"', out)
        self.assertIn("c1", out)
        self.assertIn("fr-hatch", out)
        # 1 to 100 on a log axis from 0.1 to 10000 starts at 20% and spans 40%.
        self.assertIn("--fr-x:20%;--fr-w:40%", out)

    def test_no_literal_colours(self):
        self.assertNotRegex(self.chart(), r"#[0-9a-fA-F]{3,6}\b|rgba?\(")


@needs_pandoc
class BuiltSiteInBrowser(unittest.TestCase):
    """BLK-1 and HFIG-4 in a real browser: no overflow at 390 px, columns
    side by side when wide, and chart labels above bars when narrow."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        proc = make_corpus(cls.root)
        if proc.returncode != 0:
            raise unittest.SkipTest("sample corpus did not build")
        cls.url = (cls.root / "site" / "primer" / "blocks.html").as_uri()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def browser(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("needs Playwright for Python")
        pw = sync_playwright().start()
        self.addCleanup(pw.stop)
        try:
            browser = pw.chromium.launch(headless=True)
        except Exception as exc:  # no Chromium installed for Playwright
            self.skipTest(f"needs Chromium for Playwright: {exc}")
        self.addCleanup(browser.close)
        return browser

    def layout(self, width: int, theme: str = "light") -> dict:
        # One Playwright instance per test: a second one in the same thread fails.
        if not hasattr(self, "_browser"):
            self._browser = self.browser()
        page = self._browser.new_page(viewport={"width": width, "height": 900})
        page.goto(self.url)
        page.evaluate("t => document.documentElement.setAttribute('data-theme', t)", theme)
        return page.evaluate("""() => {
            const r = s => document.querySelector(s).getBoundingClientRect();
            const panels = [...document.querySelectorAll('.cols > .panel')].map(p => p.getBoundingClientRect());
            const row = document.querySelector('.fr-row');
            const label = row.querySelector('.fr-label').getBoundingClientRect();
            const track = row.querySelector('.fr-track').getBoundingClientRect();
            const bar = row.querySelector('.fr-bar');
            const tag = getComputedStyle(document.querySelector('.chip.c3'));
            return {
              overflow: document.documentElement.scrollWidth - innerWidth,
              sameRow: Math.abs(panels[0].top - panels[1].top) < 1,
              labelAbove: label.bottom <= track.top + 1,
              barWidth: bar.getBoundingClientRect().width,
              tagBg: tag.backgroundColor, tagInk: tag.color,
              panelEdge: getComputedStyle(document.querySelector('.panel.c1')).borderLeftColor,
            };
        }""")

    def test_wide(self):
        got = self.layout(1200)
        self.assertLessEqual(got["overflow"], 0)
        self.assertTrue(got["sameRow"], "columns are not side by side at 1200 px")
        self.assertFalse(got["labelAbove"], "chart label sits above its bar at 1200 px")
        self.assertGreater(got["barWidth"], 0)

    def test_narrow(self):
        got = self.layout(390)
        self.assertLessEqual(got["overflow"], 0, "the page overflows at 390 px")
        self.assertFalse(got["sameRow"], "columns stay side by side at 390 px")
        self.assertTrue(got["labelAbove"], "chart label is not above its bar at 390 px")

    def test_chart_in_figure_index_cell_is_narrow(self):
        # The chart follows its own box, not the window: in the figure
        # index's narrow cell it changes shape even in a wide window.
        page = self.browser().new_page(viewport={"width": 1200, "height": 900})
        page.goto((self.root / "site" / "meta" / "figure-index.html").as_uri())
        above = page.evaluate("""() => {
            const row = document.querySelector('.fightml .fr-row');
            return row.querySelector('.fr-label').getBoundingClientRect().bottom
                <= row.querySelector('.fr-track').getBoundingClientRect().top + 1; }""")
        self.assertTrue(above, "chart label beside its bar in the figure index cell")

    def test_colours_follow_theme(self):
        light, dark = self.layout(1200, "light"), self.layout(1200, "dark")
        self.assertNotEqual(light["tagBg"], dark["tagBg"])
        self.assertNotEqual(light["panelEdge"], dark["panelEdge"])
        self.assertNotEqual(light["tagBg"], "rgba(0, 0, 0, 0)")


if __name__ == "__main__":
    unittest.main()
