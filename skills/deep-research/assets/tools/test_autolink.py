"""The first-mention rule of tools/autolink.py.

    python -m unittest discover -s tools -p "test_autolink.py"

The pages are made up; they sit under content/ only so that relative paths
resolve. Nothing is written to disk.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import autolink as al  # noqa: E402

PAGE = al.CONTENT / "05-primer" / "made-up.md"
SQLITE = "https://sqlite.org/"


def row(pattern: str, target: str):
    return (re.compile(rf"(?<![\w-])(?:{pattern})(?![\w-])"), target)


class MoveLateLinks(unittest.TestCase):
    def test_link_moves_up_to_the_first_mention(self):
        text = ("SQLite runs on phones.\n\n"
                f"The [SQLite]({SQLITE}) planner picks an index.\n")
        out = al.apply_moves(text, al.plan_moves(PAGE, text, [row("SQLite", SQLITE)]))
        self.assertEqual(out, (f"[SQLite]({SQLITE}) runs on phones.\n\n"
                               "The SQLite planner picks an index.\n"))

    def test_link_already_at_the_first_mention_stays(self):
        text = f"[SQLite]({SQLITE}) runs on phones. SQLite is small.\n"
        self.assertEqual(al.plan_moves(PAGE, text, [row("SQLite", SQLITE)]), [])

    def test_a_mention_in_a_heading_is_not_a_first_mention(self):
        text = f"## SQLite\n\nThe [SQLite]({SQLITE}) stack.\n"
        self.assertEqual(al.plan_moves(PAGE, text, [row("SQLite", SQLITE)]), [])

    def test_a_link_with_other_text_is_left_alone(self):
        # A hand-written link whose text is not the mapped name is not moved.
        text = f"SQLite runs on phones. See [the database]({SQLITE}).\n"
        self.assertEqual(al.plan_moves(PAGE, text, [row("SQLite", SQLITE)]), [])

    def test_a_page_link_moves_too(self):
        target = "10-raw/02-station-software/station-software.md"
        href = "../10-raw/02-station-software/station-software.md"
        text = f"Station software comes first. Later: [station software]({href}).\n"
        moves = al.plan_moves(PAGE, text, [row("[Ss]tation software", target)])
        out = al.apply_moves(text, moves)
        self.assertEqual(out, f"[Station software]({href}) comes first. Later: station software.\n")


class BoldLabels(unittest.TestCase):
    def test_a_bold_run_in_label_is_not_a_first_mention(self):
        for text in ("**SQLite.** The program runs SQLite on Linux.\n",
                     "- **SQLite v3.40.** The program runs SQLite on Linux.\n"):
            links = al.plan(PAGE, text, [row("SQLite", SQLITE)])
            self.assertEqual(len(links), 1)
            self.assertGreater(links[0][0], text.index(".**"))

    def test_a_bold_name_that_opens_a_list_item_is_a_label(self):
        for text in ("- **SQLite** runs on phones. The stack runs SQLite.\n",
                     "- **SQLite:3**, second line. The stack runs SQLite.\n"):
            links = al.plan(PAGE, text, [row("SQLite", SQLITE)])
            self.assertEqual(len(links), 1)
            self.assertGreater(links[0][0], text.index("**", 4))

    def test_a_bold_phrase_inside_a_sentence_is_prose(self):
        text = "The program is **SQLite** on Linux.\n"
        self.assertEqual(len(al.plan(PAGE, text, [row("SQLite", SQLITE)])), 1)


class SummaryBlock(unittest.TestCase):
    def test_a_link_goes_in_the_body_not_in_the_summary(self):
        text = "::: summary\nSQLite stores data.\n:::\n\nSQLite runs on many systems.\n"
        out = al.apply(text, al.plan(PAGE, text, [row("SQLite", SQLITE)]))
        self.assertEqual(out, ("::: summary\nSQLite stores data.\n:::\n\n"
                               f"[SQLite]({SQLITE}) runs on many systems.\n"))


class NameAlreadyLinked(unittest.TestCase):
    def test_no_second_link_when_the_name_links_elsewhere(self):
        # A hand-written link with another URL for the same words counts.
        text = ("[SQLite](https://sqlite.org/docs.html) runs on phones. "
                "SQLite is small.\n")
        self.assertEqual(al.plan(PAGE, text, [row("SQLite", SQLITE)]), [])

    def test_no_second_link_when_a_guarded_pattern_names_a_linked_word(self):
        # The row's lookahead fails on the bare link text, but the words it
        # would link are the words an existing link already shows.
        text = ("[Lua](https://www.lua.org/) is small. "
                "| Lua | Lua team |\n")
        self.assertEqual(al.plan(PAGE, text, [row("Lua(?= \\|| team)", SQLITE)]), [])


class GlossaryMarkers(unittest.TestCase):
    def test_a_marker_counts_as_linking_its_terms_page(self):
        text = "[?sqlite] runs on phones. SQLite is small.\n"
        used = al.existing_targets(PAGE, text, {"sqlite": SQLITE})
        self.assertIn(SQLITE, used)

    def test_no_link_is_added_after_a_marker_with_the_same_page(self):
        text = "[?sqlite|SQLite] runs on phones. SQLite is small.\n"
        self.assertEqual(al.plan(PAGE, text, [row("SQLite", SQLITE)], {"sqlite": SQLITE}), [])

    def test_no_link_is_added_after_a_marker_that_names_the_same_thing(self):
        # The term's page differs from the row's target, but the marker's
        # words are the mapped name: the explainer is its first mention.
        target = "10-raw/03-browsers/browsers.md"
        glossary = {"firefox": "https://www.mozilla.org/firefox/"}
        labels = {"firefox": "Firefox"}
        for text in ("A [?firefox] window shows the page. Firefox Nightly is common.\n",
                     "A [?firefox|Firefox] window shows it. Firefox Nightly is common.\n"):
            self.assertEqual(al.plan(PAGE, text, [row("Firefox", target)], glossary, labels), [])


if __name__ == "__main__":
    unittest.main()
