"""Tests for case studies in the deep-research skill.

    python -m unittest discover -s tests-python/deep-research
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "skills" / "deep-research"
SCRIPT = SKILL / "scripts" / "new_corpus.py"
TOOLS = SKILL / "assets" / "tools"
sys.path.insert(0, str(TOOLS))


SAMPLE_CASE = """---
title: "Alpha Bot: a warehouse robot"
description: One warehouse robot mapped across all corpus facets.
category: robot
order: 1
status: working
updated: 2026-12-30
tags: [case-study, robot]
---

::: summary
Does the stack model fit a real warehouse robot? This case study checks Alpha Bot across hardware and safety. The model fits, with tighter safety bounds than open designs.

- **Hardware is standard.** One Linux board pairs with a certified safety chip.
- **Safety drives the cost.** Certified stops add hardware that prototypes omit.

Build the safety channel early. This case rests on public vendor manuals.
:::

## Start here: a box slips off a shelf

A small robot rolls down an aisle with a 10 kg box. Someone steps in front of it. The robot stops before it touches them.

This page opens one real robot to see how hardware and safety work together.

![The robot stops when a person crosses the aisle.](img/stop.svg)

## One chip thinks, another stops the wheels

The robot uses a Linux computer to pick its path and a separate safety chip to cut motor power [@ab-manual]. Try the two speeds below.

![Choose a speed to see the stopping distance.](img/brake.html)

## What a developer should do

- Keep the safety stop on a chip of its own.

## Reference

This part lists the sourced facts for each facet of the corpus.

### System profile

Alpha Bot v1 is a commercial warehouse robot [@ab-manual].

### Hardware and compute

Alpha Bot runs Linux on one Arm board with a safety controller [@ab-manual]. See [Hardware](../../10-raw/01-hardware/hardware.md) and [Linux](https://en.wikipedia.org/wiki/Linux).

### Safety and compliance

The drive cuts torque through a certified stop channel [@ab-manual]. See [Safety](../../10-raw/02-safety/safety.md), [Primer](../../05-primer/_index.md), [Meta](../../00-meta/_index.md), and [Reports](../../20-reports/_index.md). Also [ISO](https://www.iso.org/) and [GitHub](https://github.com/).

### Where reality departs from the model

The safety controller sits on the main board rather than in a separate box.

### Sources compared

| Source | What it gives |
|---|---|
| Manual [@ab-manual] | Hardware and safety channel specs |

### What this changes

Confirms that commercial robots separate the stop channel from Linux.

### Open questions

- Obtain the third-party safety certificate number for the stop channel.
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


class CaseStudiesSkill(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.corpus = Path(self.tmp.name) / "corpus"
        proc = subprocess.run(
            [
                sys.executable, str(SCRIPT),
                "--dir", str(self.corpus),
                "--title", "Sample Corpus",
                "--topics", "01-hardware", "02-safety",
                "--cases", "01-alpha-bot",
                "--date", "2026-12-30",
            ],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        # Populate minimal topic notes so facet links and link floors resolve.
        raw_links = (
            "See [Primer](../../05-primer/_index.md), [Meta](../../00-meta/_index.md), "
            "[Reports](../../20-reports/_index.md), [Cases](../../15-case-studies/_index.md), "
            "[Index](../../_index.md), [Linux](https://en.wikipedia.org/wiki/Linux), "
            "[ISO](https://www.iso.org/), and [GitHub](https://github.com/).\n"
        )
        write(self.corpus / "content/10-raw/01-hardware/hardware.md",
              "---\ntitle: Hardware\ndescription: H.\norder: 1\nstatus: working\nupdated: 2026-12-30\nshape: reference\n---\n\n## Overview\n\n" + raw_links)
        write(self.corpus / "content/10-raw/02-safety/safety.md",
              "---\ntitle: Safety\ndescription: S.\norder: 1\nstatus: working\nupdated: 2026-12-30\nshape: reference\n---\n\n## Overview\n\n" + raw_links)
        # Define two corpus facets.
        write(
            self.corpus / "content/15-case-studies/facets.tsv",
            "id\tlabel\tpage\tquestion\n"
            "hardware\tHardware and compute\t10-raw/01-hardware/hardware.md\tWhat processors and parts carry the machine?\n"
            "safety\tSafety and compliance\t10-raw/02-safety/safety.md\tWhat safety channels and certifications exist?\n",
        )
        # Populate the scaffolded case study.
        cdir = self.corpus / "content/15-case-studies/01-alpha-bot"
        write(cdir / "alpha-bot.md", SAMPLE_CASE)
        write(cdir / "refs.tsv",
              "# slug\tgrade\ttitle\turl\tnote\n"
              "ab-manual\tvendor\tAlpha Bot Manual\thttps://example.org/manual\tRead in full.\n")
        write(cdir / "img/stop.svg", "<svg></svg>\n")
        write(cdir / "img/brake.html", "<div></div><script>1</script>\n")
        write(cdir / "images.tsv",
              "# path\tkind\tlicence\tsource\tnote\ttitle\n"
              "15-case-studies/01-alpha-bot/img/stop.svg\town\tCC0\ttools/figures/stop.py\tSchematic\tRobot stops at aisle\n"
              "15-case-studies/01-alpha-bot/img/brake.html\town\tCC0\ttools/figures/brake.py\tInteractive\tStopping distance by speed\n")
        write(
            cdir / "facets.tsv",
            "facet\tstatus\tsummary\tsection\n"
            "hardware\tdocumented\tOne Linux Arm board paired with a separate safety controller.\thardware-and-compute\n"
            "safety\tpartial\tCertified stop channel documented, certificate number is not public.\tsafety-and-compliance\n",
        )

    def run_tool(self, name: str, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.corpus / "tools" / name), *args],
            cwd=str(self.corpus),
            capture_output=True, text=True, encoding="utf-8",
        )

    def test_scaffold_creates_case_study_tree(self):
        self.assertTrue((self.corpus / "content/15-case-studies/_index.md").is_file())
        self.assertTrue((self.corpus / "content/15-case-studies/comparison.md").is_file())
        self.assertTrue((self.corpus / "content/15-case-studies/facets.tsv").is_file())
        self.assertTrue((self.corpus / "content/15-case-studies/01-alpha-bot/facets.tsv").is_file())
        self.assertTrue((self.corpus / "tools/case_studies.py").is_file())
        self.assertTrue((self.corpus / "tools/test_case_studies.py").is_file())
        self.assertTrue((self.corpus / "guides/case-studies.md").is_file())

    def test_case_studies_tool_checks_and_writes_comparison_page(self):
        # Before generating, --check fails because comparison.md is still the placeholder.
        stale = self.run_tool("case_studies.py", "--check")
        self.assertNotEqual(stale.returncode, 0)
        self.assertIn("out of date", stale.stderr)
        proc = self.run_tool("case_studies.py", "--updated", "2026-12-30")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        # After generating, --check passes cleanly.
        self.assertEqual(self.run_tool("case_studies.py", "--check").returncode, 0)
        comp = self.corpus / "content/15-case-studies/comparison.md"
        self.assertTrue(comp.is_file())
        text = comp.read_text(encoding="utf-8")
        self.assertIn("shape: reference", text)
        self.assertIn(".cs-controls[hidden] { display: none; }", text)
        self.assertIn(".doc table.cs-table", text)
        self.assertIn("Alpha Bot", text)
        self.assertIn("Hardware and compute", text)
        self.assertIn("01-alpha-bot/alpha-bot.md#hardware-and-compute", text)
        self.assertIn("../10-raw/01-hardware/hardware.md", text)
        # Deterministic output on second run.
        self.assertEqual(self.run_tool("case_studies.py", "--updated", "2026-12-30").returncode, 0)
        self.assertEqual(comp.read_text(encoding="utf-8"), text)

    def test_duplicate_section_semicolon_missing_facet_link_and_bad_category_fail(self):
        f = self.corpus / "content/15-case-studies/01-alpha-bot/facets.tsv"
        f.write_text(
            "facet\tstatus\tsummary\tsection\n"
            "hardware\tdocumented\tOne Linux board; separate safety chip.\thardware-and-compute\n"
            "safety\tpartial\tCertified stop channel — unverified cert.\thardware-and-compute\n",
            encoding="utf-8",
        )
        case_md = self.corpus / "content/15-case-studies/01-alpha-bot/alpha-bot.md"
        case_md.write_text(
            case_md.read_text(encoding="utf-8")
            .replace("category: robot", "category: all")
            .replace("(../../10-raw/02-safety/safety.md)", "(#safety-and-compliance)"),
            encoding="utf-8",
        )
        proc = self.run_tool("case_studies.py", "--check")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("semicolon", proc.stderr)
        self.assertIn("em-dash", proc.stderr)
        self.assertIn("reuses section", proc.stderr)
        self.assertIn("invalid category", proc.stderr)
        self.assertIn("missing link to facet 'safety'", proc.stderr)

    def test_unread_primary_ref_and_search_process_prose_fail(self):
        refs = self.corpus / "content/15-case-studies/01-alpha-bot/refs.tsv"
        refs.write_text(
            "# slug\tgrade\ttitle\turl\tnote\n"
            "ab-manual\tprimary\tAlpha Bot Manual\thttps://example.org/manual\tSearch excerpt only, not fetched.\n",
            encoding="utf-8",
        )
        case_md = self.corpus / "content/15-case-studies/01-alpha-bot/alpha-bot.md"
        case_md.write_text(
            case_md.read_text(encoding="utf-8") + "\nSearch summaries report extra specs.\n",
            encoding="utf-8",
        )
        proc = self.run_tool("case_studies.py", "--check")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("graded 'primary'", proc.stderr)
        self.assertIn("narrates search process", proc.stderr)

    def test_missing_facet_fails(self):
        f = self.corpus / "content/15-case-studies/01-alpha-bot/facets.tsv"
        f.write_text(
            "facet\tstatus\tsummary\tsection\n"
            "hardware\tdocumented\tOne Linux Arm board.\thardware-and-compute\n",
            encoding="utf-8",
        )
        proc = self.run_tool("case_studies.py", "--check")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("missing facet", proc.stderr)

    def test_bad_status_or_long_summary_or_missing_heading_fails(self):
        f = self.corpus / "content/15-case-studies/01-alpha-bot/facets.tsv"
        long_summary = " ".join(["word"] * 28)
        f.write_text(
            "facet\tstatus\tsummary\tsection\n"
            f"hardware\tguessed\t{long_summary}\tno-such-heading\n"
            "safety\tdocumented\tUses [@ab-manual] for safety.\tsafety-and-compliance\n",
            encoding="utf-8",
        )
        proc = self.run_tool("case_studies.py", "--check")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("status", proc.stderr)
        self.assertIn("25 words", proc.stderr)
        self.assertIn("no-such-heading", proc.stderr)
        self.assertIn("citation", proc.stderr)

    def test_check_notes_checks_case_studies_and_requires_category(self):
        self.assertEqual(self.run_tool("case_studies.py", "--updated", "2026-12-30").returncode, 0)
        proc = self.run_tool("check_notes.py")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        # Removing category from front matter fails check_notes.
        case_md = self.corpus / "content/15-case-studies/01-alpha-bot/alpha-bot.md"
        case_md.write_text(
            case_md.read_text(encoding="utf-8").replace("category: robot\n", ""),
            encoding="utf-8",
        )
        proc2 = self.run_tool("check_notes.py")
        self.assertNotEqual(proc2.returncode, 0)
        self.assertIn("category", proc2.stdout)

    def test_link_check_enforces_floors_on_case_studies(self):
        self.assertEqual(self.run_tool("case_studies.py", "--updated", "2026-12-30").returncode, 0)
        self.assertEqual(self.run_tool("merge_refs.py").returncode, 0)
        # Add www.iso.org to CANONICAL_SITES for this test corpus.
        build_py = self.corpus / "tools/build.py"
        build_py.write_text(
            build_py.read_text(encoding="utf-8").replace(
                '"github.com": "GitHub",',
                '"github.com": "GitHub",\n    "www.iso.org": "ISO",',
            ),
            encoding="utf-8",
        )
        proc = self.run_tool("link_check.py", "--report")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        # Strip links from case study -> link_check must fail on internal/external floor.
        case_md = self.corpus / "content/15-case-studies/01-alpha-bot/alpha-bot.md"
        stripped = case_md.read_text(encoding="utf-8")
        for target in ("(../../10-raw/01-hardware/hardware.md)",
                       "(../../10-raw/02-safety/safety.md)",
                       "(../../05-primer/_index.md)",
                       "(../../00-meta/_index.md)",
                       "(../../20-reports/_index.md)"):
            stripped = stripped.replace(target, "(#hardware-and-compute)")
        case_md.write_text(stripped, encoding="utf-8")
        proc2 = self.run_tool("link_check.py")
        self.assertNotEqual(proc2.returncode, 0)
        self.assertIn("fewer than", proc2.stderr)


if __name__ == "__main__":
    unittest.main()
