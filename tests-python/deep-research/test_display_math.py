"""Display formulas get a scroll box, whatever order pandoc writes the
attributes of <math> in.

    python -m unittest discover -s tests-python/deep-research
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "skills" / "deep-research" / "assets"
sys.path.insert(0, str(ASSETS / "tools"))
import build  # noqa: E402


class DisplayMath(unittest.TestCase):
    def test_wraps_with_display_first(self):
        out = build.wrap_display_math('<p><math display="block" xmlns="x"><mi>a</mi></math></p>')
        self.assertIn('<div class="mathblock"><math', out)

    def test_wraps_with_xmlns_first(self):
        out = build.wrap_display_math('<p><math xmlns="x" display="block"><mi>a</mi></math></p>')
        self.assertIn('<div class="mathblock"><math', out)

    def test_leaves_inline_math(self):
        body = '<p><math xmlns="x" display="inline"><mi>a</mi></math></p>'
        self.assertEqual(build.wrap_display_math(body), body)


if __name__ == "__main__":
    unittest.main()
