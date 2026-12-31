"""Animated figures on the page (ANIM-2): play in view, pause, still.

    python -m unittest discover -s tools -p "test_*.py"

Needs Playwright for Python with Chromium; without them the checks skip.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
STATIC = TOOLS.parent / "templates" / "static"
sys.path.insert(0, str(TOOLS / "figures"))

import figlib  # noqa: E402


def page_html() -> str:
    moving = figlib.Figure(600, 300, title="Moving", desc="A box that slides.")
    moving.rect(10, 10, 50, 50, cls="body", extra='data-box=""')
    moving.animate(figlib.shift([(0, 0), (400, 0)], dur=2))
    still = figlib.Figure(600, 300, title="Still", desc="A box.")
    still.rect(10, 10, 50, 50, cls="body")
    return ("<!doctype html><meta charset=utf-8>"
            f'<link rel="stylesheet" href="{(STATIC / "site.css").as_uri()}">'
            '<body><main class="doc">'
            f"<figure id=still>{still.to_svg()}<figcaption>Still.</figcaption></figure>"
            '<div style="height:3000px"></div>'
            f"<figure id=moving>{moving.to_svg()}<figcaption>Moving.</figcaption></figure>"
            '<div style="height:3000px"></div></main>'
            f'<script src="{(STATIC / "site.js").as_uri()}"></script>')


BOX_X = ("document.querySelector('#moving [data-box]').getBoundingClientRect().x"
         " - document.querySelector('#moving svg').getBoundingClientRect().x")


class AnimatedFigure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = Path(cls.tmp.name) / "page.html"
        path.write_text(page_html(), encoding="utf-8")
        cls.url = path.as_uri()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def open(self, **context):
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
        page = browser.new_context(**context).new_page()
        page.goto(self.url, wait_until="load")
        return page

    def moves(self, page) -> bool:
        before = page.evaluate(BOX_X)
        page.wait_for_timeout(300)
        return abs(page.evaluate(BOX_X) - before) > 1

    def test_it_plays_in_view_and_the_reader_can_pause_it(self):
        page = self.open()
        button = page.locator("#moving .figplay")
        self.assertEqual(button.count(), 1)
        self.assertEqual(page.locator("#still .figplay").count(), 0)
        self.assertFalse(self.moves(page), "it plays out of view")
        button.scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        self.assertTrue(self.moves(page), "it does not play in view")
        self.assertEqual(button.inner_text(), "Pause")
        button.click()
        self.assertEqual(button.inner_text(), "Play")
        self.assertFalse(self.moves(page), "Pause does not stop it")
        # A pause by the reader holds when the figure leaves and comes back.
        page.evaluate("scrollTo(0, 0)")
        page.wait_for_timeout(200)
        button.scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        self.assertFalse(self.moves(page), "it restarted after the reader's pause")
        button.click()
        self.assertTrue(self.moves(page), "Play does not restart it")

    def test_reduced_motion_keeps_the_still_frame(self):
        page = self.open(reduced_motion="reduce")
        page.locator("#moving").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        self.assertFalse(self.moves(page))
        self.assertEqual(page.locator(".figplay").count(), 0)


if __name__ == "__main__":
    unittest.main()
