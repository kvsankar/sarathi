"""Tests for skills/deep-research/scripts/new_corpus.py --upgrade (UPG-1 to UPG-5).

    python -m unittest discover -s tests-python/deep-research
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "skills" / "deep-research"
SCRIPT = SKILL / "scripts" / "new_corpus.py"


def run(*args: str, script: Path = SCRIPT, **options) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *args],
                          capture_output=True, text=True, encoding="utf-8", **options)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digest(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): digest(p)
            for p in sorted(root.rglob("*")) if p.is_file()}


def edit(path: Path, *pairs: tuple[str, str]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert text.count(old) == 1, f"{old!r} is {text.count(old)} times in {path.name}"
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")


class Upgrade(unittest.TestCase):
    """A corpus made by an older version of the skill, with changes of its own."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # The older skill: other lines in two files, one tool less, one more.
        self.old = Path(self.tmp.name) / "old-skill"
        for folder in ("assets", "references", "scripts"):
            shutil.copytree(SKILL / folder, self.old / folder,
                            ignore=shutil.ignore_patterns("__pycache__"))
        old_tools = self.old / "assets" / "tools"
        edit(old_tools / "build.py", ("import argparse\n", "# an older build.py\nimport argparse\n"))
        edit(self.old / "assets/templates/static/site.css",
             ('@charset "utf-8";\n', '@charset "utf-8";\n/* older */\n'))
        (old_tools / "test_theme.py").unlink()
        (old_tools / "old_tool.py").write_text("# no longer shipped\n", encoding="utf-8")

        self.corpus = Path(self.tmp.name) / "corpus"
        proc = run("--dir", str(self.corpus), "--title", "Sample Corpus",
                   "--topics", "01-first", "--date", "2026-12-04",
                   script=self.old / "scripts" / "new_corpus.py")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        tools = self.corpus / "tools"
        # The corpus's own settings, which an upgrade must keep.
        edit(tools / "build.py",
             ('    "github.com": "GitHub",\n}',
              '    "github.com": "GitHub",\n    "sqlite.org": "SQLite",\n}'),
             ('"Edit the Markdown, not this page."',
              '"Edit the Markdown, not this page. Licence: CC BY 4.0."'))
        (tools / "figures" / "my_figure.py").write_text("# the corpus's own figure\n",
                                                        encoding="utf-8")
        gitignore = self.corpus / ".gitignore"
        gitignore.write_text("site/\n*.html\n", encoding="utf-8")

    def customise(self):
        """Changes of the corpus to shipped files, one in each of three files."""
        edit(self.corpus / "tools/build.py",
             ("def site_name(url", "def reading_minutes(words):\n    return words // 200\n\n\ndef site_name(url"))
        edit(self.corpus / "templates/static/site.js",
             ('"deep-research-theme-v1"', '"sample-theme"'))
        css = self.corpus / "templates/static/site.css"
        css.write_text(css.read_text(encoding="utf-8") + "\n.wide-quote { color: red; }\n",
                       encoding="utf-8", newline="\n")

    def text(self, rel: str) -> str:
        return (self.corpus / rel).read_text(encoding="utf-8")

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
        self.assertIn("retired  tools/old_tool.py", proc.stdout)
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
        self.assertTrue((self.corpus / "tools" / "old_tool.py").exists())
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

    def test_keeps_the_changes_of_the_corpus(self):
        self.customise()
        proc = run("--upgrade", str(self.corpus))
        self.assertIn("merged   tools/build.py", proc.stdout)
        self.assertIn("merged   templates/static/site.css", proc.stdout)
        # The skill did not change this file, so the corpus's copy stays.
        self.assertIn("kept     templates/static/site.js", proc.stdout)
        old = self.text("templates/static/site.css")
        record = digest(self.corpus / ".skill-base.zip")
        proc = run("--upgrade", str(self.corpus), "--apply")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("def reading_minutes(words)", self.text("tools/build.py"))
        self.assertIn('"sqlite.org": "SQLite"', self.text("tools/build.py"))
        self.assertNotIn("# an older build.py", self.text("tools/build.py"))
        self.assertIn('"sample-theme"', self.text("templates/static/site.js"))
        self.assertIn(".wide-quote", self.text("templates/static/site.css"))
        self.assertNotIn("/* older */", self.text("templates/static/site.css"))
        backup = next((self.corpus / ".upgrade-backup").iterdir())
        self.assertEqual((backup / "templates/static/site.css").read_text(encoding="utf-8"), old)
        self.assertEqual(digest(backup / ".skill-base.zip"), record)
        # The corpus's changes are still known as its own the next time.
        self.assertIn("up to date", run("--upgrade", str(self.corpus)).stdout)
        edit(self.corpus / "tools/build.py", ("words // 200", "words // 250"))
        self.assertIn("up to date", run("--upgrade", str(self.corpus)).stdout)

    def test_a_change_on_both_sides_is_left_to_a_person(self):
        edit(self.corpus / "templates/static/site.css", ("/* older */", "/* the corpus's own */"))
        before = tree_digest(self.corpus)
        proc = run("--upgrade", str(self.corpus))
        self.assertIn("conflict templates/static/site.css", proc.stdout)
        self.assertEqual(tree_digest(self.corpus), before)
        proc = run("--upgrade", str(self.corpus), "--apply")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("templates/static/site.css", proc.stderr)
        css = self.text("templates/static/site.css")
        self.assertIn("<<<<<<< ", css)
        self.assertIn("/* the corpus's own */", css)
        # Nothing more happens until every marker is gone.
        (self.corpus / "templates/static/site.css").write_text(
            "\n".join(line for line in css.split("\n") if line[:8] not in ("<<<<<<< ", ">>>>>>> ")),
            encoding="utf-8", newline="\n")
        self.assertEqual(run("--upgrade", str(self.corpus)).returncode, 2)
        (self.corpus / "templates/static/site.css").write_text(css, encoding="utf-8", newline="\n")
        before = tree_digest(self.corpus)
        proc = run("--upgrade", str(self.corpus), "--apply")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("templates/static/site.css", proc.stderr)
        self.assertEqual(tree_digest(self.corpus), before)
        start, end = css.index("<<<<<<< "), css.index("\n", css.index(">>>>>>> ")) + 1
        (self.corpus / "templates/static/site.css").write_text(
            css[:start] + "/* the corpus's own */\n" + css[end:], encoding="utf-8", newline="\n")
        proc = run("--upgrade", str(self.corpus))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("up to date", proc.stdout)

    def test_a_file_of_the_corpus_with_a_new_shipped_name_is_not_lost(self):
        (self.corpus / "tools/test_theme.py").write_text("# the corpus's own\n", encoding="utf-8")
        proc = run("--upgrade", str(self.corpus), "--apply")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("# the corpus's own", self.text("tools/test_theme.py"))

    def test_without_a_record_nothing_is_overwritten(self):
        self.customise()
        (self.corpus / ".skill-base.zip").unlink()
        before = tree_digest(self.corpus)
        proc = run("--upgrade", str(self.corpus))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("unknown  tools/build.py", proc.stdout)
        proc = run("--upgrade", str(self.corpus), "--apply")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--base", proc.stderr)
        self.assertIn("--replace", proc.stderr)
        self.assertEqual(tree_digest(self.corpus), before)

    def test_base_names_the_version_that_made_the_corpus(self):
        self.customise()
        (self.corpus / ".skill-base.zip").unlink()
        proc = run("--upgrade", str(self.corpus), "--base", str(self.old), "--apply")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("def reading_minutes(words)", self.text("tools/build.py"))
        self.assertIn(".wide-quote", self.text("templates/static/site.css"))
        self.assertIn("up to date", run("--upgrade", str(self.corpus)).stdout)

    def refused(self, *args: str, **options) -> str:
        before = tree_digest(self.corpus)
        proc = run("--upgrade", str(self.corpus), *args, "--apply", **options)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertTrue(proc.stderr.startswith("error: "), proc.stderr)
        self.assertEqual(tree_digest(self.corpus), before)
        return proc.stderr

    def test_a_base_that_cannot_be_right_is_refused(self):
        self.assertIn(".skill-base.zip", self.refused("--base", str(self.old)))
        (self.corpus / ".skill-base.zip").unlink()
        self.assertIn("not a copy of this skill", self.refused("--base", str(self.corpus)))
        # The installed skill: old text of the skill would pass as the corpus's own.
        self.assertIn("same version", self.refused("--base", str(SKILL)))

    def test_a_damaged_file_stops_the_upgrade(self):
        record = self.corpus / ".skill-base.zip"
        data = record.read_bytes()
        record.write_bytes(data[:1000])
        self.refused()
        for place in range(200, 1000, 100):  # one wrong byte in the packed text
            record.write_bytes(data[:place] + bytes([data[place] ^ 255]) + data[place + 1:])
            self.assertIn("damaged", self.refused())
        record.write_bytes(data)
        (self.corpus / "tools/build.py").write_bytes(b"\xff\xfe broken")
        self.refused()

    @unittest.skipIf(os.name == "nt", "the stand-in for Git is a shell script")
    def test_a_git_that_does_not_work_empties_no_file(self):
        self.customise()
        bin_dir = Path(self.tmp.name) / "bin"
        bin_dir.mkdir()
        # As on a Mac without its developer tools: status 1 and no output.
        (bin_dir / "git").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (bin_dir / "git").chmod(0o755)
        self.refused(env={**os.environ, "PATH": str(bin_dir)})
        (bin_dir / "git").unlink()
        self.assertIn("Git", self.refused(env={**os.environ, "PATH": str(bin_dir)}))

    def test_changes_in_files_with_windows_line_ends_merge(self):
        self.customise()
        for rel in ("tools/build.py", "templates/static/site.css"):
            path = self.corpus / rel
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        proc = run("--upgrade", str(self.corpus), "--apply")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("def reading_minutes(words)", self.text("tools/build.py"))

    def test_a_failed_write_leaves_whole_files_and_can_be_repeated(self):
        self.customise()
        before = tree_digest(self.corpus)
        spec = importlib.util.spec_from_file_location("new_corpus", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        replace, done = os.replace, []

        def fail_the_second_time(src, dest):
            if done:
                raise OSError("disk full")
            done.append(Path(dest).relative_to(self.corpus.resolve()).as_posix())
            replace(src, dest)

        with mock.patch.object(module.os, "replace", fail_the_second_time), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(module.upgrade(self.corpus.resolve(), True), 2)
        after = tree_digest(self.corpus)
        # One file is new, each other one is the old one, and so is the record.
        self.assertNotEqual(done, [".skill-base.zip"])
        self.assertEqual({rel: after[rel] for rel in before if rel not in done},
                         {rel: before[rel] for rel in before if rel not in done})
        self.assertFalse(list(self.corpus.rglob("*.part")))
        self.assertEqual(run("--upgrade", str(self.corpus), "--apply").returncode, 0)
        self.assertIn(".wide-quote", self.text("templates/static/site.css"))

    def test_options_of_an_upgrade_need_an_upgrade(self):
        new = str(Path(self.tmp.name) / "another")
        self.assertEqual(run("--dir", new, "--title", "T", "--replace").returncode, 2)
        self.assertEqual(run("--dir", new, "--title", "T", "--base", str(self.old)).returncode, 2)
        self.assertEqual(run("--upgrade", str(self.corpus), "--replace",
                             "--base", str(self.old)).returncode, 2)
        self.assertFalse(Path(new).exists())

    def test_replace_gives_up_the_changes_of_the_corpus(self):
        self.customise()
        (self.corpus / ".skill-base.zip").unlink()
        proc = run("--upgrade", str(self.corpus), "--replace", "--apply")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("def reading_minutes(words)", self.text("tools/build.py"))
        self.assertIn('"sqlite.org": "SQLite"', self.text("tools/build.py"))
        backup = next((self.corpus / ".upgrade-backup").iterdir())
        self.assertIn("def reading_minutes(words)", (backup / "tools/build.py").read_text(encoding="utf-8"))
        self.assertIn("up to date", run("--upgrade", str(self.corpus)).stdout)

    def test_upgraded_corpus_builds(self):
        self.customise()
        self.assertEqual(run("--upgrade", str(self.corpus), "--apply").returncode, 0)
        for tool in ("merge_refs.py", "build.py"):
            proc = subprocess.run([sys.executable, str(self.corpus / "tools" / tool)],
                                  cwd=self.corpus, capture_output=True, text=True,
                                  encoding="utf-8")
            self.assertEqual(proc.returncode, 0, f"{tool}: {proc.stderr}")

    def test_a_corpus_equal_to_the_skill_gets_its_record(self):
        fresh = Path(self.tmp.name) / "fresh"
        self.assertEqual(run("--dir", str(fresh), "--title", "T").returncode, 0)
        record = fresh / ".skill-base.zip"
        data = record.read_bytes()
        record.unlink()
        self.assertEqual(run("--upgrade", str(fresh), "--apply").returncode, 0)
        self.assertEqual(record.read_bytes(), data)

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
