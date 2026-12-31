"""The lesson check in check_notes.py: a page teaches first, then serves experts."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "skills" / "deep-research" / "assets" / "tools"
sys.path.insert(0, str(TOOLS))

import check_notes  # noqa: E402

FRONT = "---\ntitle: T\n---\n\n::: summary\nAn answer in two sentences. It is short.\n:::\n\n"
START = "## Start here: a robot holds a bag\n\nA bag pulls an arm down.\n\n![The arm holds the bag.](img/still.svg)\n\n"
STAGE = "## A gear trades speed for force\n\nThink of a bicycle.\n\n![The motor turns ten times.](img/moving.svg)\n\n"
REFERENCE = "## Reference\n\n### Gear data\n\n" + "| a | b |\n|---|---|\n" + "| 1 | 2 |\n" * 12


class LessonShape(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        (self.folder / "img").mkdir()
        (self.folder / "img" / "still.svg").write_text("<svg></svg>", encoding="utf-8")
        (self.folder / "img" / "moving.svg").write_text(
            '<svg><g><animate attributeName="x"/></g></svg>', encoding="utf-8")
        (self.folder / "img" / "slider.html").write_text(
            "<div></div><script>1</script>", encoding="utf-8")
        (self.folder / "img" / "chart.html").write_text("<div></div>", encoding="utf-8")

    def issues(self, body, front=FRONT):
        return " / ".join(check_notes.lesson_issues(front + body, self.folder))

    def test_a_lesson_then_a_reference_passes(self):
        self.assertEqual(self.issues(START + STAGE + REFERENCE), "")

    def test_no_reference_part_fails(self):
        self.assertIn("no '## Reference' part", self.issues(START + STAGE))

    def test_no_picture_in_the_lesson_fails(self):
        body = "## Start here\n\nText.\n\n" + REFERENCE + "\n![x](img/still.svg)\n"
        self.assertIn("no diagram", self.issues(body))

    def test_no_moving_figure_in_the_lesson_fails(self):
        self.assertIn("no animation", self.issues(START + REFERENCE))

    def test_a_figure_the_reader_operates_counts_as_moving(self):
        body = START + STAGE.replace("moving.svg", "slider.html") + REFERENCE
        self.assertEqual(self.issues(body), "")

    def test_a_chart_without_a_script_is_not_moving(self):
        body = START + STAGE.replace("moving.svg", "chart.html") + REFERENCE
        self.assertIn("no animation", self.issues(body))

    def test_one_moving_figure_alone_is_not_also_the_diagram(self):
        body = START.replace("still.svg", "moving.svg") + REFERENCE
        self.assertIn("no diagram", self.issues(body))

    def test_a_table_or_formula_in_the_first_section_fails(self):
        table = START + "| a | b |\n|---|---|\n| 1 | 2 |\n\n"
        self.assertIn("opens with a table", self.issues(table + STAGE + REFERENCE))
        maths = START + "$$P = I^2 R$$\n\n"
        self.assertIn("opens with a formula", self.issues(maths + STAGE + REFERENCE))

    def test_a_long_table_belongs_in_the_reference(self):
        table = "| a | b |\n|---|---|\n" + "| x | y |\n" * 7 + "\n"
        self.assertIn("table of 7 rows", self.issues(START + STAGE + table + REFERENCE))

    def test_a_paragraph_packed_with_findings_fails(self):
        packed = "One gave 5 N·m, 6 N·m, 7 N·m, 8 N·m, 9 N·m, 10 N·m, 11 N·m, 12 N·m and 13 N·m.\n\n"
        self.assertIn("9 numbers in one paragraph", self.issues(START + packed + STAGE + REFERENCE))
        cited = "It does [@a]. It may [@b]. It can [@c]. It will [@d].\n\n"
        self.assertIn("4 citations in one paragraph", self.issues(START + cited + STAGE + REFERENCE))

    def test_the_reference_may_be_dense(self):
        packed = "\n5 6 7 8 9 10 11 12 13 14 [@a] [@b] [@c] [@d] [@e]\n"
        self.assertEqual(self.issues(START + STAGE + REFERENCE + packed), "")

    def test_a_long_lesson_fails(self):
        body = START + STAGE + "Word. " * 3100 + "\n\n" + REFERENCE
        self.assertIn("lesson has", self.issues(body))

    def test_a_page_that_is_all_reference_says_so(self):
        front = FRONT.replace("title: T", "title: T\nshape: reference")
        self.assertEqual(self.issues("## Tables\n\nText.\n", front), "")


if __name__ == "__main__":
    unittest.main()
