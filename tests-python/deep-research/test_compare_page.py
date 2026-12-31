"""compare_page.py: what a rewrite of a page lost, and what it added."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "deep-research" / "assets" / "tools"))

import compare_page  # noqa: E402

OLD = """---
title: T
updated: 2026-01-02
---

## Heat

The winding makes 40 W at 180 N·m [@ad-one]. See [tests](../b/b.md) and [?copper-loss|loss].

$$P = I^2 R$$

> The authors say "the torque limit does not limit the robot at all" here.

![A chart.](img/a.svg)
"""


class ComparePage(unittest.TestCase):
    def test_moved_text_loses_nothing(self):
        front, body = OLD.split("## Heat")
        new = front + "## Start\n\nAn easy case.\n\n## Reference\n\n### Heat" + body
        self.assertEqual(compare_page.lost(OLD, new), {})

    def test_each_kind_of_loss_is_named(self):
        lost = compare_page.lost(OLD, "---\ntitle: T\n---\n\n## Start\n\nText.\n")
        self.assertEqual(lost["headings"], ["heat"])
        self.assertEqual(lost["citations"], ["ad-one"])
        self.assertEqual(lost["glossary terms"], ["copper-loss"])
        self.assertEqual(lost["links"], ["../b/b.md"])
        self.assertEqual(lost["pictures"], ["img/a.svg"])
        self.assertEqual(lost["numbers"], ["40", "180"])
        self.assertEqual(lost["formulas"], ["P = I^2 R"])
        self.assertEqual(len(lost["quotations"]), 1)

    def test_a_citation_used_fewer_times_is_reported(self):
        new = OLD.replace("[@ad-one]", "") + "\nAgain [@ad-one].\n"
        self.assertNotIn("citations", compare_page.lost(OLD + "\nAgain [@ad-one].\n", new))
        self.assertEqual(
            compare_page.fewer(OLD + "\nAgain [@ad-one].\n", new), {"ad-one": (2, 1)})

    def test_new_numbers_are_listed_with_their_line(self):
        new = OLD + "\nA bag of 2 kg needs 10 N·m.\n"
        self.assertEqual([x for x, _ in compare_page.added_numbers(OLD, new)], ["2", "10"])

    def test_a_date_in_the_front_matter_is_not_a_fact(self):
        self.assertEqual(compare_page.lost(OLD, OLD.replace("2026-01-02", "2026-03-04")), {})


if __name__ == "__main__":
    unittest.main()
