"""Readable page addresses: folder names without their two-digit prefix.

    python -m unittest discover -s tools -p "test_*.py"

The mapping tests use made-up folders. The built-site tests build this
corpus into a temporary folder; they need pandoc and a content/ tree.
"""
from __future__ import annotations

import posixpath
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import url_names as un  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DIRS = {"00-meta", "05-primer", "05-primer/img", "10-raw", "10-raw/01-foundations",
        "10-raw/01-foundations/img", "20-reports"}
NAMES = {"10-raw": "research-notes"}
REF_RE = re.compile(r'\b(?:href|src)="([^"]*)"')


class Mapping(unittest.TestCase):
    def setUp(self):
        self.urls = un.UrlNames(DIRS, NAMES)

    def test_folders(self):
        self.assertEqual(self.urls.url("10-raw/01-foundations/elements.html"),
                         "research-notes/foundations/elements.html")
        self.assertEqual(self.urls.url("05-primer/img/plane.svg"), "primer/img/plane.svg")
        self.assertEqual(self.urls.url("20-reports/index.html"), "reports/index.html")
        self.assertEqual(self.urls.url("index.html"), "index.html")
        self.assertEqual(self.urls.url("10-raw/01-foundations"), "research-notes/foundations")
        self.assertEqual(self.urls.link("../../20-reports", "10-raw/01-foundations/elements"),
                         "../../reports")

    def test_paths_outside_content_do_not_change(self):
        self.assertEqual(self.urls.url("assets/site.css"), "assets/site.css")

    def test_relative_links(self):
        page = "10-raw/01-foundations/elements"
        self.assertEqual(self.urls.link("../../05-primer/glossary.html#ref-1", page),
                         "../../primer/glossary.html#ref-1")
        self.assertEqual(self.urls.link("img/plane.svg", page), "img/plane.svg")
        self.assertEqual(self.urls.link("../../assets/site.css?v=1", page), "../../assets/site.css?v=1")
        for href in ("https://example.org/", "#top", "/abs/", "mailto:a@b.c", ""):
            self.assertEqual(self.urls.link(href, page), href)

    def test_mapped_links_map_to_themselves(self):
        # Navigation the build writes is already in URL space; mapping it
        # again must not change it.
        page = "10-raw/01-foundations/elements"
        self.assertEqual(self.urls.link("../../primer/glossary.html", page), "../../primer/glossary.html")

    def test_two_folders_with_one_address_fail(self):
        with self.assertRaises(ValueError):
            un.UrlNames({"05-primer", "06-primer"}, {})

    def test_url_name_that_is_a_source_folder_fails(self):
        with self.assertRaises(ValueError):
            un.UrlNames({"00-meta", "05-primer"}, {"00-meta": "05-primer"})

    def test_names_for_missing_folders_fail(self):
        with self.assertRaises(ValueError):
            un.UrlNames({"00-meta"}, {"10-raw": "research-notes"})


@unittest.skipUnless(shutil.which("pandoc") and (ROOT / "content").is_dir(),
                     "needs pandoc and a content/ tree")
class BuiltSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import build
        cls.urls = build.URLS
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        with patch.object(build, "OUT", cls.out), patch.object(sys, "argv", ["build.py", "--quiet"]):
            cls.status = build.main()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_build_succeeds(self):
        self.assertEqual(self.status, 0)

    def test_no_numbered_folders(self):
        numbered = [p.relative_to(self.out).as_posix() for p in self.out.rglob("*")
                    if p.is_dir() and re.match(r"\d{2}-", p.name)]
        self.assertEqual(numbered, [])

    def test_top_level_folders(self):
        tops = {p.name for p in self.out.iterdir() if p.is_dir()}
        expected = {url for d, url in self.urls.map.items() if "/" not in d} | {"assets"}
        self.assertEqual(tops - expected, set())

    def test_link_check_finds_the_built_pages(self):
        # link_check.py checks anchors against the built page of each note;
        # with the old path it finds none and skips the check silently.
        import link_check
        with patch.object(link_check, "SITE", self.out):
            missing = [p.relative_to(link_check.CONTENT).as_posix()
                       for p in sorted(link_check.CONTENT.rglob("*.md"))
                       if link_check.built_ids(p) is None]
        self.assertEqual(missing, [])

    def test_every_relative_link_resolves(self):
        broken = []
        for page in sorted(self.out.rglob("*.html")):
            rel = page.relative_to(self.out).as_posix()
            text = page.read_text(encoding="utf-8")
            text = re.sub(r"<script\b.*?</script>", "", text, flags=re.S)
            for href in REF_RE.findall(text):
                if not href or re.match(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|#|/)", href):
                    continue
                target = posixpath.normpath(posixpath.join(posixpath.dirname(rel),
                                                           href.split("#")[0].split("?")[0]))
                if target in (".", "") or (self.out / target).exists():
                    continue
                broken.append(f"{rel}: {href}")
        self.assertEqual(broken, [], "\n".join(broken[:20]))


if __name__ == "__main__":
    unittest.main()
