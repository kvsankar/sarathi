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
PX4 = "https://px4.io/"


def row(pattern: str, target: str):
    return (re.compile(rf"(?<![\w-])(?:{pattern})(?![\w-])"), target)


class MoveLateLinks(unittest.TestCase):
    def test_link_moves_up_to_the_first_mention(self):
        text = ("PX4 runs on drones.\n\n"
                f"The [PX4]({PX4}) estimator fuses the sensors.\n")
        out = al.apply_moves(text, al.plan_moves(PAGE, text, [row("PX4", PX4)]))
        self.assertEqual(out, (f"[PX4]({PX4}) runs on drones.\n\n"
                               "The PX4 estimator fuses the sensors.\n"))

    def test_link_already_at_the_first_mention_stays(self):
        text = f"[PX4]({PX4}) runs on drones. PX4 is BSD.\n"
        self.assertEqual(al.plan_moves(PAGE, text, [row("PX4", PX4)]), [])

    def test_a_mention_in_a_heading_is_not_a_first_mention(self):
        text = f"## PX4\n\nThe [PX4]({PX4}) stack.\n"
        self.assertEqual(al.plan_moves(PAGE, text, [row("PX4", PX4)]), [])

    def test_a_link_with_other_text_is_left_alone(self):
        # A hand-written link whose text is not the mapped name is not moved.
        text = f"PX4 runs on drones. See [the autopilot]({PX4}).\n"
        self.assertEqual(al.plan_moves(PAGE, text, [row("PX4", PX4)]), [])

    def test_a_page_link_moves_too(self):
        target = "10-raw/07-machine-software/machine-software.md"
        href = "../10-raw/07-machine-software/machine-software.md"
        text = f"Machine software comes first. Later: [machine software]({href}).\n"
        moves = al.plan_moves(PAGE, text, [row("[Mm]achine software", target)])
        out = al.apply_moves(text, moves)
        self.assertEqual(out, f"[Machine software]({href}) comes first. Later: machine software.\n")


class BoldLabels(unittest.TestCase):
    def test_a_bold_run_in_label_is_not_a_first_mention(self):
        for text in ("**PX4.** The flight stack runs PX4 on NuttX.\n",
                     "- **PX4 v1.15.** The flight stack runs PX4 on NuttX.\n"):
            links = al.plan(PAGE, text, [row("PX4", PX4)])
            self.assertEqual(len(links), 1)
            self.assertGreater(links[0][0], text.index(".**"))

    def test_a_bold_name_that_opens_a_list_item_is_a_label(self):
        for text in ("- **PX4** runs on drones. The stack runs PX4.\n",
                     "- **PX4:2021**, edition 2. The stack runs PX4.\n"):
            links = al.plan(PAGE, text, [row("PX4", PX4)])
            self.assertEqual(len(links), 1)
            self.assertGreater(links[0][0], text.index("**", 4))

    def test_a_bold_phrase_inside_a_sentence_is_prose(self):
        text = "The flight stack is **PX4** on NuttX.\n"
        self.assertEqual(len(al.plan(PAGE, text, [row("PX4", PX4)])), 1)


class SummaryBlock(unittest.TestCase):
    def test_a_link_goes_in_the_body_not_in_the_summary(self):
        text = "::: summary\nPX4 flies drones.\n:::\n\nPX4 runs on many boards.\n"
        out = al.apply(text, al.plan(PAGE, text, [row("PX4", PX4)]))
        self.assertEqual(out, ("::: summary\nPX4 flies drones.\n:::\n\n"
                               f"[PX4]({PX4}) runs on many boards.\n"))


class NameAlreadyLinked(unittest.TestCase):
    def test_no_second_link_when_the_name_links_elsewhere(self):
        # A hand-written link with another URL for the same words counts.
        text = ("[PX4](https://docs.px4.io/main/en/) runs on drones. "
                "PX4 is BSD.\n")
        self.assertEqual(al.plan(PAGE, text, [row("PX4", PX4)]), [])

    def test_no_second_link_when_a_guarded_pattern_names_a_linked_word(self):
        # The row's lookahead fails on the bare link text, but the words it
        # would link are the words an existing link already shows.
        text = ("[Octo](https://arxiv.org/abs/2405.12213) is small. "
                "| Octo | Octo team |\n")
        self.assertEqual(al.plan(PAGE, text, [row("Octo(?= \\|| team)", PX4)]), [])


class GlossaryMarkers(unittest.TestCase):
    def test_a_marker_counts_as_linking_its_terms_page(self):
        text = "[?px4] runs on drones. PX4 is BSD.\n"
        used = al.existing_targets(PAGE, text, {"px4": PX4})
        self.assertIn(PX4, used)

    def test_no_link_is_added_after_a_marker_with_the_same_page(self):
        text = "[?px4|PX4] runs on drones. PX4 is BSD.\n"
        self.assertEqual(al.plan(PAGE, text, [row("PX4", PX4)], {"px4": PX4}), [])

    def test_no_link_is_added_after_a_marker_that_names_the_same_thing(self):
        # The term's page differs from the row's target, but the marker's
        # words are the mapped name: the explainer is its first mention.
        target = "10-raw/06-machine-hardware/machine-hardware.md"
        glossary = {"jetson": "https://developer.nvidia.com/embedded/jetson-modules"}
        labels = {"jetson": "Jetson"}
        for text in ("A [?jetson] module runs the model. Jetson Orin is common.\n",
                     "A [?jetson|Jetson] module runs it. Jetson Orin is common.\n"):
            self.assertEqual(al.plan(PAGE, text, [row("Jetson", target)], glossary, labels), [])


if __name__ == "__main__":
    unittest.main()
