"""The PNG downloads of the two maps, and the built architecture page.

    python -m unittest discover -s tools -p "test_*.py"

The unit tests need nothing. ExampleSite builds the example in
tools/examples/architecture/ into a temporary corpus (it needs pandoc); its
browser checks and the PNG export need Playwright for Python with Chromium
and skip without them:

    uv run --with playwright==1.58.0 python -m unittest discover -s tools -p "test_map_pngs.py"
"""
from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
TEMPLATES = TOOLS.parent / "templates"
EXAMPLE = TOOLS / "examples" / "architecture"
sys.path.insert(0, str(TOOLS))

import map_pngs as mp  # noqa: E402
import landscape_map as lm  # noqa: E402


def tiny_png(width: int, height: int) -> bytes:
    """A valid white PNG of the given size."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    raw = b"".join(b"\x00" + b"\xff" * (3 * width) for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def row(file: str, source: str, **kw) -> dict:
    r = {"file": file, "map": "architecture", "title": "Architecture: Layers, Logical",
         "caption": "The Layers tab in the Logical view.", "width": "12000",
         "height": "4000", "bytes": "2952557", "source": source}
    r.update(kw)
    return r


class PngSize(unittest.TestCase):
    def test_reads_width_and_height_from_the_header(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.png"
            p.write_bytes(tiny_png(7, 3))
            self.assertEqual(mp.png_size(p), (7, 3))

    def test_refuses_a_file_that_is_not_a_png(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.png"
            p.write_bytes(b"GIF89a....")
            with self.assertRaises(ValueError):
                mp.png_size(p)


class Scale(unittest.TestCase):
    """A browser captures at most 16,384 px in one image."""

    def test_twice_the_scale_when_it_fits(self):
        self.assertEqual(mp.scale_for(8000, 3000), 2)

    def test_lower_scale_for_a_wide_drawing(self):
        s = mp.scale_for(10000, 3000)
        self.assertLessEqual(10000 * s, 16384)
        self.assertGreater(s, 1.6)

    def test_tall_drawing_counts_too(self):
        self.assertLessEqual(12000 * mp.scale_for(3000, 12000), 16384)


class Manifest(unittest.TestCase):
    def test_rows_survive_a_write_and_a_read(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "manifest.tsv"
            rows = [row("img/maps/a.png", "abc"), row("img/maps/b.png", "abc", map="landscape")]
            mp.write_manifest(rows, path)
            self.assertEqual(mp.load_manifest(path), rows)

    def test_a_missing_manifest_has_no_rows(self):
        self.assertEqual(mp.load_manifest(Path(tempfile.gettempdir()) / "no-such-manifest.tsv"), [])


class Maps(unittest.TestCase):
    """A corpus has a map when it has its table: architecture.json for the
    diagram, landscape.tsv for the landscape map."""

    def test_no_maps_in_an_empty_corpus(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(mp.maps(Path(d)), {})

    def test_the_diagram_hashes_its_table_config_and_script(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copy(EXAMPLE / "architecture.json", root)
            shutil.copy(EXAMPLE / "architecture.tsv", root)
            found = mp.maps(root)
            self.assertEqual(list(found), ["architecture"])
            names = [p.name for p in found["architecture"]["sources"]]
            self.assertEqual(names, ["architecture.tsv", "architecture.json", "architecture_map.js"])
            self.assertEqual(found["architecture"]["page"], "architecture.html")
            h1 = mp.source_hash("architecture", root)
            cfg = root / "architecture.json"
            cfg.write_text(cfg.read_text(encoding="utf-8").replace("Logical", "Logic"),
                           encoding="utf-8")
            self.assertNotEqual(h1, mp.source_hash("architecture", root))

    def test_the_landscape_map(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "landscape.tsv").write_text("id\n", encoding="utf-8")
            self.assertEqual(list(mp.maps(root)), ["landscape"])


class Staleness(unittest.TestCase):
    def test_current_pngs_have_no_errors(self):
        self.assertEqual(mp.stale("architecture", [row("img/maps/a.png", "h1")], "h1"), [])

    def test_a_changed_table_makes_the_pngs_stale(self):
        errs = mp.stale("architecture", [row("img/maps/a.png", "old")], "new")
        self.assertEqual(len(errs), 1)
        self.assertIn("render_map_pngs.py", errs[0])

    def test_a_map_with_no_pngs_is_an_error(self):
        errs = mp.stale("landscape", [row("img/maps/a.png", "h1")], "h1")
        self.assertEqual(len(errs), 1)

    def test_the_hash_ignores_line_endings(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.tsv", Path(d) / "b.tsv"
            a.write_bytes(b"x\ny\n")
            b.write_bytes(b"x\r\ny\r\n")
            self.assertEqual(mp.files_hash([a]), mp.files_hash([b]))


class Gallery(unittest.TestCase):
    ROWS = [row("img/maps/architecture-layers-logical.png", "h"),
            row("img/maps/architecture-parts-logical.png", "h", width="2000", height="1000",
                bytes="512000", caption="The Parts tab in the Logical view.")]

    def test_one_lazy_figure_per_png_with_a_download_link(self):
        md = mp.gallery("architecture", self.ROWS)
        self.assertEqual(md.count("![The "), 2)
        self.assertEqual(md.count("{loading=\"lazy\"}"), 2)
        self.assertIn("[Download the PNG](img/maps/architecture-parts-logical.png){download=\"\"}", md)
        self.assertIn("## Download", md)
        self.assertIn(":::: {.map-gallery .map-architecture}", md)

    def test_download_link_is_outside_the_caption(self):
        # The figure index copies captions to another folder, where a
        # relative link in a caption would break.
        for line in mp.gallery("architecture", self.ROWS).splitlines():
            if line.startswith("!["):
                self.assertNotIn("Download", line)

    def test_caption_gives_pixels_and_file_size(self):
        md = mp.gallery("architecture", self.ROWS)
        self.assertIn("12,000 × 4,000 px, 2.8 MB", md)
        self.assertIn("2,000 × 1,000 px, 500 KB", md)

    def test_no_pngs_no_section(self):
        self.assertEqual(mp.gallery("landscape", self.ROWS), "")

    def test_landscape_page_has_the_gallery(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "landscape.tsv"
            src.write_text("\t".join(lm.COLUMNS) + "\nroot\t\tThe stack\tWhat it covers.\t\t\n"
                           "t1\troot\tSensing\tHow it senses.\t\t\n", encoding="utf-8")
            rows = lm.load(src)
        pngs = [row("img/maps/landscape-whole.png", "h", map="landscape",
                    title="Landscape map: all concepts", caption="The whole map.")]
        self.assertIn("img/maps/landscape-whole.png", lm.page(rows, "2026-12-05", pngs=pngs))
        self.assertNotIn("## Download", lm.page(rows, "2026-12-05", pngs=[]))


def needs_pandoc(test):
    return unittest.skipIf(shutil.which("pandoc") is None, "needs pandoc")(test)


def make_example_site(root: Path, big_png: tuple[int, int] = (12000, 300),
                      replace: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """The example architecture as a corpus under `root`, with one wide PNG
    in its Download section, built to site/. `replace` changes text in the
    example's config, table and pages before the build."""
    shutil.copytree(TOOLS, root / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(TEMPLATES, root / "templates")
    shutil.copytree(EXAMPLE, root, dirs_exist_ok=True)
    for path in [root / "architecture.json", root / "architecture.tsv",
                 *(root / "content").rglob("*.md")]:
        text = path.read_text(encoding="utf-8")
        for old, new in (replace or {}).items():
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")
    content = root / "content"
    (content / "_index.md").write_text(
        "---\ntitle: Home\ndescription: The example corpus.\n---\n\nHome.\n", encoding="utf-8")
    (content / "20-reports" / "_index.md").write_text(
        "---\ntitle: Reports\ndescription: Reports.\norder: 20\n---\n\nReports.\n", encoding="utf-8")
    meta = content / "00-meta"
    meta.mkdir()
    (meta / "_index.md").write_text("---\ntitle: Meta\ndescription: Meta.\norder: 0\n---\n\nMeta.\n",
                                    encoding="utf-8")
    (meta / "figure-index.md").write_text(
        "---\ntitle: Figure index\ndescription: Every picture.\norder: 1\ntoc: false\n---\n\n"
        "<!--FIGURES-->\n", encoding="utf-8")
    (root / "url-names.tsv").write_text("folder\turl\n", encoding="utf-8")
    folder = content / "img" / "maps"
    folder.mkdir(parents=True)
    png = folder / "architecture-layers-logical.png"
    png.write_bytes(tiny_png(*big_png))
    w, h = mp.png_size(png)
    mp.write_manifest([row("img/maps/architecture-layers-logical.png",
                           mp.source_hash("architecture", root), width=str(w), height=str(h),
                           bytes=str(png.stat().st_size))], folder / "manifest.tsv")
    (folder / "images.tsv").write_text(
        "# path\tkind\tlicence\tsource\tnote\ttitle\n"
        "img/maps/architecture-layers-logical.png\town\tOriginal generated image\t"
        "tools/figures/render_map_pngs.py\tA test PNG\tArchitecture: Layers, Logical\n",
        encoding="utf-8")
    for cmd in (["architecture_map.py", "--updated", "2026-12-06"], ["merge_refs.py"]):
        proc = subprocess.run([sys.executable, str(root / "tools" / cmd[0]), *cmd[1:]], cwd=root,
                              capture_output=True, text=True, encoding="utf-8")
        if proc.returncode != 0:
            return proc
    return subprocess.run([sys.executable, str(root / "tools" / "build.py"), "--quiet"], cwd=root,
                          capture_output=True, text=True, encoding="utf-8")


def browser_or_skip(case: unittest.TestCase):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        case.skipTest("needs Playwright for Python")
    pw = sync_playwright().start()
    case.addCleanup(pw.stop)
    try:
        browser = pw.chromium.launch(headless=True)
    except Exception as exc:  # no Chromium installed for Playwright
        case.skipTest(f"needs Chromium for Playwright: {exc}")
    case.addCleanup(browser.close)
    return browser


TITLE_OVERFLOWS = """([d, f]) => {
  const root = document.getElementById('archmap');
  root.querySelector('.ad-tab[data-depth="' + d + '"]').click();
  root.querySelector('.ad-facet[data-facet="' + f + '"]').click();
  const out = [];
  for (const g of root.querySelectorAll('.ad-box, .ad-band')) {
    const r = g.querySelector(':scope > .ad-rect');
    const head = g.querySelector(':scope > text.ad-head');
    if (!r || !head) continue;
    const x = +r.getAttribute('x'), w = +r.getAttribute('width');
    const b = head.getBBox();
    if (b.width && (b.x < x - 0.5 || b.x + b.width > x + w + 0.5))
      out.push(d + ' ' + f + ' ' + g.getAttribute('data-id') + ': ' + head.textContent +
               ' ' + Math.round(b.width) + ' in ' + Math.round(w));
  }
  return out;
}"""


def title_overflows(browser, page_path: Path, root: Path) -> list[str]:
    """The box and band titles that run past their box, in every tab and view."""
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    page.goto(page_path.as_uri())
    page.wait_for_selector("#archmap .ad-world")
    cfg = json.loads((root / "architecture.json").read_text(encoding="utf-8"))
    out = []
    for depth in (1, 2, 3):
        for facet in ["logical"] + [f["id"] for f in cfg["facets"]]:
            out += page.evaluate(TITLE_OVERFLOWS, [depth, facet])
    page.close()
    return out


@needs_pandoc
class LongTitle(unittest.TestCase):
    """A one-word parent title wider than its box: it cannot wrap at a space."""
    WORD = "Microcontrollerapplications"

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.proc = make_example_site(cls.root, replace={
            "\tApplications\t": "\t" + cls.WORD + "\t", "| Applications |": "| " + cls.WORD + " |"})
        cls.page = cls.root / "site" / "architecture.html"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_title_shrinks_to_fit_its_box(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        self.assertIn(self.WORD, (self.root / "content" / "architecture.md").read_text(encoding="utf-8"))
        browser = browser_or_skip(self)
        self.assertEqual(title_overflows(browser, self.page, self.root), [])


FLOW_PATHS = r"""([d, f, cols]) => {
  // Each flow's line as points, from its source to its arrowhead, and the
  // x range of each column's boxes.
  const root = document.getElementById('archmap');
  root.querySelector('.ad-tab[data-depth="' + d + '"]').click();
  root.querySelector('.ad-facet[data-facet="' + f + '"]').click();
  const rects = [...root.querySelectorAll('.ad-rect')].map(r => {
    const id = r.parentNode.getAttribute('data-id');
    return {id: id, x: +r.getAttribute('x'), y: +r.getAttribute('y'),
            w: +r.getAttribute('width'), h: +r.getAttribute('height')};
  });
  const range = {};
  for (const [col, ids] of Object.entries(cols)) {
    const mine = rects.filter(r => ids.includes(r.id));
    range[col] = [Math.min(...mine.map(r => r.x)), Math.max(...mine.map(r => r.x + r.w))];
  }
  const flows = {};
  for (const g of root.querySelectorAll('.ad-flow')) {
    const l = g.querySelector('.ad-flowline');
    let pts;
    if (l.tagName === 'line') pts = [[+l.getAttribute('x1'), +l.getAttribute('y1')],
                                     [+l.getAttribute('x2'), +l.getAttribute('y2')]];
    else pts = l.getAttribute('points').trim().split(/\s+/).map(p => p.split(',').map(Number));
    const t = g.querySelector('.ad-flowtext').getBBox();
    flows[g.getAttribute('data-id')] = {pts: pts, text: [t.x, t.y, t.width, t.height]};
  }
  return {rects: rects, range: range, flows: flows};
}"""


def segment_hits_rect(a, b, r, margin=0.5) -> bool:
    """Whether the straight segment a-b (horizontal or vertical) crosses the
    inside of rectangle r."""
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    return (x0 < r["x"] + r["w"] - margin and x1 > r["x"] + margin
            and y0 < r["y"] + r["h"] - margin and y1 > r["y"] + margin)


@needs_pandoc
class DistantFlow(unittest.TestCase):
    """A third column between the station and the service: the flows between
    them now cross a column, so they run under the columns."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        link = "20-reports/architecture.md#"
        cls.proc = make_example_site(cls.root, replace={
            '{"id": "service", "role": "loop"}':
                '{"id": "middle", "role": "stack"}, {"id": "service", "role": "loop"}',
            "service\t\tOff the station":
                "middle\t\tIn the middle\tA store between the two.\t\t" + link
                + "a-stack-on-the-station\t\t\t\n"
                "mid-store\tmiddle\tStore\tKeeps the readings for a long time.\t\t" + link
                + "ingest\tcloud\tslow\tteam\n"
                "service\t\tOff the station"})
        cls.page = cls.root / "site" / "architecture.html"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_flows_run_under_the_middle_column(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        browser = browser_or_skip(self)
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.goto(self.page.as_uri())
        page.wait_for_selector("#archmap .ad-world")
        sys.path.insert(0, str(self.root / "tools"))
        import architecture_map as am
        cfg = am.read_config(self.root / "architecture.json")
        rows = am.load(self.root / "architecture.tsv", cfg)
        am.check(rows, cfg, self.root / "content")
        cols = {g: [r["id"] for r in rows if r.get("group") == g and r["depth"] >= 1]
                for g in ("station", "middle", "service")}
        ends = {"flow-up": ("station", "service"), "flow-down": ("service", "station")}
        for depth in (1, 2, 3):
            for facet in ["logical"] + [f["id"] for f in cfg["facets"] if f["kind"] == "colour"]:
                with self.subTest(depth=depth, facet=facet):
                    got = page.evaluate(FLOW_PATHS, [depth, facet, cols])
                    self.assertEqual(sorted(got["flows"]), sorted(ends))
                    for fid, (src, dst) in ends.items():
                        pts = got["flows"][fid]["pts"]
                        lo, hi = got["range"][src]
                        self.assertTrue(lo <= pts[0][0] <= hi, (fid, "starts", pts, src))
                        lo, hi = got["range"][dst]
                        self.assertTrue(lo <= pts[-1][0] <= hi, (fid, "ends", pts, dst))
                        for a, b in zip(pts, pts[1:]):
                            for r in got["rects"]:
                                self.assertFalse(segment_hits_rect(a, b, r), (fid, a, b, r["id"]))
                        x, y, w, h = got["flows"][fid]["text"]
                        box = {"x": x, "y": y, "w": w, "h": h}
                        for r in got["rects"]:
                            self.assertFalse(segment_hits_rect((r["x"], r["y"]),
                                                               (r["x"] + r["w"], r["y"] + r["h"]),
                                                               box), (fid, "label on", r["id"]))
                        for other, o in got["flows"].items():
                            if other == fid:
                                continue
                            for a, b in zip(o["pts"], o["pts"][1:]):
                                self.assertFalse(segment_hits_rect(a, b, box),
                                                 (fid, "label crossed by", other))
        page.close()


@needs_pandoc
class ExampleSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.proc = make_example_site(cls.root)
        cls.page = cls.root / "site" / "architecture.html"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_build_succeeds(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)

    def test_page_has_the_gallery_and_the_png_link(self):
        html = self.page.read_text(encoding="utf-8")
        self.assertIn('data-png="img/maps/architecture-"', html)
        self.assertIn('class="map-gallery map-architecture"', html)

    def test_figure_index_loads_pictures_lazily(self):
        index = self.root / "site" / "meta" / "figure-index.html"
        imgs = re.findall(r"<img\b[^>]*>", index.read_text(encoding="utf-8"))
        self.assertTrue(imgs)
        self.assertEqual([i[:80] for i in imgs if 'loading="lazy"' not in i], [])

    def test_every_tab_and_view_draws(self):
        browser = browser_or_skip(self)
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.page.as_uri())
        page.wait_for_selector("#archmap .ad-world")
        cfg = json.loads((self.root / "architecture.json").read_text(encoding="utf-8"))
        rows = [line.split("\t") for line in
                (self.root / "architecture.tsv").read_text(encoding="utf-8").splitlines()[1:]]
        for depth in (1, 2, 3):
            for facet in ["logical"] + [f["id"] for f in cfg["facets"]]:
                with self.subTest(depth=depth, facet=facet):
                    got = page.evaluate("""([d, f]) => {
                      const root = document.getElementById('archmap');
                      root.querySelector('.ad-tab[data-depth="' + d + '"]').click();
                      root.querySelector('.ad-facet[data-facet="' + f + '"]').click();
                      return {
                        leaves: [...root.querySelectorAll('.ad-leaf')].map(g => g.getAttribute('data-id')),
                        classes: [...root.querySelectorAll('.ad-leaf')].map(g => g.getAttribute('class')),
                        legend: root.querySelector('.ad-legend').textContent,
                        png: (root.querySelector('.ad-png') || {}).href || '',
                        fills: [...root.querySelectorAll('.ad-leaf > .ad-rect')].map(r => getComputedStyle(r).fill),
                      };
                    }""", [depth, facet])
                    self.assertTrue(got["leaves"])
                    slug = ["layers", "parts", "components"][depth - 1]
                    self.assertTrue(got["png"].endswith(f"img/maps/architecture-{slug}-{facet}.png"),
                                    got["png"])
                    fc = next((f for f in cfg["facets"] if f["id"] == facet), None)
                    legend = cfg["logical"]["legend"] if fc is None else fc["legend"]
                    self.assertIn(legend, got["legend"])
                    if fc and fc["kind"] == "colour":
                        for v in fc["values"]:
                            self.assertIn(v["label"], got["legend"])
                        self.assertTrue(all(re.search(r"\bk-" + facet + r"-\d", c) for c in got["classes"]),
                                        got["classes"])
                        self.assertGreater(len(set(got["fills"])), 1)
                    if fc and fc["kind"] == "placement":
                        # A box appears once in each place it runs.
                        depth_of = {}
                        parent = {r[0]: r[1] for r in rows}
                        for r in rows:
                            d, cur = 0, r[0]
                            while parent[cur]:
                                cur, d = parent[cur], d + 1
                            depth_of[r[0]] = d
                        col = cfg["facets"][0]["column"]
                        ci = ["id", "parent", "label", "line", "examples", "link"].__len__() + \
                            [f["column"] for f in cfg["facets"]].index(col)
                        want = sum(len([x for x in r[ci].split(",") if x]) for r in rows
                                   if depth_of[r[0]] == depth
                                   or (depth_of[r[0]] < depth and depth_of[r[0]] > 0
                                       and not any(p[1] == r[0] for p in rows)))
                        self.assertEqual(len(got["leaves"]), want)
        self.assertEqual(errors, [])

    def test_no_name_runs_under_its_tag(self):
        # A word too long to fit beside the tag moves the name below it.
        browser = browser_or_skip(self)
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.goto(self.page.as_uri())
        page.wait_for_selector("#archmap .ad-world")
        cfg = json.loads((self.root / "architecture.json").read_text(encoding="utf-8"))
        for depth in (1, 2, 3):
            for facet in [f["id"] for f in cfg["facets"] if f["kind"] == "colour"]:
                with self.subTest(depth=depth, facet=facet):
                    hits = page.evaluate("""([d, f]) => {
                      const root = document.getElementById('archmap');
                      root.querySelector('.ad-tab[data-depth="' + d + '"]').click();
                      root.querySelector('.ad-facet[data-facet="' + f + '"]').click();
                      const out = [];
                      let tags = 0;
                      for (const g of root.querySelectorAll('.ad-leaf')) {
                        const tag = g.querySelector('.ad-tag rect');
                        if (!tag) continue;
                        tags++;
                        const a = tag.getBBox();
                        for (const s of g.querySelectorAll('.ad-lab tspan, text.ad-lab')) {
                          const b = s.getBBox();
                          if (b.width && b.x < a.x + a.width && a.x < b.x + b.width &&
                              b.y < a.y + a.height && a.y < b.y + b.height)
                            out.push(g.getAttribute('data-id') + ': ' + s.textContent);
                        }
                      }
                      return {tags: tags, out: out};
                    }""", [depth, facet])
                    self.assertGreater(hits["tags"], 0)
                    self.assertEqual(hits["out"], [])

    def test_every_box_title_fits_its_box(self):
        browser = browser_or_skip(self)
        self.assertEqual(title_overflows(browser, self.page, self.root), [])

    def test_zoom_out_at_the_fitted_size_does_not_zoom_in(self):
        browser = browser_or_skip(self)
        page = browser.new_page(viewport={"width": 1200, "height": 800})
        page.goto(self.page.as_uri())
        btn = page.locator(".map-gallery .figzoom").first
        btn.scroll_into_view_if_needed()
        page.wait_for_function(
            "() => { const i = document.querySelector('.map-gallery img');"
            " return i.complete && i.naturalWidth > 0; }")
        btn.click()
        label = page.locator(".lb-zoom")
        self.assertEqual(label.inner_text(), "100%")
        page.locator('.lb-btn[data-act="out"]').click()
        self.assertLessEqual(int(label.inner_text().rstrip("%")), 100)

    def test_render_writes_one_png_per_tab_and_view(self):
        try:
            import playwright  # noqa: F401
        except ImportError:
            self.skipTest("needs Playwright for Python")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(make_example_site(root).returncode, 0)
            proc = subprocess.run([sys.executable, str(root / "tools" / "figures" / "render_map_pngs.py")],
                                  cwd=root, capture_output=True, text=True, encoding="utf-8")
            if "Executable doesn't exist" in proc.stderr:
                self.skipTest("needs Chromium for Playwright")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            rows = mp.load_manifest(root / "content" / "img" / "maps" / "manifest.tsv")
            self.assertEqual(len(rows), 12)
            self.assertEqual(rows[0]["file"], "img/maps/architecture-layers-logical.png")
            self.assertEqual(rows[-1]["file"], "img/maps/architecture-components-owner.png")
            self.assertEqual(rows[-1]["caption"],
                             "The Components tab in the Owner view: boxes coloured by who maintains them.")
            for r in rows:
                w, h = mp.png_size(root / "content" / r["file"])
                self.assertLessEqual(max(w, h), 16384)
            self.assertEqual(mp.stale("architecture", rows, mp.source_hash("architecture", root)), [])
            page = (root / "content" / "architecture.md").read_text(encoding="utf-8")
            self.assertEqual(page.count("[Download the PNG]"), 12)
            # The provenance rows are merged, so the next step is the build.
            merged = (root / "images.tsv").read_text(encoding="utf-8")
            self.assertEqual(merged.count("img/maps/architecture-"), 12)
            self.assertIn("build again", proc.stdout)
            build = subprocess.run([sys.executable, str(root / "tools" / "build.py"), "--quiet"],
                                   cwd=root, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)


if __name__ == "__main__":
    unittest.main()
