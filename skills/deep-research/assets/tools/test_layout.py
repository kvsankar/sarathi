"""Page-frame rules that a stylesheet or script edit can quietly undo.

    python -m unittest discover -s tools -p "test_*.py"

Most of these read templates/static/ as text and need no browser.
TemplateSite builds a small corpus from tools/ and templates/ into a
temporary folder (it needs pandoc), and its browser checks of the spacing
properties and the folding contents need Playwright for Python with
Chromium; without them those checks skip. A headless pass over the built
site still checks how the frame looks.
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

# The spacing properties on :root of site.css and their defaults, which are
# the values the theme used before it had the properties.
SPACING = {
    "--line-height": "1.65",
    "--content-top": "6px",
    "--content-top-narrow": "14px",
    "--h1-margin-bottom": "6px",
    "--meta-margin-bottom": "22px",
    "--h2-margin-top": "36px",
    "--h2-margin-bottom": "10px",
    "--h3-margin-top": "26px",
    "--h3-margin-bottom": "8px",
    "--h4-margin-top": "20px",
    "--h4-margin-bottom": "6px",
    "--p-margin-top": "1em",
    "--p-margin-bottom": "1em",
    "--list-margin-top": "1em",
    "--list-margin-bottom": "1em",
    "--li-margin": "4px",
    "--summary-margin-bottom": "28px",
    "--blockquote-margin": "18px",
    "--pre-margin": "16px",
    "--math-margin": "14px",
    "--table-margin": "18px",
    "--table-line-height": "var(--line-height)",
    "--cell-padding": "7px 11px",
    "--figure-margin": "28px",
    "--hr-margin": "32px",
    "--toc-margin-bottom": "26px",
    "--block-margin": "18px",
}


def media_block(css: str, query: str) -> str:
    """The body of the first `@media <query> { ... }` block."""
    css = COMMENT_RE.sub("", css)
    start = css.index("@media " + query)
    i = css.index("{", start) + 1
    depth = 1
    for j in range(i, len(css)):
        if css[j] == "{":
            depth += 1
        elif css[j] == "}":
            depth -= 1
            if depth == 0:
                return css[i:j]
    raise ValueError(f"unclosed @media {query}")


def rule(css: str, selector: str) -> dict[str, str]:
    """The declarations of every rule whose selector is exactly `selector`."""
    decls: dict[str, str] = {}
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        if m.group(1).strip() != selector:
            continue
        for d in m.group(2).split(";"):
            if ":" in d:
                k, v = d.split(":", 1)
                decls[k.strip()] = v.strip()
    return decls


class SearchOnEveryPage(unittest.TestCase):
    """The search box is built on every page, with or without pictures."""

    def test_search_is_its_own_top_level_block(self):
        js = (STATIC / "site.js").read_text(encoding="utf-8")
        lines = js.splitlines()
        # Top-level blocks open with "(function () {" and close with "})();"
        # at column 0. The search block must be one of them, not nested in
        # the lightbox, which returns early on a page with no pictures.
        head = next(i for i, ln in enumerate(lines) if "search ---" in ln)
        self.assertTrue(lines[head].startswith("/*"), "search comment is indented: nested")
        opener = next(i for i in range(head + 1, len(lines)) if lines[i].strip().startswith("(function"))
        self.assertEqual(lines[opener], "(function () {", "search block is nested in another block")
        body = lines[opener + 1:next(i for i in range(opener, len(lines)) if lines[i] == "})();")]
        self.assertTrue(any('querySelector(".topbar")' in ln for ln in body))
        # No column-0 block is open at the search comment.
        depth = 0
        for ln in lines[:head]:
            if ln == "(function () {":
                depth += 1
            elif ln == "})();":
                depth -= 1
        self.assertEqual(depth, 0, "search comment sits inside an open top-level block")


class PhoneTopBar(unittest.TestCase):
    """On a phone the top bar wraps the search box onto a second row, so it
    grows with its rows instead of keeping the one-row desktop height."""

    def test_topbar_grows_below_861px(self):
        css = (STATIC / "site.css").read_text(encoding="utf-8")
        decls = rule(media_block(css, "(max-width: 860px)"), ".topbar")
        self.assertEqual(decls.get("height"), "auto")
        self.assertEqual(decls.get("min-height"), "var(--bar-h)")


class SpacingProperties(unittest.TestCase):
    """The theme's vertical spacing is set by properties on :root, so a site
    sets its own values in a stylesheet loaded after site.css."""

    def setUp(self):
        css = COMMENT_RE.sub("", (STATIC / "site.css").read_text(encoding="utf-8"))
        self.css = re.sub(r"@charset[^;]*;", "", css)

    def test_root_declares_each_default(self):
        root = rule(self.css, ":root")
        for name, default in SPACING.items():
            self.assertEqual(root.get(name), default, name)

    def test_each_property_is_used(self):
        body = self.css.replace(self.css[self.css.index(":root {"):self.css.index("}") + 1], "")
        for name in SPACING:
            self.assertIn(f"var({name})", body, f"{name} is set but no rule uses it")


# A page with every element the spacing properties set, under a contents list
# long enough to push the title off a phone's first screen when it is open.
SAMPLE_PAGE = """---
title: Layout sample
description: Every element the theme spaces, under a long contents list.
status: working
tags: [layout]
updated: 2026-10-23
toc: true
---

::: summary
- The first finding.
- The second finding.
:::

An opening paragraph.

""" + "".join(f"""## Section {n}

A paragraph in section {n}.

- An item
  - A nested item
- Another item

### Part {n}.1

> A quotation.

#### Detail {n}

```
code {n}
```

$$x^{n}$$

| Column | Value |
|---|---|
| a | {n} |

### Part {n}.2

A closing paragraph.

---

""" for n in range(1, 11))


def build_template_site(root: Path) -> Path:
    """Build a small corpus from these tools and templates under `root`, and
    return the built page that has every spaced element."""
    shutil.copytree(TOOLS, root / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(TEMPLATES, root / "templates")
    pages = {
        "_index.md": "---\ntitle: Home\ndescription: A sample corpus.\n---\n\nHome.\n",
        "05-primer/_index.md": "---\ntitle: Primer\ndescription: Background.\norder: 5\n---\n\nPrimer.\n",
        "05-primer/layout-sample.md": SAMPLE_PAGE,
    }
    for rel, text in pages.items():
        path = root / "content" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    (root / "url-names.tsv").write_bytes(b"folder\turl\n")
    for tool in ("merge_refs.py", "build.py"):
        subprocess.run([sys.executable, str(root / "tools" / tool), "--quiet"] if tool == "build.py"
                       else [sys.executable, str(root / "tools" / tool)],
                       cwd=root, check=True, capture_output=True)
    return root / "site" / "primer" / "layout-sample.html"


# (selector, computed property, spacing property, default, value an override
# sets). A value in em or with no unit scales with the element's font size. A
# row with no property checks that an existing rule keeps its value.
WIDE_ROWS = [
    ("body", "lineHeight", "--line-height", "1.65", "1.5"),
    (".crumbs", "marginBottom", "--content-top", "6px", "9px"),
    (".doctitle", "marginBottom", "--h1-margin-bottom", "6px", "15px"),
    (".metablock", "marginBottom", "--meta-margin-bottom", "22px", "13px"),
    (".doc > h2", "marginTop", "--h2-margin-top", "36px", "27px"),
    (".doc > h2", "marginBottom", "--h2-margin-bottom", "10px", "7px"),
    (".doc > h3", "marginTop", "--h3-margin-top", "26px", "19px"),
    (".doc > h3", "marginBottom", "--h3-margin-bottom", "8px", "5px"),
    (".doc > h4", "marginTop", "--h4-margin-top", "20px", "17px"),
    (".doc > h4", "marginBottom", "--h4-margin-bottom", "6px", "3px"),
    (".doc > p", "marginTop", "--p-margin-top", "1em", "3px"),
    (".doc > p", "marginBottom", "--p-margin-bottom", "1em", "12px"),
    (".doc > ul", "marginTop", "--list-margin-top", "1em", "2px"),
    (".doc > ul", "marginBottom", "--list-margin-bottom", "1em", "11px"),
    (".doc > ul > li", "marginTop", "--li-margin", "4px", "2px"),
    (".doc > ul ul", "marginTop", None, "0px", "0px"),
    (".doc > ul ul", "marginBottom", None, "0px", "0px"),
    (".doc .summary", "marginBottom", "--summary-margin-bottom", "28px", "16px"),
    (".doc .summary ul", "marginBottom", None, "10px", "10px"),
    (".doc > blockquote", "marginTop", "--blockquote-margin", "18px", "10px"),
    (".doc pre", "marginTop", "--pre-margin", "16px", "10px"),
    (".doc .mathblock", "marginTop", "--math-margin", "14px", "9px"),
    (".doc table", "marginTop", "--table-margin", "18px", "12px"),
    (".doc td", "lineHeight", "--table-line-height", "1.65", "1.45"),
    (".doc td", "paddingTop", "--cell-padding", "7px", "4px"),
    (".doc td", "paddingLeft", "--cell-padding", "11px", "8px"),
    (".doc figure", "marginTop", "--figure-margin", "28px", "20px"),
    (".doc > hr", "marginTop", "--hr-margin", "32px", "24px"),
]
NARROW_ROWS = [
    (".crumbs", "marginBottom", "--content-top-narrow", "14px", "11px"),
    (".toc-rail", "marginBottom", "--toc-margin-bottom", "26px", "12px"),
]
OVERRIDE_CSS = ":root{" + "".join(
    f"{var}:{other};" for _, _, var, _, other in WIDE_ROWS + NARROW_ROWS
    if var and var != "--cell-padding") + "--cell-padding:4px 8px;}"
FOLD_STATE_JS = """() => {
  const d = document.querySelector('.toc-rail > details.toc-fold');
  if (!d) return null;
  const s = d.querySelector(':scope > summary');
  const rail = document.querySelector('.toc-rail').getBoundingClientRect();
  return {open: d.open, text: s ? s.textContent.trim() : null,
          shown: !!(s && s.getClientRects().length),
          titleBottom: document.querySelector('.doctitle').getBoundingClientRect().bottom,
          besideText: rail.left >= document.querySelector('.colwrap .doc').getBoundingClientRect().right};
}"""


LAYOUT_JS = """() => {
  const s = document.getElementById('sidebar').getBoundingClientRect();
  const d = document.querySelector('.colwrap .doc').getBoundingClientRect();
  return {sideLeft: s.left, sideRight: s.right, sideW: s.width, docW: d.width};
}"""


@unittest.skipUnless(shutil.which("pandoc"), "needs pandoc")
class TemplateSite(unittest.TestCase):
    """A corpus built from the template: its spacing has the defaults and
    follows an override, and on a phone the contents fold to one line."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.page = build_template_site(Path(cls.tmp.name))
        cls.url = cls.page.as_uri()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_contents_are_a_folding_details(self):
        html = self.page.read_text(encoding="utf-8")
        self.assertIn('<aside class="toc-rail"><details class="toc-fold">'
                      '<summary>On this page</summary><nav class="toc"', html)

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

    def spacing_problems(self, page, rows, override: bool) -> list[str]:
        got = page.evaluate("""rows => rows.map(([sel, prop]) => {
            const e = document.querySelector(sel);
            if (!e) return null;
            const s = getComputedStyle(e);
            return [s[prop], parseFloat(s.fontSize)]; })""", [[r[0], r[1]] for r in rows])
        problems = []
        for (sel, prop, var, default, other), value in zip(rows, got):
            if value is None:
                problems.append(f"no element {sel}")
                continue
            want = other if override else default
            if want.endswith("px"):
                px = float(want[:-2])
            elif want.endswith("em"):
                px = float(want[:-2]) * value[1]
            else:
                px = float(want) * value[1]
            if abs(float(value[0].removesuffix("px")) - px) > 0.05:
                state = f"set to {other}" if override and var else "at its default"
                problems.append(f"{var or 'existing rule'} {state}: {sel} {prop} is "
                                f"{value[0]}, want {px:.2f}px")
        return problems

    def test_spacing_defaults_and_override(self):
        page = self.browser().new_page()
        problems = []
        for width, rows in ((1600, WIDE_ROWS), (390, NARROW_ROWS)):
            page.set_viewport_size({"width": width, "height": 900})
            page.goto(self.url, wait_until="load")
            page.evaluate("""() => document.querySelector('.colwrap .doc').insertAdjacentHTML(
                'beforeend', '<figure><svg width="10" height="10"></svg><figcaption>A caption.</figcaption></figure>')""")
            problems += [f"{width} px: {p}" for p in self.spacing_problems(page, rows, False)]
            page.add_style_tag(content=OVERRIDE_CSS)
            problems += [f"{width} px, override: {p}" for p in self.spacing_problems(page, rows, True)]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_wide_table_and_formula_scroll_in_their_own_box(self):
        """A wide table or formula must not widen the page, or the text."""
        page = self.browser().new_page()
        long = "<mrow>" + "<mi>wide</mi><mo>+</mo>" * 60 + "<mi>x</mi></mrow>"
        cells = "".join(f"<td>unbreakable_cell_{i}</td>" for i in range(12))
        for width in (390, 800, 1100):
            page.set_viewport_size({"width": width, "height": 900})
            page.goto(self.url, wait_until="load")
            got = page.evaluate("""([table, math]) => {
                const doc = document.querySelector('.colwrap .doc');
                doc.insertAdjacentHTML('beforeend', table + math);
                const t = doc.querySelector('table:last-of-type'), m = doc.querySelector('.mathblock:last-child');
                return {page: document.documentElement.scrollWidth,
                        table: t.scrollWidth > t.clientWidth, math: m.scrollWidth > m.clientWidth};
            }""", [f"<table><tbody><tr>{cells}</tr></tbody></table>",
                   f'<div class="mathblock"><math display="block">{long}</math></div>'])
            self.assertEqual(got, {"page": width, "table": True, "math": True}, f"at {width} px")

    def test_phone_contents_fold(self):
        page = self.browser().new_page(viewport={"width": 390, "height": 800})
        page.goto(self.url, wait_until="load")
        st = page.evaluate(FOLD_STATE_JS)
        self.assertIsNotNone(st, "no <details> in the contents rail")
        self.assertEqual((st["open"], st["text"], st["shown"]), (False, "On this page", True))
        self.assertLessEqual(st["titleBottom"], 800, "the title is below the first screen")
        summary = ".toc-rail > details.toc-fold > summary"
        opened = []
        for _ in range(2):
            page.click(summary)
            opened.append(page.evaluate(FOLD_STATE_JS)["open"])
        page.focus(summary)
        for key in ("Enter", "Enter", " ", " "):
            page.keyboard.press(key)
            opened.append(page.evaluate(FOLD_STATE_JS)["open"])
        self.assertEqual(opened, [True, False, True, False, True, False],
                         "click, click, Enter, Enter, Space, Space")

    def test_wide_window_keeps_the_open_rail(self):
        page = self.browser().new_page(viewport={"width": 1600, "height": 900})
        page.goto(self.url, wait_until="load")
        st = page.evaluate(FOLD_STATE_JS)
        self.assertIsNotNone(st, "no <details> in the contents rail")
        self.assertEqual((st["open"], st["shown"], st["besideText"]), (True, False, True))
        # Crossing the breakpoint gives the contents the state for the width.
        page.set_viewport_size({"width": 390, "height": 800})
        page.wait_for_timeout(100)
        self.assertFalse(page.evaluate(FOLD_STATE_JS)["open"], "open after narrowing to 390 px")
        page.set_viewport_size({"width": 1600, "height": 900})
        page.wait_for_timeout(100)
        self.assertTrue(page.evaluate(FOLD_STATE_JS)["open"], "closed after widening to 1600 px")

    def drag_nav_handle(self, page, dx):
        """Drag the navigation handle by dx pixels; return the layout after."""
        g = page.locator(".layout > .gutter").bounding_box()
        x, y = g["x"] + g["width"] / 2, g["y"] + 200
        page.mouse.move(x, y)
        page.mouse.down()
        for i in range(1, 11):
            page.mouse.move(x + dx * i / 10, y)
        page.mouse.up()
        return page.evaluate(LAYOUT_JS), x + dx

    def test_nav_handle_left_widens_the_text_not_the_navigation(self):
        page = self.browser().new_page(viewport={"width": 2200, "height": 900})
        page.goto(self.url, wait_until="load")
        before = page.evaluate(LAYOUT_JS)
        self.assertGreater(before["sideLeft"], 200, "the layout should be centred with a margin")
        # Into the free margin: the navigation keeps its width and moves
        # left, and the text column takes the room.
        after, pointer = self.drag_nav_handle(page, -150)
        self.assertAlmostEqual(after["sideW"], before["sideW"], delta=1)
        self.assertAlmostEqual(after["sideRight"], pointer, delta=4, msg="handle left the pointer")
        self.assertAlmostEqual(after["docW"], before["docW"] + 300, delta=6)
        # Past the margin the navigation narrows, and the text still widens.
        margin = after["sideLeft"]
        more, pointer = self.drag_nav_handle(page, -(margin + 60))
        self.assertAlmostEqual(more["sideLeft"], 0, delta=1)
        self.assertAlmostEqual(more["sideW"], after["sideW"] - 60, delta=4)
        self.assertAlmostEqual(more["sideRight"], pointer, delta=4, msg="handle left the pointer")
        self.assertGreater(more["docW"], after["docW"] + 2 * margin)
        # The widths hold across a reload.
        page.reload(wait_until="load")
        kept = page.evaluate(LAYOUT_JS)
        self.assertAlmostEqual(kept["sideW"], more["sideW"], delta=1)
        self.assertAlmostEqual(kept["docW"], more["docW"], delta=1)

    def test_nav_handle_right_widens_the_navigation(self):
        page = self.browser().new_page(viewport={"width": 2200, "height": 900})
        page.goto(self.url, wait_until="load")
        before = page.evaluate(LAYOUT_JS)
        after, pointer = self.drag_nav_handle(page, 60)
        self.assertAlmostEqual(after["sideRight"], pointer, delta=4, msg="handle left the pointer")
        self.assertGreater(after["sideW"], before["sideW"] + 100)
        self.assertAlmostEqual(after["docW"], before["docW"], delta=1)

    def test_no_script_shows_the_closed_line(self):
        ctx = self.browser().new_context(java_script_enabled=False,
                                         viewport={"width": 1600, "height": 900})
        page = ctx.new_page()
        page.goto(self.url, wait_until="load")
        st = page.evaluate(FOLD_STATE_JS)
        self.assertIsNotNone(st, "no <details> in the contents rail")
        self.assertEqual((st["open"], st["shown"]), (False, True))

    def test_toc_highlight_advances_monotonically_on_scroll(self):
        """Scrolling down moves the 'On this page' highlight monotonically
        through parent and child headings without jumping backward; scrolling
        up moves it monotonically back; clicking a child link highlights it."""
        page = self.browser().new_page(viewport={"width": 1440, "height": 900})
        page.goto(self.url, wait_until="load")
        ids = page.evaluate("""() => Array.from(document.querySelectorAll(".toc a[href^='#']"),
            a => decodeURIComponent(a.getAttribute("href").slice(1)))""")
        self.assertGreater(len(ids), 10)

        def active():
            return page.evaluate("""() => Array.from(document.querySelectorAll(".toc a.here"),
                a => decodeURIComponent(a.getAttribute("href").slice(1)))""")

        max_y = page.evaluate("document.documentElement.scrollHeight - window.innerHeight")
        # Scroll down in small steps so headings pass through the top header zone.
        down_indices = []
        for y in range(0, max_y + 1, 40):
            page.evaluate(f"window.scrollTo(0, {y})")
            page.wait_for_timeout(20)
            got = active()
            self.assertEqual(len(got), 1, f"at y={y}: expected 1 active TOC link, got {got}")
            idx = ids.index(got[0])
            if down_indices:
                self.assertGreaterEqual(
                    idx, down_indices[-1],
                    f"at y={y}: highlight jumped backward from {ids[down_indices[-1]]} to {got[0]}")
            down_indices.append(idx)

        self.assertGreater(len(set(down_indices)), 10, "highlight did not advance through sections")
        self.assertEqual(down_indices[0], 0)
        # Scroll back up monotonically.
        up_indices = []
        for y in range(max_y, -1, -40):
            page.evaluate(f"window.scrollTo(0, {y})")
            page.wait_for_timeout(20)
            got = active()
            self.assertEqual(len(got), 1, f"up at y={y}: expected 1 active TOC link, got {got}")
            idx = ids.index(got[0])
            if up_indices:
                self.assertLessEqual(
                    idx, up_indices[-1],
                    f"up at y={y}: highlight jumped forward from {ids[up_indices[-1]]} to {got[0]}")
            up_indices.append(idx)
        self.assertEqual(up_indices[-1], 0)

        # Clicking a child heading link highlights that exact child.
        child_id = next(i for i in ids if i.startswith("part-5"))
        page.click(f'.toc a[href="#{child_id}"]')
        page.wait_for_timeout(50)
        self.assertEqual(active(), [child_id])


if __name__ == "__main__":
    unittest.main()
