"""The summary check in check_notes.py: a summary answers, then supports."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "skills" / "deep-research" / "assets" / "tools"
sys.path.insert(0, str(TOOLS))

import check_notes  # noqa: E402

OPENING = ("This page explains how robot joints work and why they fail. "
           "Heat and gears cause most of the trouble.\n\n")
BULLET = "- **Heat limits a joint.** It can hold its peak only briefly.\n"


def page(body):
    return f"---\ntitle: T\n---\n\n::: summary\n{body}:::\n\n## The question\n\nText.\n"


class SummaryShape(unittest.TestCase):
    def issues(self, body):
        return check_notes.summary_issues(page(body))

    def test_an_answer_with_supporting_points_passes(self):
        self.assertEqual(self.issues(OPENING + BULLET * 4 + "\nMeasure it first.\n"), [])

    def test_prose_alone_passes(self):
        self.assertEqual(self.issues(OPENING), [])

    def test_a_list_with_no_opening_answer_fails(self):
        self.assertIn("opens with a list", " ".join(self.issues(BULLET * 4)))

    def test_too_many_points_fail(self):
        self.assertIn("6 bullets", " ".join(self.issues(OPENING + BULLET * 6)))

    def test_too_many_words_fail(self):
        self.assertIn("words", " ".join(self.issues(OPENING + "word " * 260 + "\n")))

    def test_too_many_numbers_fail(self):
        body = OPENING + "- It gave 100 N·m, 40 N·m, 30 s, 20 min, 35, 45, 80%, 40 °C and 0.42.\n"
        self.assertIn("9 numbers", " ".join(self.issues(body)))

    def test_digits_in_names_and_link_targets_are_not_numbers(self):
        body = OPENING + "- " + "[Boards](../29-boards-1234/a-1-2-3.md) " * 9 + "\n"
        self.assertEqual(self.issues(body), [])

    def test_a_page_without_a_summary_has_no_shape_to_check(self):
        self.assertEqual(check_notes.summary_issues("# Title\n\nText.\n"), [])


if __name__ == "__main__":
    unittest.main()
