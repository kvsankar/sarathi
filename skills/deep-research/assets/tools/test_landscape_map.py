"""The landscape map: the checks on landscape.tsv and the page it writes.

    python -m unittest discover -s tools -p "test_*.py"

The method is in guides/landscape-map.md (references/landscape-map.md in the
skill). These tests need no pandoc and no browser.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import landscape_map as lm  # noqa: E402

HEADER = "\t".join(lm.COLUMNS)

PAGE_A = """---
title: "Part 1: Sensors"
---

## Cameras

## Wind vanes {#vane}

## Gauge

## Gauge

```
## Not a heading
```
"""


def rows_from(text: str) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "landscape.tsv"
        src.write_text(HEADER + "\n" + text, encoding="utf-8")
        return lm.load(src)


class LandscapeCheck(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        content = Path(self.tmp.name)
        (content / "05-primer").mkdir()
        (content / "05-primer" / "sensors.md").write_text(PAGE_A, encoding="utf-8")
        self.saved = lm.CONTENT
        lm.CONTENT = content

    def tearDown(self) -> None:
        lm.CONTENT = self.saved
        self.tmp.cleanup()

    def good(self) -> str:
        return (
            "root\t\tThe stack\tWhat the corpus covers.\t\t\n"
            "t1\troot\tSensing\tHow the station measures.\t\t\n"
            "cam\tt1\tCameras\tCameras show the clouds at noon.\t05-primer/sensors.md#cameras\tgauge\n"
            "gauge\tt1\tGauge\tA rain gauge counts tips.\t05-primer/sensors.md#gauge-1\t\n"
        )

    def test_good_outline_passes_and_names_where(self) -> None:
        rows = rows_from(self.good())
        self.assertEqual(lm.check(rows), [])
        cam = next(r for r in rows if r["id"] == "cam")
        self.assertEqual(cam["where"], "Part 1 › Cameras")

    def test_duplicate_headings_number_like_pandoc(self) -> None:
        _, heads = lm.headings(lm.CONTENT / "05-primer" / "sensors.md")
        self.assertIn("gauge", heads)
        self.assertIn("gauge-1", heads)
        self.assertNotIn("not-a-heading", heads)
        self.assertEqual(heads["vane"], "Wind vanes")
        self.assertNotIn("wind-vanes", heads)

    def test_each_rule_fails(self) -> None:
        cases = {
            "duplicate id": self.good() + "cam\tt1\tX\tY.\t05-primer/sensors.md\t\n",
            "label has more than": self.good().replace("\tCameras\t", "\tOne two three four five\t"),
            "line has more than": self.good().replace(
                "A rain gauge counts tips.", " ".join(["word"] * 26)),
            "unknown parent": self.good() + "x\tnope\tX\tY.\t05-primer/sensors.md\t\n",
            "unknown related id": self.good().replace("\tgauge\n", "\tvane\n"),
            "has no heading": self.good().replace("#gauge-1", "#barometer"),
            "no page": self.good().replace("05-primer/sensors.md#cameras", "05-primer/gone.md"),
            "no link": self.good() + "d\tcam\tDetail\tA detail.\t\t\n",
            "citation or glossary markup": self.good().replace(
                "A rain gauge counts tips.", "A rain gauge counts tips [@x]."),
            "id must be": self.good() + "Bad_Id\tt1\tX\tY.\t05-primer/sensors.md\t\n",
            "expected one root": self.good() + "r2\t\tOther\tY.\t\t\n",
        }
        for expected, text in cases.items():
            with self.subTest(expected):
                errors = lm.check(rows_from(text))
                self.assertTrue(any(expected in e for e in errors), errors)

    def test_cycle_is_found(self) -> None:
        text = self.good() + ("a\tb\tA\tA.\t05-primer/sensors.md\t\n"
                              "b\ta\tB\tB.\t05-primer/sensors.md\t\n")
        errors = lm.check(rows_from(text))
        self.assertTrue(any("cycle" in e for e in errors), errors)

    def test_page_counts_themes_and_inlines_script(self) -> None:
        rows = rows_from(self.good())
        lm.check(rows)
        text = lm.page(rows, "2026-01-01")
        self.assertIn("starts with one theme.", text)
        self.assertIn("updated: 2026-01-01", text)
        self.assertIn('data-where="Part 1 › Cameras"', text)
        self.assertIn('data-rel="gauge"', text)
        self.assertEqual(text.count("<script>"), 1)
        rows = rows_from(self.good() + "t2\troot\tArchive\tWhere the values go.\t\t\n")
        self.assertIn("starts with two themes.", lm.page(rows, "2026-01-01"))


class LandscapeStyles(unittest.TestCase):
    """The script measures text at the sizes the stylesheet sets."""

    def test_measured_sizes_match_css(self) -> None:
        import re
        css = (TOOLS.parent / "templates" / "static" / "site.css").read_text(encoding="utf-8")
        js = (TOOLS / "landscape_map.js").read_text(encoding="utf-8")
        sizes = [int(x) for x in re.search(r"var SIZES = \[([\d, ]+)\]", js).group(1).split(",")]
        weights = [int(x) for x in re.search(r"var WEIGHTS = \[([\d, ]+)\]", js).group(1).split(",")]
        for depth in range(5):
            m = re.search(r"\.mm-node\.d%d \.mm-text \{ font-size: (\d+)px; font-weight: (\d+);" % depth, css)
            self.assertIsNotNone(m, f"no CSS size for depth {depth}")
            self.assertEqual((int(m.group(1)), int(m.group(2))), (sizes[depth], weights[depth]),
                             f"depth {depth}")


if __name__ == "__main__":
    unittest.main()
