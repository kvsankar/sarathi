"""Corpus-local tests for case studies (tools/case_studies.py)."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = Path(__file__).resolve().parent
CASES_DIR = ROOT / "content" / "15-case-studies"

sys.path.insert(0, str(TOOLS))
import case_studies  # noqa: E402


class CaseStudiesCorpusTest(unittest.TestCase):
    def test_pandoc_id_handles_explicit_and_plain_headings(self):
        self.assertEqual(case_studies.pandoc_id("Hardware and compute"), "hardware-and-compute")
        self.assertEqual(case_studies.pandoc_id("Custom Heading {#my-id}"), "my-id")

    @unittest.skipUnless((CASES_DIR / "facets.tsv").is_file(),
                         "corpus has no content/15-case-studies/facets.tsv")
    def test_case_studies_check_and_comparison_freshness(self):
        proc = subprocess.run(
            [sys.executable, str(TOOLS / "case_studies.py"), "--check"],
            cwd=str(ROOT),
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
