"""Tests for skills/deep-research/scripts/new_corpus.py --upgrade (UPG-1 to UPG-3).

    python -m unittest discover -s tests-python/deep-research
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "skills" / "deep-research"
SCRIPT = SKILL / "scripts" / "new_corpus.py"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args],
                          capture_output=True, text=True, encoding="utf-8")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digest(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): digest(p)
            for p in sorted(root.rglob("*")) if p.is_file()}


class Upgrade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.corpus = Path(self.tmp.name) / "corpus"
        proc = run("--dir", str(self.corpus), "--title", "Sample Corpus",
                   "--topics", "01-first", "--date", "2026-12-04")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        tools = self.corpus / "tools"
        build = tools / "build.py"
        text = build.read_text(encoding="utf-8")
        # The corpus's own settings, which an upgrade must keep.
        text = text.replace('    "github.com": "GitHub",\n}',
                            '    "github.com": "GitHub",\n    "sqlite.org": "SQLite",\n}')
        text = text.replace('"Edit the Markdown, not this page."',
                            '"Edit the Markdown, not this page. Licence: CC BY 4.0."')
        # An older copy of the tool: one line the skill no longer has.
        text = "# an older build.py\n" + text
        build.write_text(text, encoding="utf-8", newline="\n")
        css = self.corpus / "templates" / "static" / "site.css"
        css.write_text(css.read_text(encoding="utf-8") + "/* older */\n", encoding="utf-8")
        (tools / "test_theme.py").unlink()
        (tools / "figures" / "my_figure.py").write_text("# the corpus's own figure\n",
                                                        encoding="utf-8")
        gitignore = self.corpus / ".gitignore"
        gitignore.write_text("site/\n*.html\n", encoding="utf-8")

    def protected(self) -> dict[str, str]:
        out = {}
        for rel in ("content", "AGENTS.md", "README.md", "links.tsv", "url-names.tsv",
                    "normalisations.tsv"):
            p = self.corpus / rel
            if p.is_dir():
                out.update({f"{rel}/{k}": v for k, v in tree_digest(p).items()})
            elif p.exists():
                out[rel] = digest(p)
        return out

    def test_lists_and_changes_nothing(self):
        before = tree_digest(self.corpus)
        proc = run("--upgrade", str(self.corpus))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("changed  tools/build.py", proc.stdout)
        self.assertIn("changed  templates/static/site.css", proc.stdout)
        self.assertIn("new      tools/test_theme.py", proc.stdout)
        self.assertNotIn("my_figure.py", proc.stdout)
        self.assertEqual(tree_digest(self.corpus), before)

    def test_apply(self):
        protected = self.protected()
        proc = run("--upgrade", str(self.corpus), "--apply")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        build = (self.corpus / "tools" / "build.py").read_text(encoding="utf-8")
        self.assertNotIn("# an older build.py", build)
        self.assertIn("SITE_TITLE = 'Sample Corpus'", build)
        self.assertIn('"sqlite.org": "SQLite"', build)
        self.assertIn("Licence: CC BY 4.0.", build)
        self.assertIn("def inline_html_figures", build)
        self.assertEqual(digest(self.corpus / "templates" / "static" / "site.css"),
                         digest(SKILL / "assets" / "templates" / "static" / "site.css"))
        self.assertTrue((self.corpus / "tools" / "test_theme.py").exists())
        self.assertTrue((self.corpus / "tools" / "figures" / "my_figure.py").exists())
        backups = list((self.corpus / ".upgrade-backup").iterdir())
        self.assertEqual(len(backups), 1)
        old = (backups[0] / "tools" / "build.py").read_text(encoding="utf-8")
        self.assertIn("# an older build.py", old)
        self.assertTrue((backups[0] / "templates" / "static" / "site.css").exists())
        self.assertFalse((backups[0] / "tools" / "test_theme.py").exists())
        self.assertEqual(self.protected(), protected)
        gitignore = (self.corpus / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(".upgrade-backup/", gitignore)
        self.assertIn("!content/**/*.html", gitignore)

    def test_line_endings_alone_are_no_change(self):
        guide = self.corpus / "guides" / "figures.md"
        data = guide.read_bytes()
        lf = data.replace(b"\r\n", b"\n")
        # Flip the line endings, whichever the checkout wrote.
        guide.write_bytes(lf.replace(b"\n", b"\r\n") if data == lf else lf)
        proc = run("--upgrade", str(self.corpus))
        self.assertNotIn("guides/figures.md", proc.stdout)

    def test_second_run_finds_nothing(self):
        self.assertEqual(run("--upgrade", str(self.corpus), "--apply").returncode, 0)
        proc = run("--upgrade", str(self.corpus))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("up to date", proc.stdout)

    def test_upgraded_corpus_builds(self):
        self.assertEqual(run("--upgrade", str(self.corpus), "--apply").returncode, 0)
        for tool in ("merge_refs.py", "build.py"):
            proc = subprocess.run([sys.executable, str(self.corpus / "tools" / tool)],
                                  cwd=self.corpus, capture_output=True, text=True,
                                  encoding="utf-8")
            self.assertEqual(proc.returncode, 0, f"{tool}: {proc.stderr}")

    def test_refuses_a_folder_that_is_not_a_corpus(self):
        proc = run("--upgrade", str(Path(self.tmp.name)))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("not a corpus", proc.stderr)


class NewCorpusIgnoresNoFigures(unittest.TestCase):
    def test_gitignore_keeps_html_figures(self):
        with tempfile.TemporaryDirectory() as tmp:
            corpus = Path(tmp) / "c"
            self.assertEqual(run("--dir", str(corpus), "--title", "T").returncode, 0)
            lines = (corpus / ".gitignore").read_text(encoding="utf-8").splitlines()
            self.assertIn("!content/**/*.html", lines)
            self.assertIn(".upgrade-backup/", lines)


class NewCorpusKeepsResearchInDocs(unittest.TestCase):
    """Saved sources go in the project's docs/research/, never in var/."""

    def test_agents_and_fanout_guide_name_docs_research(self):
        with tempfile.TemporaryDirectory() as tmp:
            corpus = Path(tmp) / "c"
            self.assertEqual(run("--dir", str(corpus), "--title", "T").returncode, 0)
            for rel in ("AGENTS.md", "guides/research-fanout.md"):
                text = (corpus / rel).read_text(encoding="utf-8")
                self.assertIn("docs/research/", text, rel)
                self.assertNotIn("var/downloads", text, rel)


if __name__ == "__main__":
    unittest.main()
