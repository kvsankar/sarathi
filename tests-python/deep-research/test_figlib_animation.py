"""figlib's animation helpers (ANIM-1): still without motion, started by the page."""

import sys
import unittest
import xml.dom.minidom
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "deep-research" / "assets" / "tools" / "figures"))

import figlib  # noqa: E402


class Animation(unittest.TestCase):
    def figure(self):
        return figlib.Figure(100, 50, title="T", desc="D")

    def test_the_last_shape_moves(self):
        f = self.figure()
        f.rect(0, 0, 10, 5, cls="body")
        f.animate(figlib.change("width", [10, 40, 40], dur=6, times=[0, 0.5, 1]))
        f.text(5, 5, "a & b")
        f.animate(figlib.shown([(2, 4)], dur=6))
        svg = f.to_svg()
        xml.dom.minidom.parseString(svg)
        self.assertIn('values="10;40;40"', svg)
        self.assertIn('keyTimes="0;0.5;1"', svg)
        self.assertRegex(svg, r"<rect [^>]*[^/]><animate [^>]*/></rect>")
        self.assertRegex(svg, r"a &amp; b<animate [^>]*/></text>")

    def test_nothing_starts_by_itself(self):
        for a in (figlib.change("x", [0, 1], dur=2), figlib.turn(5, 5, 360, dur=2),
                  figlib.shift([(0, 0), (9, 0)], dur=2), figlib.shown([(0, 1)], dur=2)):
            self.assertIn('begin="indefinite"', a)
            self.assertIn('repeatCount="indefinite"', a)

    def test_a_shown_span_is_on_only_inside_its_times(self):
        a = figlib.shown([(2, 4)], dur=8)
        self.assertIn('values="0;1;0"', a)
        self.assertIn('keyTimes="0;0.25;0.5"', a)
        self.assertIn('calcMode="discrete"', a)
        self.assertIn('values="1;0"', figlib.shown([(0, 4)], dur=8))

    def test_times_must_match_the_values(self):
        with self.assertRaises(ValueError):
            figlib.change("x", [0, 1, 2], dur=2, times=[0, 1])
        with self.assertRaises(ValueError):
            figlib.change("x", [0, 1], dur=2, times=[0, 0.9])

    def test_animate_needs_a_shape(self):
        with self.assertRaises(ValueError):
            self.figure().animate(figlib.turn(0, 0, 360, dur=1))


class PhoneSize(unittest.TestCase):
    def test_a_compact_figure_is_narrow_and_says_so(self):
        svg = figlib.Figure(480, 200, title="T", desc="D", compact=True).to_svg()
        self.assertIn('class="figsvg compact"', svg)
        with self.assertRaises(ValueError):
            figlib.Figure(720, 200, title="T", desc="D", compact=True)

    def test_the_stylesheet_makes_compact_text_readable_at_390_px(self):
        css = (ROOT / "skills/deep-research/assets/templates/static/site.css").read_text(encoding="utf-8")
        import re
        for cls in ("label", "label-dim", "label-accent", "tick"):
            m = re.search(r"\.figsvg\.compact \." + cls + r"\b[^{]*\{[^}]*font-size:\s*([\d.]+)px", css)
            self.assertIsNotNone(m, cls)
            # 358 px is the text column of a 390 px phone.
            self.assertGreaterEqual(float(m.group(1)) * 358 / 480, 9.0, cls)


if __name__ == "__main__":
    unittest.main()
