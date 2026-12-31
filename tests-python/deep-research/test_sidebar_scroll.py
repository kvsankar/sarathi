"""A page opens at its top. The script that shows the current sidebar entry
scrolls the sidebar, never the page: scrollIntoView moves both.

    python -m unittest discover -s tests-python/deep-research
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "skills" / "deep-research" / "assets"
JS = ASSETS / "templates" / "static" / "site.js"


class SidebarScroll(unittest.TestCase):
    def test_load_scrolls_only_the_sidebar(self):
        src = JS.read_text(encoding="utf-8")
        block = re.search(r"// Keep the current sidebar entry in view on load\.(.*?)\n\}\)\(\);",
                          src, re.S).group(1)
        self.assertNotIn("scrollIntoView", block)
        self.assertIn("scrollTop", block)

    def test_toc_highlight_uses_geometry_not_root_margin_zero_check(self):
        src = JS.read_text(encoding="utf-8")
        block = re.search(
            r"/\* Mark the section the reader is in, in the sticky page contents\. \*/(.*?)\n\}\)\(\);",
            src, re.S,
        ).group(1)
        self.assertNotIn("IntersectionObserver", block)
        self.assertIn("getBoundingClientRect().top", block)
        self.assertIn("scrollPaddingTop", block)
        self.assertNotIn("scrollIntoView", block)


if __name__ == "__main__":
    unittest.main()
