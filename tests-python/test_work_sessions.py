"""Tests of skills/work-sessions/scripts/work.py. The names in brackets are the requirements in specs/work-sessions.md."""

import contextlib
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

PROGRAM = Path(__file__).resolve().parents[1] / "skills" / "work-sessions" / "scripts" / "work.py"
sys.path.insert(0, str(PROGRAM.parent))
import work  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.base = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "WORK_"))}
        self.git(self.root, "init", "-q", "--bare", "-b", "main", "team/app.git")
        self.git(self.root, "init", "-q", "--bare", "-b", "main", "team/plans.git")
        seed = self.clone("seed", self.person("seed", "seed"))
        (seed / ".gitignore").write_text("node_modules/\nnotes/\ndata/\n", encoding="utf-8")
        (seed / "a.txt").write_text("one\n", encoding="utf-8")
        self.git(seed, "add", ".")
        self.git(seed, "commit", "-qm", "first")
        self.git(seed, "push", "-q", "origin", "main")

    def person(self, place, who, **settings):
        """An environment: its own home, Git settings and place."""
        home = self.root / "homes" / place
        home.mkdir(parents=True, exist_ok=True)
        lines = [f"[user]\nname = {who.title()}\nemail = {who}@example.org\n"] if who else []
        lines += ['[protocol "file"]\nallow = always\n[work]\n']
        lines += [f"{k} = {json.dumps(str(v))}\n" for k, v in settings.items()]
        (home / "gitconfig").write_text("".join(lines), encoding="utf-8")
        return {**self.base, "GIT_CONFIG_GLOBAL": str(home / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1",
                "WORK_SESSIONS_HOME": str(home / "state")}

    def git(self, where, *args, env=None):
        return subprocess.run(["git", *args], cwd=where, env=env or {**self.base, **getattr(self, "seed_env", {})},
                              capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()

    def clone(self, name, env, of="app"):
        self.seed_env = env
        folder = self.root / "places" / name / of
        folder.parent.mkdir(parents=True, exist_ok=True)
        self.git(self.root, "clone", "-q", str(self.root / "team" / f"{of}.git"), str(folder), env=env)
        return folder

    def work(self, env, where, *args, code=0):
        done = subprocess.run([sys.executable, "-I", str(PROGRAM), *map(str, args)], cwd=where, env=env,
                              capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def inside(self, env, where, *args):
        """Run a command in this process, so that a test can put something in its way."""
        before, text = Path.cwd(), io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
            with mock.patch.object(work, "ENV", work.environment()):
                os.chdir(where)
                try:
                    code = work.run([str(one) for one in args])
                finally:
                    os.chdir(before)
        return code, text.getvalue()

    def server(self, *args, of="app"):
        return self.git(self.root / f"team/{of}.git", *args)

    def commit(self, where, message, env):
        self.git(where, "add", ".", env=env)
        self.git(where, "commit", "-qm", message, env=env)

    def note(self, text="State"):
        path = self.root / "note.md"
        path.write_text(text, encoding="utf-8")
        return path

    def registry(self, env):
        return json.loads((Path(env["WORK_SESSIONS_HOME"]) / "folders.json").read_text(encoding="utf-8"))


class WithClones(Case):
    def setUp(self):
        super().setUp()
        self.mac = self.person("mac", "ann")
        self.one = self.clone("mac", self.mac)
        self.made = {}

    def new(self, session="a", branch="work/x", *more):
        self.work(self.mac, self.one, "take", branch, "--new", "--confirm-first", *more)
        self.made.setdefault(session, []).append(branch)
        return self.one.parent / f"app-{branch.split('/')[-1]}"

    def save(self, where, *more, env=None, text="State", code=0):
        return self.work(env or self.mac, where, "save", self.note(text), "--confirm-first", *more, code=code)

    def done(self, session="a"):
        for branch in self.made.get(session, []):
            self.work(self.mac, self.one, "save", "--state", "done", "--branch", branch)

    def other(self, who="ann", place="other"):
        """A second environment, of the same person or of another one."""
        env = self.person(place, who)
        return env, self.clone(place, env)

    def branch_with_a_commit(self, name="work/x"):
        """A worktree with a commit that the server has too."""
        folder = self.new(branch=name)
        (folder / "own.txt").write_text("own\n", encoding="utf-8")
        self.commit(folder, "own work", self.mac)
        self.git(folder, "push", "-q", "origin", name, env=self.mac)
        return folder

    def with_files(self, folder, *more, env=None):
        listed = re.search(r"--push ([0-9a-f]+)", self.work(env or self.mac, folder, "save", "--files"))[1]
        return self.work(env or self.mac, folder, "save", "--files", "--push", listed, *more)

    def saved(self, folder):
        self.with_files(folder)
        self.done()
        return self.clean("--apply")

    def files_of(self, branch="work/x", of="app"):
        return json.loads(self.server("show", f"refs/work/{branch}:state.json", of=of))["files"]

    def copy(self, days=1):
        self.work(self.mac, self.one, "copy", "--purpose", "review", "--days", days)
        return next((k, Path(e["path"])) for k, e in self.registry(self.mac).items() if e["kind"] == "copy")

    def settings(self, **entries):
        (self.one / ".agents").mkdir(exist_ok=True)
        (self.one / ".agents/work-sessions.json").write_text(json.dumps(entries), encoding="utf-8")
        self.commit(self.one, "settings", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)

    def clean(self, *more, env=None):
        return self.work(env or self.mac, self.one, "clean", *more)

    def with_submodule(self):
        self.git(self.one, "submodule", "add", "-q", str(self.root / "team/plans.git"), "sub", env=self.mac)
        self.commit(self.one, "sub", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        folder = self.new()
        self.git(folder, "submodule", "update", "-q", "--init", env=self.mac)
        return folder

    def fill_plans(self):
        plans = self.clone("filler", self.mac, of="plans")
        (plans / "p.txt").write_text("p\n", encoding="utf-8")
        self.commit(plans, "p", self.mac)
        self.git(plans, "push", "-q", "origin", "HEAD:main", env=self.mac)

    def outer(self):
        """A pushed branch with a submodule in use, on a branch of its own."""
        self.fill_plans()
        folder = self.with_submodule()
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        self.git(folder / "sub", "switch", "-qc", "inner", env=self.mac)
        return folder, folder / "sub"

    def push_files(self, folder, *more, env=None):
        env = env or self.mac
        text = self.work(env, folder, "save", "--files", *more)
        return text, self.save(folder, "--files", *more, "--push", re.search(r"--push (\w+)", text)[1], env=env)

    def failing_hook(self, clone, name="post-checkout"):
        hook = clone / ".git/hooks" / name
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\ntouch made\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        return hook


class Who(WithClones):
    def test_without_an_address_nothing_is_written(self):  # [WS-2]
        nobody = self.person("new", None)
        two = self.clone("new", nobody)
        self.assertIn("user.email", self.save(two, env=nobody, code=3))
        self.assertIn("user.email", self.work(nobody, two, "take", "work/x", "--new", "--confirm-first", code=3))
        self.save(self.one)
        text = self.work(nobody, two, "start")
        self.assertIn("user.email", text)
        self.assertIn("main", text)
        self.assertEqual(1, len(self.server("for-each-ref", "refs/work").splitlines()))

    def test_the_same_person_in_another_account_sees_the_note_as_their_own(self):  # [WS-1]
        self.branch_with_a_commit()
        self.save(self.one.parent / "app-x", "--state", "paused", "--as", "agent one")
        env, two = self.other()
        text = self.work(env, two, "start")
        self.assertRegex(text, r"(?s)Your work:\s+work/x: paused.*agent one")
        self.assertNotIn("Work of others", text)

    def test_two_addresses_of_one_person(self):  # [WS-1]
        (self.one / ".mailmap").write_text("Ann <ann@example.org> <ann@work.example>\n", encoding="utf-8")
        self.commit(self.one, "map", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        self.save(self.new(), "--state", "handed-over", "--words", "go on there")
        env, two = self.other()
        self.git(two, "config", "user.email", "ann@work.example", env=env)
        self.assertRegex(self.work(env, two, "start"), r"(?s)Your work:\s+work/x")

    def test_an_address_is_the_same_in_capital_letters(self):  # [WS-1]
        self.save(self.one, "--state", "handed-over", "--words", "go on")
        env = {**self.mac, "GIT_AUTHOR_EMAIL": "Ann@Example.org"}
        self.assertRegex(self.work(env, self.one, "start"), r"Your work:\s+main")

    def test_the_address_of_the_environment_counts(self):  # [WS-1]
        env = {**self.mac, "GIT_AUTHOR_EMAIL": "bob@example.org"}
        self.save(self.one, env=env)
        self.assertRegex(self.work(env, self.one, "start"), r"Your work:\s+main")
        self.assertRegex(self.work(self.mac, self.one, "start"), r"Work of others:\s+main")

    def test_the_first_note_needs_a_confirmation(self):  # [WS-4]
        text = self.work(self.mac, self.one, "save", self.note(), code=3)
        self.assertIn("can read", text)
        self.assertIn("ann@example.org", text)
        self.assertIn("no commit", text)
        self.assertEqual("", self.server("for-each-ref", "refs/work"))
        self.git(self.one, "commit", "-q", "--allow-empty", "-m", "mine", env=self.mac)
        self.assertNotIn("no commit", self.work(self.mac, self.one, "save", self.note(), code=3))
        self.save(self.one)
        self.work(self.mac, self.one, "take", "work/y", "--new")

    def test_places_differ_and_a_label_can_change(self):  # [WS-3]
        env, two = self.other()
        first, second = self.work(self.mac, self.one, "place"), self.work(env, two, "place")
        self.assertNotEqual(first, second)
        self.assertEqual(first, self.work(self.mac, self.one, "place"))
        self.assertIn("laptop", self.work(self.mac, self.one, "place", "--name", "laptop"))

    def test_a_note_holds_nothing_private_that_the_program_adds(self):  # [WS-5]
        folder = self.new()
        (folder / "new.txt").write_text("x", encoding="utf-8")
        self.with_files(folder)
        notes = self.git(self.root / "team/app.git", "log", "-p", "--first-parent", "--format=%B", "refs/work/work/x")
        for private in (str(self.root), os.uname().nodename if hasattr(os, "uname") else "no-such-host"):
            self.assertNotIn(private, notes)

    def test_one_home_on_two_machines_is_two_places_and_the_first_is_found_again(self):  # [WS-3]
        self.new()
        there = {**self.mac, "WORK_SESSIONS_PLACE": "another machine"}
        first = self.work(self.mac, self.one, "place")
        self.assertNotEqual(first, self.work(there, self.one, "place"))
        self.assertNotIn("app-x", self.work(there, self.one, "clean", "--apply"))
        self.assertEqual(first, self.work(self.mac, self.one, "place"))
        link = self.root / "link"
        try:
            link.symlink_to(self.mac["WORK_SESSIONS_HOME"], target_is_directory=True)
        except OSError:
            return
        self.assertEqual(first, self.work({**self.mac, "WORK_SESSIONS_HOME": str(link)}, self.one, "place"))


class Notes(WithClones):
    def test_two_people_and_two_branches(self):  # [WS-12, case 3]
        self.save(self.branch_with_a_commit("work/eclipse"), "--state", "paused", text="next: the tests")
        ravi, two = self.other("ravi", "ravi")
        self.work(ravi, two, "take", "work/login", "--new", "--confirm-first")
        self.work(ravi, two.parent / "app-login", "save", "--state", "paused")
        text = self.work(self.mac, self.one, "start")
        self.assertRegex(text, r"(?s)Your work:\s+work/eclipse: paused.*Work of others:\s+work/login: paused.*ravi")
        text = self.work(ravi, two, "start")
        self.assertRegex(text, r"(?s)Your work:\s+work/login: paused.*Work of others:\s+work/eclipse: paused.*ann")
        self.assertIn("next: the tests", self.work(ravi, two, "show", "work/eclipse"))
        self.assertIn("ann", self.work(ravi, two, "take", "work/eclipse", code=3))

    def test_a_branch_on_the_branch_of_somebody_else(self):  # [WS-12, case 4]
        self.branch_with_a_commit("work/eclipse")
        self.git(self.one, "push", "-q", "origin", ":refs/work/work/eclipse", env=self.mac)
        ravi, two = self.other("ravi", "ravi")
        self.git(two, "switch", "-qc", "work/login-2", "--no-track", "origin/work/eclipse", env=ravi)
        self.git(two, "commit", "-q", "--allow-empty", "-m", "login", env=ravi)
        self.git(two, "push", "-q", "origin", "work/login-2", env=ravi)
        self.git(self.one, "fetch", "-q", env=self.mac)
        mine, his = self.work(self.mac, self.one, "start"), self.work(ravi, two, "start")
        self.assertRegex(mine, r"without a note.*\n\s+work/eclipse")
        self.assertNotIn("login-2", mine)
        self.assertRegex(his, r"without a note.*\n\s+work/login-2")
        self.assertNotIn("work/eclipse", his)

    def test_a_merge_at_the_end_does_not_change_whose_branch_it_is(self):  # [WS-12]
        self.git(self.one, "switch", "-qc", "work/m", env=self.mac)
        self.git(self.one, "commit", "-q", "--allow-empty", "-m", "mine", env=self.mac)
        ravi, two = self.other("ravi", "ravi")
        self.git(two, "commit", "-q", "--allow-empty", "-m", "his", env=ravi)
        self.git(two, "push", "-q", "origin", "main", env=ravi)
        self.git(self.one, "fetch", "-q", env=self.mac)
        self.git(self.one, "merge", "-q", "--no-edit", "origin/main", env={**self.mac, "GIT_AUTHOR_EMAIL": "bot@example.org"})
        self.assertIn("work/m", self.work(self.mac, self.one, "start"))

    def test_a_commit_of_somebody_else_leaves_the_note_with_its_person(self):  # [WS-26, case 5]
        folder = self.branch_with_a_commit()
        self.save(folder, "--state", "paused")
        ravi, two = self.other("ravi", "ravi")
        self.git(two, "switch", "-q", "work/x", env=ravi)
        self.git(two, "commit", "-q", "--allow-empty", "-m", "a correction", env=ravi)
        self.git(two, "push", "-q", "origin", "work/x", env=ravi)
        text = self.work(self.mac, self.one, "start")
        self.assertRegex(text, r"(?s)Your work:\s+work/x: paused.*commits that are not here")
        self.assertRegex(self.work(ravi, two, "start"), r"(?s)Work of others:\s+work/x")

    def test_whose_words_are_needed(self):  # [WS-16]
        folder = self.branch_with_a_commit()
        self.assertIn("working", self.work(self.mac, self.one, "take", "work/x", code=3))  # also in the clone that has it
        self.assertIn("words", self.work(self.mac, folder, "save", "--state", "handed-over", code=3))
        env, two = self.other()
        self.assertIn("working", self.work(env, two, "take", "work/x", code=3))
        self.work(self.mac, folder, "save", "--state", "paused")
        self.assertIn("paused", self.work(env, two, "take", "work/x", code=3))
        self.work(self.mac, folder, "save", "--state", "working", code=3)
        self.work(self.mac, folder, "save", "--state", "handed-over", "--words", "I go to the other machine")
        self.assertIn("I go to the other machine", self.work(env, two, "start"))
        ravi, three = self.other("ravi", "ravi")
        self.assertIn("ann", self.work(ravi, three, "take", "work/x", code=3))
        self.work(env, two, "take", "work/x", "--as", "agent two")
        self.assertTrue((two.parent / "app-x/own.txt").exists())
        self.assertRegex(self.work(env, two, "start"), r"work/x: working.*\n.*agent two")

    def test_done_work_starts_again_only_with_words(self):  # [WS-16]
        folder = self.branch_with_a_commit()
        self.done()
        self.assertNotRegex(self.work(self.mac, self.one, "start"), r"work/x: ")
        self.work(self.mac, folder, "save", "--state", "working", code=3)
        self.assertIn("done", self.work(self.mac, self.one, "take", "work/x", code=3))
        self.work(self.mac, self.one, "take", "work/x", "--words", "one more option")
        self.assertIn("work/x: working", self.work(self.mac, self.one, "start"))

    def test_a_session_that_lost_the_work_cannot_write(self):  # [WS-13, WS-14, case 7]
        folder = self.branch_with_a_commit()
        self.work(self.mac, folder, "check")
        env, two = self.other()
        self.work(env, two, "take", "work/x", "--words", "I am at the other machine")
        before = self.server("for-each-ref", "refs/work")
        self.assertIn("Stop", self.work(self.mac, folder, "check", code=3))
        self.assertIn("work/x", self.save(folder, code=3))
        self.assertEqual(before, self.server("for-each-ref", "refs/work"))
        self.work(self.mac, folder, "take", "work/x", "--words", "back again")
        self.work(self.mac, folder, "check")
        self.assertIn("Stop", self.work(env, two.parent / "app-x", "check", code=3))

    def test_check_needs_work_that_goes_on(self):  # [WS-14]
        folder = self.new()
        self.work(self.mac, folder, "save", "--state", "paused")
        self.assertIn("paused", self.work(self.mac, folder, "check", code=3))
        self.assertIn("no note", self.work(self.mac, self.one, "check", code=3))

    def slow_git(self):
        """A git that waits before each push, so that two programs always meet."""
        folder = self.root / "slow"
        folder.mkdir()
        real = shutil.which("git")
        (folder / "git").write_text(f'#!/bin/sh\ncase " $* " in *" push "*) sleep 1;; esac\nexec "{real}" "$@"\n', encoding="utf-8")
        (folder / "git").chmod(0o755)
        return f"{folder}{os.pathsep}{self.mac['PATH']}"

    @unittest.skipIf(os.name == "nt", "needs a shell script")
    def test_one_of_two_sessions_wins(self):  # [WS-13]
        self.save(self.branch_with_a_commit(), "--state", "handed-over", "--words", "go on")
        path, clones = self.slow_git(), [self.other(place=f"p{i}") for i in range(3)]
        running = [subprocess.Popen([sys.executable, "-I", str(PROGRAM), "take", "work/x"], cwd=two, env={**env, "PATH": path},
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for env, two in clones]
        texts = [one.communicate()[0] for one in running]
        self.assertEqual([0, 3, 3], sorted(one.returncode for one in running), "".join(texts))
        for (env, two), one in zip(clones, running):
            self.assertEqual(one.returncode == 0, (two.parent / "app-x").exists())
            self.assertEqual(one.returncode == 0, bool(self.git(two, "branch", "--list", "work/x", env=env)))

    def test_a_note_in_between_is_not_replaced(self):  # [WS-13]
        folder = self.new()
        push = work.output

        def slow(*args, **more):
            if "push" in args and not slow.met:
                slow.met = True
                self.save(folder, text="of the other session")
            return push(*args, **more)
        slow.met = False
        with mock.patch.object(work, "output", slow):
            self.assertEqual(3, self.inside(self.mac, folder, "save", self.note("mine"))[0])
        self.assertIn("of the other session", self.work(self.mac, self.one, "show", "work/x"))

    @unittest.skipIf(os.name == "nt", "needs a shell script")
    def test_a_lost_answer_of_a_push_is_no_failure(self):  # [WS-13]
        folder = self.root / "lossy"
        folder.mkdir()
        real = shutil.which("git")
        (folder / "git").write_text(f'#!/bin/sh\n"{real}" "$@" || exit $?\ncase " $* " in *" push "*) exit 1;; esac\n', encoding="utf-8")
        (folder / "git").chmod(0o755)
        self.save(self.one, env={**self.mac, "PATH": f"{folder}{os.pathsep}{self.mac['PATH']}"})
        self.save(self.one, text="second")

    def test_a_note_can_be_read_with_git_alone(self):  # [WS-10]
        self.save(self.one, text="the pl\u00e4n")
        self.git(self.root, "clone", "-q", "team/app.git", "plain")
        self.git(self.root / "plain", "fetch", "-q", "origin", "refs/work/main")
        self.assertEqual("the pl\u00e4n", self.git(self.root / "plain", "show", "FETCH_HEAD:note.md"))

    def test_what_a_save_keeps(self):  # [WS-15]
        folder = self.new()
        self.assertRegex(self.work(self.mac, self.one, "start"), "work/x: working")
        self.save(folder, text="the plan")
        self.work(self.mac, folder, "save", "--state", "paused")
        text = self.work(self.mac, folder, "show")
        self.assertIn("the plan", text)
        self.assertIn("paused", text)
        self.save(folder, text="a better plan")
        text = self.work(self.mac, folder, "show")
        self.assertIn("paused", text)
        self.assertNotIn("the plan", text)
        self.assertIn("needs a text", self.work(self.mac, self.one, "save", "--confirm-first", code=3))

    def test_a_text_comes_from_the_input_too(self):  # [WS-15]
        folder = self.new()
        for text, code in (("the pl\u00e4n", 0), ("", 3)):
            done = subprocess.run([sys.executable, str(PROGRAM), "save", "-"], cwd=folder, env=self.mac, input=text.encode(), capture_output=True)
            self.assertEqual(code, done.returncode, done.stderr)
        self.assertIn("the pl\u00e4n", self.work(self.mac, folder, "show"))

    def test_the_note_of_another_person_on_the_main_branch(self):  # [WS-17, case 11]
        self.save(self.one)
        ravi, two = self.other("ravi", "ravi")
        text = self.save(two, env=ravi, code=3)
        self.assertIn("ann", text)
        self.assertIn("branch of your own", text)
        self.assertIn("ann@", self.server("log", "-1", "--format=%ae", "refs/work/main"))

    def test_two_people_share_a_branch(self):  # [WS-17, case 6]
        self.save(self.branch_with_a_commit(), text="of Ann")
        ravi, two = self.other("ravi", "ravi")
        self.git(two, "switch", "-q", "work/x", env=ravi)
        self.assertIn("ann", self.save(two, env=ravi, code=3))
        text = self.work(ravi, two, "take", "work/x", "--words", "Ann and I share this", "--confirm-first")
        self.assertIn("of Ann", text)
        self.save(two, env=ravi, text="of both")
        self.assertRegex(self.work(self.mac, self.one, "start"), r"(?s)Work of others:\s+work/x")
        self.assertEqual("of Ann", self.server("show", "refs/work/work/x~2:note.md"))

    def test_work_without_a_commit(self):  # [case 8]
        self.save(self.new(branch="work/study"), "--state", "paused", text="read three papers")
        self.git(self.one.parent / "app-study", "push", "-q", "origin", "work/study", env=self.mac)
        env, two = self.other()
        self.assertRegex(self.work(env, two, "start"), r"Your work:\s+work/study: paused")
        self.work(env, two, "take", "work/study", "--words", "continue")

    def test_a_repository_without_a_server(self):  # [WS-11]
        self.git(self.one, "remote", "remove", "origin", env=self.mac)
        folder = self.new()
        self.assertIn("only on this machine", self.save(folder, "--state", "paused"))
        self.assertRegex(self.work(self.mac, self.one, "start"), "(?s)only on this machine.*work/x: paused")
        self.work(self.mac, folder, "take", "work/x", "--words", "go on")
        self.done()
        self.assertIn("can go", self.clean())

    def test_another_name_of_the_remote(self):  # [WS-11]
        self.save(self.one)
        self.git(self.one, "remote", "rename", "origin", "upstream", env=self.mac)
        self.assertRegex(self.work(self.mac, self.one, "start"), "main: working")
        self.git(self.one, "remote", "add", "another", "x", env=self.mac)
        self.git(self.one, "branch", "--unset-upstream", env=self.mac)
        text = self.work(self.mac, self.one, "start", code=1)
        self.assertNotIn("No branch", text)

    def test_notes_go_where_the_branch_goes(self):  # [WS-11]
        self.git(self.root, "clone", "-q", "--bare", "team/app.git", "fork.git")
        self.git(self.one, "remote", "set-url", "--push", "origin", str(self.root / "fork.git"), env=self.mac)
        self.save(self.one)
        self.assertEqual("", self.server("for-each-ref", "refs/work"))
        self.assertRegex(self.work(self.mac, self.one, "start"), "main: working")

    def test_a_newer_note_or_a_too_old_program_is_refused(self):  # [WS-18]
        self.save(self.one)
        (self.one / ".agents").mkdir()
        (self.one / ".agents/work-sessions.json").write_text('{"least_version": "99.0"}', encoding="utf-8")
        self.assertIn("99.0", self.work(self.mac, self.one, "start", code=3))
        (self.one / ".agents/work-sessions.json").unlink()
        self.save(self.new())
        for text, answer in ((b'{"format": 99}', "newer"), (b"not a state", "damaged")):
            blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.one, input=text, env=self.mac,
                                  capture_output=True, check=True).stdout.decode().strip()
            tree = subprocess.run(["git", "mktree"], cwd=self.one, input=f"100644 blob {blob}\tstate.json\n".encode(), env=self.mac,
                                  capture_output=True, check=True).stdout.decode().strip()
            commit = self.git(self.one, "commit-tree", tree, "-m", "x", env=self.mac)
            self.git(self.one, "push", "-q", "-f", "origin", f"{commit}:refs/work/main", env=self.mac)
            self.work(self.mac, self.one, "take", "main", "--words", "go", code=3 if answer == "newer" else 1)
            said = self.work(self.mac, self.one, "start", code=1)
            self.assertIn(answer, said)
            self.assertIn("work/x: working", said)

    def test_what_cannot_be_read_is_not_reported_as_nothing(self):  # [WS-19, WS-51]
        self.git(self.one, "remote", "set-url", "origin", str(self.root / "gone.git"), env=self.mac)
        text = self.work(self.mac, self.one, "start", code=1)
        self.assertIn("cannot be read", text)
        self.assertNotIn("No branch", text)
        text = self.work(self.mac, self.root, "start", code=1)
        self.assertIn("checkout", text)
        self.assertNotIn("No branch", text)

    def test_nothing_saved(self):  # [WS-12]
        self.assertIn("No branch has a note", self.work(self.mac, self.one, "start"))

    def test_settings_of_the_checkout_and_the_caller_reach_the_server(self):  # [WS-11]
        self.git(self.one, "config", f"url.{self.root}/team/.insteadOf", "short:", env=self.mac)
        self.git(self.one, "remote", "set-url", "origin", "short:app.git", env=self.mac)
        self.save(self.one)
        self.git(self.one, "config", "--unset-all", f"url.{self.root}/team/.insteadOf", env=self.mac)
        env = {**self.mac, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{self.root}/team/.insteadOf", "GIT_CONFIG_VALUE_0": "short:"}
        self.assertIn("main: working", self.work(env, self.one, "start"))

    def test_a_home_that_cannot_be_written_is_named_at_once(self):
        self.save(self.one)
        (self.root / "file").write_text("x", encoding="utf-8")
        env = {**self.mac, "WORK_SESSIONS_HOME": str(self.root / "file/home")}
        self.assertIn("main: working", self.work(env, self.one, "start"))
        begun = time.monotonic()
        self.assertIn("WORK_SESSIONS_HOME", self.save(self.one, env=env, code=1))
        self.assertLess(time.monotonic() - begun, 10)

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "this account may write everywhere")
    def test_start_works_in_a_clone_that_can_only_be_read(self):  # [WS-12, WS-19]
        env, two = self.other()
        self.save(self.new(), text="far", env=self.mac)
        folders = [Path(top) for top, _, _ in os.walk(two)]
        for one in folders:
            one.chmod(0o555)
        try:
            self.assertRegex(self.work(env, two, "start"), r"Your work:\s+work/x: working")
            self.assertIn("far", self.work(env, two, "show", "work/x"))
        finally:
            for one in folders:
                one.chmod(0o755)

    def test_start_changes_nothing(self):  # [WS-12]
        self.save(self.branch_with_a_commit())
        env, two = self.other()

        def look():
            return self.git(two, "for-each-ref", env=env), sorted(str(one) for one in two.rglob("*") if "objects" not in one.parts)
        before = look()
        self.work(env, two, "start")
        self.work(env, two, "show", "work/x")
        self.assertEqual(before, look())

    def test_a_note_starts_no_hook_and_saved_files_do(self):  # [WS-10]
        folder = self.new()
        self.failing_hook(self.one, "pre-push")
        self.save(folder)
        (folder / "new.txt").write_text("x", encoding="utf-8")
        listed = re.search(r"--push ([0-9a-f]+)", self.work(self.mac, folder, "save", "--files"))[1]
        if os.name != "nt":
            self.work(self.mac, folder, "save", "--files", "--push", listed, code=1)
            self.assertEqual("", self.files_of())

    def test_what_is_only_here_is_said(self):  # [WS-47]
        folder = self.branch_with_a_commit()
        self.assertNotIn("only in this folder", self.save(folder))
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "not pushed", env=self.mac)
        self.assertRegex(self.save(folder), r"only in this folder: 1 file.*1 commit")
        env, two = self.other()
        self.assertRegex(self.work(env, two, "start"), r"only there: 1 file.*1 commit")
        self.with_files(folder)
        self.assertNotIn("only in this folder", self.save(folder, text="later"))
        self.assertNotEqual("", self.files_of())
        (folder / "loose.txt").write_text("y", encoding="utf-8")
        self.assertRegex(self.save(folder), r"only in this folder: 1 file")
        self.assertNotEqual("", self.files_of())  # the older version is better than nothing

    def test_a_name_below_the_name_of_another_note(self):  # [WS-10]
        self.new(branch="fix")
        self.done()
        self.git(self.one, "worktree", "remove", str(self.one.parent / "app-fix"), env=self.mac)
        self.git(self.one, "branch", "-m", "fix", "old", env=self.mac)
        new = ("take", "fix/login", "--new", "--confirm-first")
        self.assertIn("forget fix", self.work(self.mac, self.one, *new, code=3))
        self.server("update-ref", "-d", "refs/work/fix")
        self.work(self.mac, self.one, *new)
        self.assertIn("refs/removed/work/", self.git(self.one, "for-each-ref", "refs/removed", env=self.mac))
        self.assertIn("fix/login", self.work(self.mac, self.one, "take", "fix", "--new", code=3))

    def test_a_done_note_can_be_deleted(self):  # [WS-36]
        folder = self.new()
        (folder / "new.txt").write_text("x", encoding="utf-8")
        self.with_files(folder)
        self.assertIn("done", self.work(self.mac, self.one, "forget", "work/x", code=3))
        self.done()
        text = self.work(self.mac, self.one, "forget", "work/x")
        self.assertIn("files", text)
        self.assertNotEqual("", self.server("for-each-ref", "refs/work"))
        commit = re.search(r"--commit ([0-9a-f]{40})", text)[1]
        self.work(self.mac, self.one, "forget", "work/x", "--commit", "0" * 40, code=3)
        ravi, two = self.other("ravi", "ravi")
        self.assertIn("ann", self.work(ravi, two, "forget", "work/x", "--commit", commit, code=3))
        self.work(self.mac, self.one, "forget", "work/x", "--commit", commit)
        self.assertEqual("", self.server("for-each-ref", "refs/work"))
        self.clean("--apply")
        self.assertFalse(folder.exists())


class Worktrees(WithClones):
    def test_a_branch_begins_only_when_the_name_is_free(self):  # [WS-24]
        self.branch_with_a_commit()
        self.assertIn("--new", self.work(self.mac, self.one, "take", "work/y", "--words", "go", code=3))
        self.work(self.mac, self.one, "take", "work/x", "--new", code=3)
        env, two = self.other()
        self.work(env, two, "take", "work/x", "--new", code=3)
        self.server("update-ref", "-d", "refs/work/work/x")
        self.git(two, "update-ref", "-d", "refs/remotes/origin/work/x", env=env)
        self.assertIn("exists", self.work(env, two, "take", "work/x", "--new", "--confirm-first", code=3))
        self.work(self.mac, self.one, "take", "bad..name", "--new", code=3)

    def test_a_branch_without_a_note_needs_words(self):  # [WS-16]
        self.git(self.one, "switch", "-qc", "work/far", env=self.mac)
        self.git(self.one, "commit", "-q", "--allow-empty", "-m", "far", env=self.mac)
        self.git(self.one, "push", "-q", "origin", "work/far", env=self.mac)
        env, two = self.other()
        self.assertIn("ann", self.work(env, two, "take", "work/far", code=3))
        self.work(env, two, "take", "work/far", "--words", "go on", "--confirm-first")

    def test_the_worktree_that_has_the_branch_is_used(self):  # [WS-21]
        self.git(self.one, "worktree", "add", "-q", "-b", "work/hand", "../by-hand", env=self.mac)
        folder = self.one.parent / "by-hand"
        self.save(folder)
        self.assertEqual("worktree", next(iter(self.registry(self.mac).values()))["kind"])
        self.assertIn("by-hand", self.work(self.mac, self.one, "take", "work/hand", "--words", "go on"))
        self.assertFalse((self.one.parent / "app-hand").exists())
        self.save(self.one)
        self.assertEqual(1, len(self.registry(self.mac)))

    def test_a_copy_that_gets_a_branch_is_no_copy_any_more(self):  # [WS-21, WS-31]
        _, folder = self.copy(days=0)
        self.git(folder, "switch", "-qc", "good", env=self.mac)
        self.save(folder)
        self.clean("--apply")
        self.assertTrue(folder.exists())

    def test_an_existing_branch_comes_from_the_server_and_is_never_old(self):  # [WS-24]
        env, other = self.other()
        self.git(other, "switch", "-qc", "work/far", env=env)
        for text in ("one", "two"):
            (other / "far.txt").write_text(text, encoding="utf-8")
            self.commit(other, text, env)
            self.git(other, "push", "-q", "origin", "work/far", env=env)
            if text == "one":
                self.git(self.one, "fetch", "-q", env=self.mac)
                self.git(self.one, "branch", "-q", "work/far", "origin/work/far", env=self.mac)
        self.work(self.mac, self.one, "take", "work/far", "--words", "go", "--confirm-first")
        self.assertEqual("two", (self.one.parent / "app-far/far.txt").read_text(encoding="utf-8"))
        self.git(self.one, "branch", "-q", "work/split", "main", env=self.mac)
        folder = self.one.parent / "tmp"
        self.git(self.one, "worktree", "add", "-q", str(folder), "work/split", env=self.mac)
        (folder / "s.txt").write_text("mine", encoding="utf-8")
        self.commit(folder, "mine", self.mac)
        self.git(self.one, "worktree", "remove", str(folder), env=self.mac)
        self.git(other, "push", "-q", "origin", "work/far:work/split", env=env)
        self.assertIn("both", self.work(self.mac, self.one, "take", "work/split", "--words", "go", code=3))

    @unittest.skipIf(os.name == "nt", "needs a shell script")
    def test_a_failure_leaves_no_folder_and_no_record(self):  # [WS-25]
        hook = self.root / "team/app.git/hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self.work(self.mac, self.one, "take", "work/x", "--new", "--confirm-first", code=1)
        self.assertFalse((self.one.parent / "app-x").exists())
        self.assertEqual("main", self.git(self.one, "branch", "--format=%(refname:short)", env=self.mac))
        self.assertEqual("", self.git(self.one, "for-each-ref", "refs/work", env=self.mac))
        self.assertEqual({}, self.registry(self.mac))

    def test_a_copy_is_a_detached_worktree_that_is_only_recorded_here(self):  # [WS-22]
        key, folder = self.copy()
        self.assertEqual("", self.git(folder, "branch", "--show-current", env=self.mac))
        self.assertEqual("", self.server("for-each-ref", "refs/work"))
        self.assertRegex(self.clean("--apply"), "in use until")
        self.assertTrue(folder.exists())
        self.work(self.mac, self.one, "finish", key)
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_the_way_there_and_back(self):  # [WS-20, WS-26, case 2]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        env, two = self.other()
        self.work(env, two, "take", "work/x", "--words", "I am at the other machine")
        there = two.parent / "app-x"
        (there / "more.txt").write_text("x", encoding="utf-8")
        self.commit(there, "more", env)
        self.git(there, "push", "-q", "origin", "work/x", env=env)
        text = self.work(self.mac, self.one, "start")
        self.assertRegex(text, r"app-x, here, 1 file")
        self.assertRegex(text, r"the server has commits that are not here")
        self.assertIn("not here", self.work(self.mac, self.one, "take", "work/x", "--words", "back"))
        self.git(folder, "pull", "-q", "origin", "work/x", env=self.mac)
        self.assertNotIn("not here", self.work(self.mac, self.one, "start"))

    def test_a_branch_of_the_server_that_this_clone_does_not_follow(self):  # [WS-24]
        self.branch_with_a_commit("work/far")
        env = self.person("narrow", "ann")
        two = self.root / "places/narrow/app"
        two.parent.mkdir(parents=True)
        self.git(self.root, "clone", "-q", "--single-branch", str(self.root / "team/app.git"), str(two), env=env)
        self.assertIn("from the server", self.work(env, two, "take", "work/far", "--words", "go"))
        self.assertTrue((two.parent / "app-far/own.txt").exists())

    def test_a_rewritten_branch_is_not_called_newer(self):  # [WS-26]
        folder = self.branch_with_a_commit()
        env, two = self.other()
        self.git(two, "switch", "-q", "work/x", env=env)
        self.git(two, "commit", "-q", "--amend", "-m", "rewritten", env=env)
        self.git(two, "push", "-q", "--force", "origin", "work/x", env=env)
        text = self.work(self.mac, self.one, "start")
        self.assertIn("commits that are not here", text)
        self.assertNotIn("newer", text)
        self.git(folder, "fetch", "-q", env=self.mac)
        self.assertIn("both have commits", self.work(self.mac, self.one, "start"))

    def test_start_knows_before_a_fetch_that_both_have_commits(self):  # [WS-26]
        folder = self.branch_with_a_commit()
        env, two = self.other()
        self.git(two, "switch", "-q", "work/x", env=env)
        self.git(two, "commit", "-q", "--allow-empty", "-m", "there", env=env)
        self.git(two, "push", "-q", "origin", "work/x", env=env)
        self.assertNotIn("both have", self.work(self.mac, self.one, "start"))
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "here", env=self.mac)
        self.assertIn("both have", self.work(self.mac, self.one, "start"))

    def test_saved_files_come_back_as_they_were(self):  # [WS-28]
        folder = self.branch_with_a_commit()
        old = self.git(folder, "rev-parse", "HEAD", env=self.mac)
        self.git(folder, "commit", "-q", "--amend", "-m", "after the rebase", env=self.mac)
        (folder / "a.txt").write_text("later\n", encoding="utf-8")
        (folder / "notes").mkdir()
        (folder / "notes/n.txt").write_text("forced", encoding="utf-8")
        self.git(folder, "add", "-f", "notes/n.txt", env=self.mac)
        self.with_files(folder, "--state", "handed-over", "--words", "go on there")
        env, two = self.other()
        self.git(two, "branch", "-q", "work/x", "main", env=env)
        self.assertIn(old, self.work(env, two, "take", "work/x"))
        there = two.parent / "app-x"
        self.assertEqual("after the rebase", self.git(there, "log", "-1", "--format=%s", env=env))
        self.assertEqual("later\n", (there / "a.txt").read_text(encoding="utf-8"))
        self.assertEqual({"a.txt", "notes/n.txt"}, set(self.git(there, "diff", "--name-only", "HEAD", env=env).split()))

    def test_own_commits_are_not_moved_for_saved_files(self):  # [WS-28]
        self.copied()
        env, two = self.other(place="third")
        self.git(two, "switch", "-qc", "work/x", "--no-track", "main", env=env)
        self.git(two, "commit", "-q", "--allow-empty", "-m", "own", env=env)
        self.git(two, "switch", "-q", "main", env=env)
        self.assertIn("commits that", self.work(env, two, "take", "work/x", "--words", "go", code=3))
        self.assertFalse((two.parent / "app-x").exists())
        self.assertEqual("own", self.git(two, "log", "-1", "--format=%s", "work/x", env=env))

    def test_saved_files_and_a_folder_that_is_here(self):  # [WS-28]
        folder, env, two, command = self.copied()
        self.git(folder, "stash", "-q", "-u", env=self.mac)
        text = self.work(self.mac, self.one, "take", "work/x", "--words", "back")
        self.assertIn("git show", text)
        self.assertIn(self.files_of(), text)

    def copied(self):
        """A worktree with one commit and one loose file, both saved, and a second place that can get them."""
        folder = self.branch_with_a_commit()
        (folder / "wip.txt").write_text("wip", encoding="utf-8")
        self.with_files(folder)
        env, two = self.other()
        return folder, env, two, ("take", "work/x", "--words", "go")

    @unittest.skipIf(os.name == "nt", "needs a shell script")
    def test_a_failure_leaves_no_branch_on_the_unfinished_commit(self):  # [WS-25, WS-28]
        _, env, two, command = self.copied()
        hook = self.failing_hook(two)
        notes = self.server("for-each-ref", "refs/work")
        for before in ("", self.git(two, "rev-parse", "HEAD", env=env)):
            if before:
                self.git(two, "branch", "work/x", before, env=env)
            self.work(env, two, *command, code=1)
            self.assertEqual(before, self.git(two, "for-each-ref", "--format=%(objectname)", "refs/heads/work/x", env=env))
            self.assertFalse((two.parent / "app-x").exists())
        self.assertEqual(notes, self.server("for-each-ref", "refs/work"))
        hook.unlink()
        self.work(env, two, *command)
        self.assertEqual("own work", self.git(two, "log", "-1", "--format=%s", "work/x", env=env))
        self.assertEqual("wip.txt", self.git(two.parent / "app-x", "diff", "--cached", "--name-only", env=env))

    def test_a_commit_of_another_session_in_between_stays_on_its_branch(self):  # [WS-25]
        _, env, two, command = self.copied()
        self.git(two, "branch", "-q", "--no-track", "work/x", "origin/work/x~1", env=env)

        def another(*args, look=work.from_files):
            found = look(*args)
            commit = self.git(two, "commit-tree", "work/x^{tree}", "-p", "work/x", "-m", "of the other session", env=env)
            self.git(two, "update-ref", "refs/heads/work/x", commit, env=env)
            return found

        def later(main, *args):
            commit = self.git(two, "commit-tree", "work/x^{tree}", "-p", "work/x", "-m", "still later", env=env)
            self.git(two, "update-ref", "refs/heads/work/x", commit, env=env)
            raise RuntimeError("stopped")
        with mock.patch.object(work, "from_files", another):
            self.assertNotEqual(0, self.inside(env, two, *command)[0])
        self.assertEqual("of the other session", self.git(two, "log", "-1", "--format=%s", "work/x", env=env))
        self.git(two, "branch", "-f", "work/x", "origin/work/x~1", env=env)
        with mock.patch.object(work, "made", later):
            self.assertNotEqual(0, self.inside(env, two, *command)[0])
        self.assertEqual("still later", self.git(two, "log", "-1", "--format=%s", "work/x", env=env))
        self.assertFalse((two.parent / "app-x").exists())

    @unittest.skipIf(os.name == "nt", "needs a shell script")
    def test_files_that_git_calls_changed_in_a_fresh_checkout_come_back(self):  # [WS-28]
        (self.one / "m.txt").write_bytes(b"a\r\nb\r\n")
        self.commit(self.one, "with line ends", self.mac)
        (self.one / ".gitattributes").write_text("* text\n", encoding="utf-8")
        self.git(self.one, "add", ".gitattributes", env=self.mac)
        self.git(self.one, "commit", "-qm", "attributes", env=self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        _, env, two, command = self.copied()
        self.git(two, "config", "submodule.recurse", "true", env=env)
        hook = two / ".git/hooks/post-checkout"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho made > wip.txt\n", encoding="utf-8")
        hook.chmod(0o755)
        self.work(env, two, *command)
        self.assertEqual("wip", (two.parent / "app-x/wip.txt").read_text(encoding="utf-8"))

    def test_work_that_went_on_after_the_note_is_not_called_a_rebase(self):  # [WS-28]
        folder, env, two, command = self.copied()
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "later work of another session", env=self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        text = self.work(env, two, *command)
        self.assertIn("went on", text)
        self.assertNotIn("force", text)

    def test_bad_settings_leave_nothing(self):  # [WS-25]
        plans = self.clone("mac", self.mac, of="plans")
        (plans / ".agents").mkdir()
        (plans / ".agents/work-sessions.json").write_text('{"least_version": "99"}', encoding="utf-8")
        self.commit(plans, "settings", self.mac)
        self.work(self.mac, self.one, "take", "work/p", "--new", "--repo", plans, code=3)
        self.work(self.mac, self.one, "copy", "--purpose", "p", "--repo", plans, code=3)
        self.assertFalse((plans.parent / "plans-p").exists())
        self.assertEqual("", self.git(plans, "branch", "--list", "work/p", env=self.mac))
        self.assertEqual(1, len(self.git(plans, "worktree", "list", env=self.mac).splitlines()))

    def test_a_copy_says_that_it_lacks_loose_files(self):  # [WS-22]
        copy = ("copy", "--purpose", "review")
        self.assertNotIn("without a commit", self.work(self.mac, self.one, *copy))
        (self.one / "loose.txt").write_text("x", encoding="utf-8")
        self.assertIn("without a commit", self.work(self.mac, self.one, *copy))

    def test_a_branch_that_was_never_pushed_is_not_replaced_by_an_empty_one(self):  # [WS-24]
        self.new()
        self.work(self.mac, self.one, "place", "--name", "laptop")
        self.work(self.mac, self.one.parent / "app-x", "save")
        env, two = self.other()
        self.assertRegex(self.work(env, two, "take", "work/x", "--words", "go", code=3), "(?s)only.*laptop.*--state done")
        self.assertFalse((two.parent / "app-x").exists())
        self.work(env, two, "take", "work/x", "--new", "--words", "go", code=3)

    def test_a_worktree_that_was_deleted_by_hand(self):  # [WS-25]
        folder = self.new()
        shutil.rmtree(folder)
        text = self.work(self.mac, self.one, "take", "work/x", "--words", "go", code=3)
        self.assertIn("git worktree remove", text)
        self.assertNotIn("prune", text)
        self.assertFalse(folder.exists())
        self.git(self.one, "worktree", "remove", str(folder), env=self.mac)
        self.work(self.mac, self.one, "take", "work/x", "--words", "go")
        self.assertTrue(folder.exists())

    def test_a_failure_does_not_touch_the_folder_of_another_session(self):  # [WS-25]
        made = work.made

        def slow(main, folder, *args):
            if args[-1] == "fix/login":
                self.new("a", "feat/login")
                (self.one.parent / "app-login/loose.txt").write_text("x", encoding="utf-8")
            return made(main, folder, *args)
        self.save(self.one)
        with mock.patch.object(work, "made", slow):
            code, text = self.inside(self.mac, self.one, "take", "fix/login", "--new")
        self.assertEqual(3, code, text)
        self.assertTrue((self.one.parent / "app-login/loose.txt").exists())
        self.assertEqual("", self.git(self.one, "branch", "--list", "fix/login", env=self.mac))

    def test_a_failure_does_not_delete_the_branch_of_another_session(self):  # [WS-25]
        bring = work.bring

        def slow(*args):
            found = bring(*args)
            self.git(self.one, "branch", "work/x", env=self.mac)
            return found
        with mock.patch.object(work, "bring", slow):
            self.assertNotEqual(0, self.inside(self.mac, self.one, "take", "work/x", "--new", "--confirm-first")[0])
        self.assertIn("work/x", self.git(self.one, "branch", "--list", "work/x", env=self.mac))

    def test_the_same_branch_name_in_two_repositories(self):  # [case 9]
        plans = self.clone("mac", self.mac, of="plans")
        self.git(plans, "commit", "-q", "--allow-empty", "-m", "x", env=self.mac)
        self.new()
        self.work(self.mac, self.one, "take", "work/x", "--new", "--repo", plans, "--confirm-first")
        there = plans.parent / "plans-x"
        self.save(there, "--state", "paused", text="from there")
        self.assertIn("work/x: working", self.work(self.mac, self.one, "start"))
        self.assertIn("work/x: paused", self.work(self.mac, there, "start"))

    @unittest.skipIf(os.name == "nt", "needs a shell script")
    def test_a_hook_that_fails_leaves_nothing(self):  # [WS-25]
        self.failing_hook(self.one)
        self.work(self.mac, self.one, "take", "work/x", "--new", "--confirm-first", code=1)
        self.work(self.mac, self.one, "copy", "--purpose", "x", code=1)
        self.assertEqual("", self.git(self.one, "branch", "--list", "work/x", env=self.mac))
        self.assertEqual("", self.server("for-each-ref", "refs/work"))
        self.assertEqual(1, len(self.git(self.one, "worktree", "list", env=self.mac).splitlines()))

    def test_days_are_not_negative(self):  # [WS-22]
        self.work(self.mac, self.one, "copy", "--purpose", "x", "--days", "-1", code=3)

    @unittest.skipUnless(sys.platform == "darwin", "this file system may not be able to do it")
    def test_data_is_shared(self):  # [WS-23]
        self.settings(data=["data"])
        (self.one / "data").mkdir()
        (self.one / "data/big").write_bytes(b"x" * 100000)
        self.assertEqual(100000, (self.new() / "data/big").stat().st_size)

    def test_finish_is_only_for_copies(self):
        self.new()
        self.work(self.mac, self.one, "finish", next(iter(self.registry(self.mac))), code=3)

    def test_data_is_shared_or_named(self):  # [WS-23]
        (self.one / "data").mkdir()
        (self.one / "data/big.bin").write_bytes(b"x" * 100000)
        self.settings(data=["data"])
        out = self.work(self.mac, self.one, "take", "work/x", "--new", "--confirm-first")
        shared = self.one.parent / "app-x/data"
        self.assertRegex(out, r"The folder is .*app-x\n")
        if "without extra space" in out:
            self.assertEqual(100000, (shared / "big.bin").stat().st_size)
        else:
            self.assertIn(str(self.one / "data"), out)
            self.assertFalse(shared.exists())
        self.settings(data="data")
        self.assertIn("data", self.work(self.mac, self.one, "start", code=3))

    def test_no_worktree_in_the_inside_of_a_submodule(self):
        self.fill_plans()
        folder = self.with_submodule()
        self.work(self.mac, folder, "take", "work/s", "--new", "--repo", "sub", code=3)


class Review(WithClones):
    """Faults that a review found."""

    def held(self, name="loose.txt"):
        """Is there a name in this clone that leads to a commit with this file?"""
        return self.git(self.one, "log", "--all", "--format=%H", "-m", "--", name, env=self.mac)

    def test_saved_files_stay_when_the_notes_begin_again(self):  # [WS-42]
        for how in ("a new server", "forget"):
            with self.subTest(how):
                branch = f"work/{how.replace(' ', '-')}"
                folder = self.new(how, branch)
                name = f"{how}.txt"
                (folder / name).write_text("x", encoding="utf-8")
                self.with_files(folder)
                self.done(how)
                if how == "forget":
                    commit = re.search(r"--commit (\w+)", self.work(self.mac, self.one, "forget", branch))[1]
                    self.work(self.mac, self.one, "forget", branch, "--commit", commit)
                else:
                    self.server("update-ref", "-d", f"refs/work/{branch}")
                self.clean("--apply")
                self.assertFalse(folder.exists())
                text = self.work(self.mac, self.one, "take", branch, "--words", "again", "--confirm-first")
                self.assertNotEqual("", self.held(name))
                kept = re.search(r"refs/removed/work/\w+", text)[0]
                self.assertIn("done", self.git(self.one, "show", f"{kept}:state.json", env=self.mac))
                self.assertNotIn(name, self.server("log", "--all", "--format=", "--name-only", "-m"))

    def test_a_new_chain_of_another_clone_does_not_remove_the_old_one(self):  # [WS-42]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.with_files(folder)
        self.server("update-ref", "-d", "refs/work/work/x")
        env, two = self.other()
        self.work(env, two, "take", "work/x", "--words", "go", "--confirm-first")
        self.git(folder, "stash", "-q", "-u", env=self.mac)
        self.git(folder, "stash", "drop", "-q", env=self.mac)
        self.work(self.mac, self.one, "take", "work/x", "--words", "back")
        self.assertNotEqual("", self.held())

    def test_notes_that_the_server_does_not_have_are_named(self):  # [WS-19]
        self.save(self.new(), "--state", "paused")
        self.git(self.root, "init", "-q", "--bare", "new.git")
        self.git(self.one, "remote", "set-url", "origin", str(self.root / "new.git"), env=self.mac)
        self.assertRegex(self.work(self.mac, self.one, "start"), r"(?s)the server does not have.*work/x: paused")

    def test_the_first_save_does_not_take_the_branch_of_somebody_else(self):  # [WS-17]
        ravi, two = self.other("ravi", "ravi")
        self.git(two, "switch", "-qc", "ravi/a", env=ravi)
        self.git(two, "commit", "-q", "--allow-empty", "-m", "his", env=ravi)
        self.git(two, "push", "-q", "origin", "ravi/a", env=ravi)
        self.git(self.one, "fetch", "-q", env=self.mac)
        self.git(self.one, "switch", "-q", "ravi/a", env=self.mac)
        self.assertIn("ravi@", self.save(self.one, code=3))
        self.assertEqual("", self.server("for-each-ref", "refs/work"))
        self.save(two, env=ravi)
        self.server("update-ref", "-d", "refs/work/ravi/a")
        self.save(self.one, "--words", "I go on with this")

    def test_what_is_only_in_the_other_place_is_not_forgotten(self):  # [WS-47]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.work(self.mac, folder, "save", "--state", "handed-over", "--words", "go")
        env, two = self.other()
        self.assertIn("1 file", self.work(env, two, "take", "work/x"))
        self.assertIn("1 file", self.work(env, two, "show", "work/x"))

    def test_a_file_that_was_left_out_is_only_here_and_the_others_stay_saved(self):  # [WS-46, WS-47]
        folder = self.branch_with_a_commit()
        for name in ("big", "small"):
            (folder / name).write_text(name, encoding="utf-8")
        listed = re.search(r"--push (\w+)", self.work(self.mac, folder, "save", "--files", "--leave-out", "big"))[1]
        self.assertIn("only in this folder: 1 file", self.work(self.mac, folder, "save", "--files", "--leave-out", "big", "--push", listed))
        self.assertIn("only in this folder: 1 file", self.work(self.mac, folder, "save", "--state", "handed-over", "--words", "go"))
        env, two = self.other()
        self.work(env, two, "take", "work/x")
        self.assertEqual("small", (two.parent / "app-x/small").read_text(encoding="utf-8"))

    def test_a_commit_of_files_that_are_saved_is_said_to_be_only_here(self):  # [WS-47]
        folder = self.branch_with_a_commit()
        for name in "pq":
            (folder / name).write_text(name, encoding="utf-8")
        self.with_files(folder)
        self.git(folder, "add", "p", env=self.mac)
        self.git(folder, "commit", "-qm", "p", env=self.mac)
        self.assertIn("only in this folder: 1 commit", self.work(self.mac, folder, "save"))
        self.assertNotEqual("", self.files_of())

    def test_a_branch_that_was_pushed_to_another_address_comes_from_there(self):  # [WS-11, WS-24]
        self.git(self.root, "clone", "-q", "--bare", "team/app.git", "fork.git")
        env, two = self.other()
        for where, clone in ((self.mac, self.one), (env, two)):
            self.git(clone, "remote", "set-url", "--push", "origin", str(self.root / "fork.git"), env=where)
        folder = self.branch_with_a_commit()
        self.save(folder, "--state", "handed-over", "--words", "go")
        self.work(env, two, "take", "work/x")
        self.assertTrue((two.parent / "app-x/own.txt").exists())

    @unittest.skipIf(os.name == "nt", "Windows ends a program without a signal")
    def test_a_stopped_take_leaves_the_note_as_it_was(self):  # [WS-25, WS-53]
        self.save(self.branch_with_a_commit(), "--state", "handed-over", "--words", "go")
        before = self.server("for-each-ref", "refs/work")
        hook = self.root / "team/app.git/hooks/post-receive"
        hook.write_text(f"#!/bin/sh\ntest -e '{self.root}/met' && exit 0\ntouch '{self.root}/met'\nsleep 5\n", encoding="utf-8")
        hook.chmod(0o755)
        env, two = self.other()
        program = subprocess.Popen([sys.executable, str(PROGRAM), "take", "work/x"], cwd=two, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for _ in range(200):
            if (self.root / "met").exists():
                break
            time.sleep(0.05)
        program.terminate()
        program.communicate(timeout=30)
        self.assertNotEqual(0, program.returncode)
        self.assertEqual(before, self.server("for-each-ref", "refs/work"))
        self.assertFalse((two.parent / "app-x").exists())

    def test_the_first_note_on_the_work_of_another_person_needs_the_confirmation_too(self):  # [WS-4]
        self.save(self.branch_with_a_commit())
        ravi, two = self.other("ravi", "ravi")
        self.assertIn("no commit", self.work(ravi, two, "take", "work/x", "--words", "I go on", code=3))
        self.work(ravi, two, "take", "work/x", "--words", "I go on", "--confirm-first")

    def test_branches_without_a_note_of_an_address_with_capitals(self):  # [WS-1]
        env = {**self.mac, "GIT_AUTHOR_EMAIL": "Ann.B@Example.org"}
        self.git(self.one, "switch", "-qc", "work/caps", env=env)
        self.git(self.one, "commit", "-q", "--allow-empty", "-m", "x", env=env)
        self.assertIn("work/caps", self.work(env, self.one, "start"))

    def test_a_merged_branch_of_somebody_else_does_not_change_whose_branch_it_is(self):  # [WS-12]
        self.git(self.one, "switch", "-qc", "work/m", env=self.mac)
        self.git(self.one, "commit", "-q", "--allow-empty", "-m", "mine", env=self.mac)
        self.git(self.one, "switch", "-qc", "his", "main", env=self.mac)
        late = {**self.mac, "GIT_AUTHOR_EMAIL": "ravi@example.org", "GIT_COMMITTER_DATE": "2036-01-01T00:00:00Z"}
        self.git(self.one, "commit", "-q", "--allow-empty", "-m", "his", env=late)
        self.git(self.one, "switch", "-q", "work/m", env=self.mac)
        self.git(self.one, "merge", "-q", "--no-ff", "--no-edit", "his", env=self.mac)
        self.assertRegex(self.work(self.mac, self.one, "start"), r"without a note.*\n\s+work/m")

    def test_two_remotes_and_no_origin(self):  # [WS-11]
        self.git(self.one, "remote", "rename", "origin", "upstream", env=self.mac)
        self.git(self.one, "remote", "add", "another", str(self.root / "team/plans.git"), env=self.mac)
        folder = self.new()
        self.work(self.mac, folder, "check")
        self.save(folder)

    def test_a_note_needs_a_branch_that_exists(self):  # [WS-15]
        self.assertIn("work/typo", self.work(self.mac, self.one, "save", "--state", "done", "--branch", "work/typo", "--confirm-first", code=3))
        self.assertEqual("", self.server("for-each-ref", "refs/work"))

    def test_a_malformed_note_does_not_hide_the_others(self):  # [WS-19]
        self.save(self.new())
        for state in ('{"format": 2, "state": "paused", "place": {"id": "a", "label": "b"}}',
                      '{"format": 2, "state": "paused", "place": {"id": "a", "label": "b"}, "since": "2026", "files": "--output=x"}'):
            blobs = [subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.one, input=text.encode(), env=self.mac,
                                    capture_output=True, check=True).stdout.decode().strip() for text in ("text", state)]
            tree = subprocess.run(["git", "mktree"], cwd=self.one, input=f"100644 blob {blobs[0]}\tnote.md\n100644 blob {blobs[1]}\tstate.json\n".encode(),
                                  env=self.mac, capture_output=True, check=True).stdout.decode().strip()
            commit = self.git(self.one, "commit-tree", tree, "-m", "x", env=self.mac)
            self.git(self.one, "push", "-q", "-f", "origin", f"{commit}:refs/work/a", env=self.mac)
            text = self.work(self.mac, self.one, "start", code=1)
            self.assertIn("damaged", text)
            self.assertIn("work/x: working", text)

    def test_a_name_that_was_done_is_used_again(self):  # [WS-24]
        folder = self.new()
        self.done()
        self.git(self.one, "worktree", "remove", str(folder), env=self.mac)
        self.git(self.one, "branch", "-D", "work/x", env=self.mac)
        self.assertIn("forget work/x", self.work(self.mac, self.one, "take", "work/x", "--new", code=3))
        self.assertIn("forget work/x", self.work(self.mac, self.one, "take", "work/x", "--words", "again", code=3))

    def test_a_series_of_commits_that_is_not_finished_stays(self):  # [WS-32]
        folder = self.new()
        self.git(self.one, "switch", "-qc", "series", env=self.mac)
        for text in ("one", "two"):
            (self.one / "a.txt").write_text(text, encoding="utf-8")
            self.commit(self.one, text, self.mac)
        (folder / "a.txt").write_text("mine", encoding="utf-8")
        self.commit(folder, "mine", self.mac)
        subprocess.run(["git", "cherry-pick", "main..series"], cwd=folder, env=self.mac, capture_output=True)
        self.commit(folder, "solved", self.mac)
        self.done()
        self.assertIn("not finished", self.clean("--apply"))

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "this account may read everything")
    def test_a_folder_that_cannot_be_read_can_have_a_link(self):  # [WS-32]
        folder, other = self.new(), self.new("b", "work/y")
        (folder / "node_modules").mkdir()
        (folder / "node_modules/f").write_text("x", encoding="utf-8")
        closed = other / "node_modules/closed"
        closed.mkdir(parents=True)
        (closed / "link").symlink_to(folder / "node_modules/f")
        closed.chmod(0)
        try:
            self.done()
            self.assertRegex(self.clean("--apply"), "app-x: stays.*closed")
        finally:
            closed.chmod(0o755)

    @unittest.skipIf(os.name == "nt", "needs a shell script")
    def test_a_branch_from_the_server_goes_when_its_settings_cannot_be_written(self):  # [WS-25]
        self.branch_with_a_commit("work/far")
        env, two = self.other()
        (two / ".git/config.lock").write_text("", encoding="utf-8")
        self.work(env, two, "take", "work/far", "--words", "go", code=1)
        self.assertEqual("", self.git(two, "branch", "--list", "work/far", env=env))

    def test_a_save_that_is_refused_leaves_no_record(self):  # [WS-25]
        self.save(self.one)
        self.git(self.one, "worktree", "add", "-q", "-b", "work/hand", "../by-hand", env=self.mac)
        folder = self.one.parent / "by-hand"
        with mock.patch.object(work.Notes, "write", side_effect=work.Refused("no")):
            self.assertEqual(3, self.inside(self.mac, folder, "save", self.note())[0])
        self.assertEqual({}, self.registry(self.mac))

    def test_signatures_in_the_log_change_nothing(self):  # [WS-32]
        with mock.patch.dict(os.environ, {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "log.showSignature", "GIT_CONFIG_VALUE_0": "true"}):
            self.assertEqual("false", work.output("config", "log.showSignature", at=self.one))


class SecondReview(WithClones):
    """Faults that a second review found."""

    def test_a_submodule_that_is_not_in_use_yet_keeps_its_new_commit(self):  # [WS-43]
        folder, sub = self.outer()
        (sub / "p.txt").write_text("new", encoding="utf-8")
        self.commit(sub, "new", self.mac)
        self.git(sub, "push", "-q", "origin", "inner", env=self.mac)
        new = self.git(sub, "rev-parse", "HEAD", env=self.mac)
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.push_files(folder)
        env, two = self.other()
        self.work(env, two, "take", "work/x", "--words", "go")
        there = two.parent / "app-x"
        (there / "more.txt").write_text("x", encoding="utf-8")
        text, _ = self.push_files(there, env=env)
        self.assertRegex(text, r"M\s+sub")
        self.assertEqual(new, self.server("rev-parse", f"{self.files_of()}:sub"))

    def test_a_new_submodule_that_is_not_in_use_yet_is_saved_again(self):  # [WS-43]
        self.fill_plans()
        folder = self.branch_with_a_commit()
        self.git(folder, "submodule", "add", "-q", str(self.root / "team/plans.git"), "sub", env=self.mac)
        self.push_files(folder)
        env, two = self.other()
        self.work(env, two, "take", "work/x", "--words", "go")
        (two.parent / "app-x/more.txt").write_text("x", encoding="utf-8")
        self.push_files(two.parent / "app-x", env=env)
        self.assertIn("commit", self.server("ls-tree", self.files_of(), "sub"))

    def test_another_person_in_the_same_clone(self):  # [WS-17]
        self.save(self.branch_with_a_commit(), "--state", "paused", text="of Ann")
        env = {**self.mac, "GIT_AUTHOR_EMAIL": "ravi@example.org"}
        folder = self.one.parent / "app-x"
        self.assertIn("ann@", self.save(folder, env=env, code=3))
        self.assertEqual("of Ann", self.server("show", "refs/work/work/x:note.md"))
        self.work(env, folder, "take", "work/x", "--words", "I go on", "--confirm-first")
        self.save(folder, env=env)

    def test_a_clone_of_one_branch_only(self):  # [WS-12, WS-17, WS-24]
        folder = self.branch_with_a_commit()
        self.server("update-ref", "-d", "refs/work/work/x")
        (self.one / "later.txt").write_text("x", encoding="utf-8")
        self.commit(self.one, "later on main", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        ravi = self.person("ravi", "ravi")
        two = self.root / "places/ravi/app"
        two.parent.mkdir(parents=True)
        self.git(self.root, "clone", "-q", "--depth", "1", "-b", "work/x", (self.root / "team/app.git").as_uri(), str(two), env=ravi)
        self.assertIn("ann@", self.save(two, env=ravi, code=3))
        self.assertIn("main branch", self.work(ravi, two, "start"))
        self.work(ravi, two, "take", "work/y", "--new", "--confirm-first")
        self.assertTrue((two.parent / "app-y/later.txt").exists())
        self.assertFalse((two.parent / "app-y/own.txt").exists())
        self.assertTrue(folder.exists())

    def test_the_name_of_a_file_that_is_left_out_is_not_published(self):  # [WS-46]
        folder = self.branch_with_a_commit()
        for name in ("secret-name", "other"):
            (folder / name).write_text("x", encoding="utf-8")
        self.push_files(folder, "--leave-out", "secret-name")
        self.save(folder)
        self.assertNotIn("secret-name", self.server("log", "-p", "-m", "refs/work/work/x"))
        self.assertNotEqual("", self.files_of())

    def test_a_folder_name_with_a_slash_is_left_out_and_the_others_stay_saved(self):  # [WS-46, WS-47]
        folder = self.branch_with_a_commit()
        (folder / "private").mkdir()
        for name in ("private/a", "other"):
            (folder / name).write_text("x", encoding="utf-8")
        self.git(folder, "add", ".", env=self.mac)
        self.push_files(folder, "--leave-out", "private/")
        self.assertIn("1 file", self.save(folder))
        self.assertNotEqual("", self.files_of())

    def test_saved_files_that_this_folder_does_not_have_are_not_dropped_in_silence(self):  # [WS-49]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.push_files(folder, "--state", "handed-over", "--words", "go")
        files = self.files_of()
        (folder / "loose.txt").unlink()
        self.work(self.mac, folder, "take", "work/x")
        self.assertEqual(files, self.files_of())
        self.assertIn(files, self.save(folder))
        self.assertEqual("", self.files_of())

    def test_taking_a_branch_in_its_own_folder_keeps_what_is_only_there(self):  # [WS-47]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.work(self.mac, folder, "save", "--state", "paused")
        self.work(self.mac, folder, "take", "work/x", "--words", "continue")
        env, two = self.other()
        self.assertIn("only there: 1 file", self.work(env, two, "start"))

    def test_all_worktrees_that_are_done_go_at_once(self):  # [WS-33]
        folders = [self.new("a", f"work/{name}") for name in "xyz"]
        self.done()
        self.clean("--apply")
        self.assertEqual([False] * 3, [one.exists() for one in folders])

    def test_files_that_a_submodule_saved_itself_let_the_outer_one_go_on(self):  # [WS-43]
        folder, sub = self.outer()
        (sub / "loose.txt").write_text("x", encoding="utf-8")
        self.assertIn("submodule sub", self.work(self.mac, folder, "save", "--files", code=3))
        self.push_files(sub)
        self.push_files(folder)
        self.done()
        self.server("update-ref", "-d", "refs/work/inner", of="plans")
        self.assertIn("submodule sub", self.clean("--apply"))
        self.assertTrue(folder.exists())

    def test_a_commit_of_a_submodule_that_is_only_here_is_said(self):  # [WS-47]
        folder, sub = self.outer()
        (sub / "p.txt").write_text("new", encoding="utf-8")
        self.commit(sub, "new", self.mac)
        self.git(folder, "add", "sub", env=self.mac)
        self.git(folder, "commit", "-qm", "sub", env=self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        self.assertIn("only in this folder: 1 commit", self.save(folder))

    def test_a_branch_that_another_session_moved_first_stays_there(self):  # [WS-25]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.push_files(folder)
        env, two = self.other()
        self.git(two, "branch", "-q", "--no-track", "work/x", "origin/work/x~1", env=env)

        def another(*args, look=work.from_files):
            found = look(*args)
            self.git(two, "update-ref", "refs/heads/work/x", "origin/work/x", env=env)
            return found
        with mock.patch.object(work, "from_files", another):
            self.assertNotEqual(0, self.inside(env, two, "take", "work/x", "--words", "go")[0])
        self.assertEqual("own work", self.git(two, "log", "-1", "--format=%s", "work/x", env=env))

    @unittest.skipIf(os.name == "nt", "Windows ends a program without a signal")
    def test_a_second_signal_does_not_stop_the_way_back(self):  # [WS-53]
        self.save(self.branch_with_a_commit(), "--state", "paused")
        before = self.server("for-each-ref", "refs/work")
        hook = self.root / "team/app.git/hooks/post-receive"
        hook.write_text(f"#!/bin/sh\ntest -e '{self.root}/met' || {{ touch '{self.root}/met'; sleep 5; }}\n", encoding="utf-8")
        slow = hook.with_name("pre-receive")
        slow.write_text(f"#!/bin/sh\ntest ! -e '{self.root}/met' || sleep 2\n", encoding="utf-8")
        for one in (hook, slow):
            one.chmod(0o755)
        env, two = self.other()
        program = subprocess.Popen([sys.executable, str(PROGRAM), "take", "work/x", "--words", "go"], cwd=two, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT)
        for _ in range(200):
            if (self.root / "met").exists():
                break
            time.sleep(0.05)
        for _ in range(4):
            program.terminate()
            time.sleep(0.2)
        program.communicate(timeout=30)
        self.assertEqual(before, self.server("for-each-ref", "refs/work"))
        self.assertFalse((two.parent / "app-x").exists())

    def test_the_history_of_a_submodule_that_is_not_in_use_is_named(self):  # [WS-43]
        folder, _ = self.outer()
        self.git(folder, "submodule", "deinit", "-q", "sub", env=self.mac)
        self.assertRegex(self.work(self.mac, folder, "save", "--files"), "not in use.*sub")

    def test_files_in_the_folder_of_a_submodule_that_is_not_in_use(self):  # [WS-43]
        folder, _ = self.outer()
        self.git(folder, "submodule", "deinit", "-q", "sub", env=self.mac)
        self.work(self.mac, folder, "save", "--files")
        (folder / "sub").mkdir(exist_ok=True)
        (folder / "sub/stray.txt").write_text("x", encoding="utf-8")
        self.assertIn("sub", self.work(self.mac, folder, "save", "--files", code=3))

    def test_a_note_in_the_middle_of_a_rebase(self):  # [WS-15, WS-40]
        folder = self.branch_with_a_commit()
        (folder / "a.txt").write_text("mine", encoding="utf-8")
        self.commit(folder, "mine", self.mac)
        (self.one / "a.txt").write_text("other", encoding="utf-8")
        self.commit(self.one, "other", self.mac)
        subprocess.run(["git", "rebase", "main"], cwd=folder, env=self.mac, capture_output=True)
        self.assertIn("work/x is paused", self.save(folder, "--state", "paused"))
        self.assertIn("only in this folder", self.save(folder))
        self.assertIn("not finished", self.work(self.mac, folder, "save", "--files", code=3))

    def test_a_new_commit_of_a_submodule_that_a_setting_hides_is_only_here(self):  # [WS-47]
        folder, sub = self.outer()
        self.git(sub, "commit", "-q", "--allow-empty", "-m", "new", env=self.mac)
        self.git(sub, "push", "-q", "origin", "inner", env=self.mac)
        self.git(folder, "config", "diff.ignoreSubmodules", "all", env=self.mac)
        self.assertIn("only in this folder: 1 file", self.save(folder))

    def test_a_changed_file_that_a_mark_hides_is_only_here(self):  # [WS-47]
        folder = self.branch_with_a_commit()
        self.git(folder, "update-index", "--skip-worktree", "a.txt", env=self.mac)
        (folder / "a.txt").write_text("hidden", encoding="utf-8")
        self.assertIn("only in this folder: 1 file", self.save(folder))

    def test_an_older_copy_of_a_branch_at_the_push_address(self):  # [WS-24]
        folder = self.branch_with_a_commit()
        self.git(self.root, "clone", "-q", "--bare", "team/app.git", "fork.git")
        (folder / "new.txt").write_text("x", encoding="utf-8")
        self.commit(folder, "new", self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        env, two = self.other()
        self.git(two, "remote", "set-url", "--push", "origin", str(self.root / "fork.git"), env=env)
        self.work(env, two, "take", "work/x", "--words", "go", "--confirm-first")
        self.assertTrue((two.parent / "app-x/new.txt").exists())

    def test_a_refused_new_branch_moves_nothing(self):  # [WS-25]
        folder = self.branch_with_a_commit("work/far")
        self.server("update-ref", "-d", "refs/work/work/far")
        env, two = self.other()
        self.git(two, "branch", "-q", "--no-track", "work/far", "main", env=env)
        self.assertIn("exists", self.work(env, two, "take", "work/far", "--new", "--confirm-first", code=3))
        self.assertEqual(self.git(two, "rev-parse", "main", env=env), self.git(two, "rev-parse", "work/far", env=env))
        self.assertTrue(folder.exists())


class ThirdReview(WithClones):
    """Faults that a third review found."""

    def test_saved_commits_stay_named_until_a_branch_of_the_server_has_them(self):  # [WS-49]
        folder = self.branch_with_a_commit()
        (folder / "c1.txt").write_text("x", encoding="utf-8")
        self.commit(folder, "c1", self.mac)
        self.push_files(folder)
        files = self.files_of()
        self.work(self.mac, folder, "save", "--state", "handed-over", "--words", "go")
        self.assertEqual(files, self.files_of())
        env, two = self.other()
        self.work(env, two, "take", "work/x")
        self.assertTrue((two.parent / "app-x/c1.txt").exists())
        self.git(two.parent / "app-x", "push", "-q", "origin", "work/x", env=env)
        self.assertNotIn(files, self.save(two.parent / "app-x", env=env))
        self.assertEqual("", self.files_of())

    def test_a_save_without_a_folder_keeps_the_files(self):  # [WS-49]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.push_files(folder)
        files = self.files_of()
        self.git(folder, "stash", "-q", "-u", env=self.mac)
        self.git(folder, "switch", "-q", "--detach", env=self.mac)
        self.work(self.mac, self.one, "save", "--branch", "work/x", "--state", "handed-over", "--words", "go")
        self.assertEqual(files, self.files_of())

    def rebasing(self):
        folder = self.branch_with_a_commit()
        (folder / "a.txt").write_text("mine", encoding="utf-8")
        self.commit(folder, "mine", self.mac)
        (self.one / "a.txt").write_text("other", encoding="utf-8")
        self.commit(self.one, "other", self.mac)
        subprocess.run(["git", "rebase", "main"], cwd=folder, env=self.mac, capture_output=True)
        return folder

    def test_a_branch_in_the_middle_of_a_rebase_can_be_taken_again(self):  # [WS-21]
        folder = self.rebasing()
        self.work(self.mac, folder, "save", "--state", "paused")
        self.assertRegex(self.work(self.mac, self.one, "start"), "app-x, here.*not finished")
        self.assertIn("app-x", self.work(self.mac, self.one, "take", "work/x", "--words", "continue"))
        self.assertTrue((folder / ".git").exists())

    def test_files_are_not_saved_in_the_middle_of_a_merge(self):  # [WS-40]
        folder = self.branch_with_a_commit()
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "more", env=self.mac)
        self.git(self.one, "commit", "-q", "--allow-empty", "-m", "other", env=self.mac)
        self.git(folder, "merge", "-q", "--no-commit", "main", env=self.mac)
        self.assertIn("not finished", self.work(self.mac, folder, "save", "--files", code=3))

    def test_a_submodule_that_was_removed_does_not_stop_the_save_of_files(self):  # [WS-43]
        folder, _ = self.outer()
        self.git(folder, "rm", "-q", "-f", "sub", env=self.mac)
        self.git(folder, "commit", "-qm", "no sub", env=self.mac)
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        text, _ = self.push_files(folder)
        self.assertRegex(text, "not in use.*sub")

    def test_work_that_landed_is_done_from_a_clone_that_never_had_it(self):  # [WS-14]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.save(folder, "--state", "paused")
        self.server("branch", "-D", "work/x")
        env, two = self.other()
        done = ("save", "--state", "done", "--branch", "work/x")
        self.work(env, two, *done, code=3)
        self.work(env, two, *done, "--words", "it has landed")
        self.assertIn("State", self.work(env, two, "show", "work/x"))
        self.assertIn("1 file", self.work(env, two, "show", "work/x"))

    def test_the_files_that_differ_are_named(self):  # [WS-28]
        folder = self.branch_with_a_commit()
        for name in ("same.txt", "newer.txt", "gone.txt"):
            (folder / name).write_text("x", encoding="utf-8")
        self.push_files(folder)
        (folder / "newer.txt").write_text("y", encoding="utf-8")
        (folder / "gone.txt").unlink()
        text = self.work(self.mac, folder, "take", "work/x", "--words", "go")
        self.assertRegex(text, "gone.txt, newer.txt")
        self.assertNotIn("same.txt", text)
        self.assertNotIn("git diff", text)

    def test_done_does_not_ask_for_a_push(self):  # [WS-47]
        folder = self.branch_with_a_commit()
        self.server("branch", "-D", "work/x")
        text = self.work(self.mac, folder, "save", "--state", "done")
        self.assertIn("1 commit", text)
        self.assertNotIn("Commit and push", text)

    def test_a_submodule_at_a_tag_is_no_work_that_is_only_here(self):  # [WS-47]
        folder, sub = self.outer()
        self.git(sub, "switch", "-q", "--detach", env=self.mac)
        self.git(sub, "commit", "-q", "--allow-empty", "-m", "v1", env=self.mac)
        self.git(sub, "tag", "v1", env=self.mac)
        self.git(sub, "push", "-q", "origin", "v1", env=self.mac)
        self.git(folder, "add", "sub", env=self.mac)
        self.git(folder, "commit", "-qm", "v1", env=self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        self.assertNotIn("only in this folder", self.save(folder))

    def test_a_repository_in_the_index_without_gitmodules(self):  # [WS-43]
        folder = self.branch_with_a_commit()
        self.git(folder, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},lib", env=self.mac)
        self.git(folder, "commit", "-qm", "lib", env=self.mac)
        self.assertIn(".gitmodules", self.work(self.mac, folder, "save", "--files", code=3))

    def test_a_branch_that_the_server_does_not_have_any_more_is_said(self):  # [WS-26, WS-28]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("v1", encoding="utf-8")
        self.push_files(folder)
        (folder / "loose.txt").write_text("v2", encoding="utf-8")
        self.commit(folder, "v2", self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        self.server("update-ref", "refs/pull/1/head", "refs/heads/work/x")
        self.server("branch", "-D", "work/x")
        self.git(folder, "fetch", "-q", "--prune", env=self.mac)
        self.assertIn("only in this folder: 1 commit", self.save(folder, "--state", "paused"))
        env, two = self.other()
        self.assertIn("server has no branch", self.work(env, two, "start"))
        text = self.work(env, two, "take", "work/x", "--words", "more work")
        self.assertIn("server has no branch", text)
        self.assertIn("1 commit", text)

    def test_the_commits_that_wait_in_a_rebase_are_only_here(self):  # [WS-47, WS-48]
        folder = self.rebasing()
        text = self.work(self.mac, folder, "save", "--state", "paused")
        self.assertRegex(text, r"only in this folder: 1 file and 3 commits")
        self.assertIn("not finished", text)

    def test_saved_files_stay_named_in_a_rebase(self):  # [WS-49]
        folder = self.branch_with_a_commit()
        (folder / "a.txt").write_text("mine", encoding="utf-8")
        self.commit(folder, "mine", self.mac)
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.push_files(folder)
        (folder / "loose.txt").unlink()
        (self.one / "a.txt").write_text("other", encoding="utf-8")
        self.commit(self.one, "other", self.mac)
        subprocess.run(["git", "rebase", "main"], cwd=folder, env=self.mac, capture_output=True)
        self.save(folder)
        self.assertNotEqual("", self.files_of())

    def test_an_older_version_that_the_branch_has_replaced_is_not_named(self):  # [WS-49]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("v1", encoding="utf-8")
        self.push_files(folder)
        (folder / "loose.txt").write_text("v2", encoding="utf-8")
        self.commit(folder, "v2", self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        (folder / "loose.txt").write_text("v3", encoding="utf-8")
        self.assertIn("only in this folder: 1 file", self.save(folder))
        self.assertEqual("", self.files_of())
        env, two = self.other()
        self.work(env, two, "take", "work/x", "--words", "go")
        self.assertEqual("v2", (two.parent / "app-x/loose.txt").read_text(encoding="utf-8"))

    def test_commits_of_a_branch_without_a_folder_are_only_here(self):  # [WS-47]
        folder = self.branch_with_a_commit()
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "not pushed", env=self.mac)
        self.git(folder, "switch", "-q", "--detach", env=self.mac)
        self.assertRegex(self.work(self.mac, self.one, "save", "--branch", "work/x", "--state", "paused"), "only in this clone: 1 commit")
        env, two = self.other()
        self.assertIn("1 commit", self.work(env, two, "start"))

    def test_saved_files_and_two_remotes_without_origin(self):  # [WS-11]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.push_files(folder)
        env, two = self.other()
        self.git(two, "remote", "rename", "origin", "upstream", env=env)
        self.git(two, "remote", "add", "another", str(self.root / "team/plans.git"), env=env)
        self.work(env, two, "take", "work/x", "--words", "go")
        self.work(env, two.parent / "app-x", "check")

    def test_files_that_were_committed_here_stay_named_until_they_are_pushed(self):  # [WS-49]
        folder = self.branch_with_a_commit()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.push_files(folder)
        self.commit(folder, "loose", self.mac)
        self.save(folder)
        self.assertNotEqual("", self.files_of())
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        self.save(folder)
        self.assertEqual("", self.files_of())

    def test_a_renamed_branch_has_its_commits_only_here(self):  # [WS-47]
        folder = self.branch_with_a_commit()
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "not pushed", env=self.mac)
        self.push_files(folder)
        self.git(folder, "branch", "-m", "work/new", env=self.mac)
        self.assertIn("only in this folder: 1 commit", self.save(folder))
        self.save(folder, "--state", "done", "--branch", "work/x")
        self.assertRegex(self.work(self.mac, folder, "show", "work/x"), "work/x: done")



class FourthReview(WithClones):
    """Faults that a user met while following the instructions."""

    def shallow(self):
        """A pushed branch with a submodule at an older commit, from a clone with one commit only."""
        self.fill_plans()
        url = (self.root / "team/plans.git").as_uri()
        self.git(self.one, "submodule", "add", "-q", url, "sub", env=self.mac)
        self.commit(self.one, "sub", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        for text in ("two", "three"):
            self.git(self.root / "places/filler/plans", "commit", "-q", "--allow-empty", "-m", text, env=self.mac)
        self.git(self.root / "places/filler/plans", "push", "-q", "origin", "HEAD:main", env=self.mac)
        folder = self.branch_with_a_commit()
        self.git(folder, "submodule", "update", "-q", "--init", "--depth", "1", env=self.mac)
        self.assertEqual("true", self.git(folder / "sub", "rev-parse", "--is-shallow-repository", env=self.mac).strip())
        return folder, folder / "sub"

    def test_a_commit_that_the_server_of_a_shallow_submodule_has(self):  # [WS-43, WS-47]
        folder, _ = self.shallow()
        self.assertNotIn("only in this folder", self.save(folder))
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.push_files(folder)
        (folder / "loose.txt").unlink()
        self.save(folder, "--state", "done")
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_an_own_commit_in_a_shallow_submodule(self):  # [WS-43, WS-47]
        folder, sub = self.shallow()
        self.git(sub, "commit", "-q", "--allow-empty", "-m", "mine", env=self.mac)
        self.assertIn("only in this folder", self.save(folder))
        self.assertRegex(self.work(self.mac, folder, "save", "--files", code=3), "sub.*git fetch --unshallow")
        self.save(folder, "--state", "done")
        self.clean("--apply")
        self.assertTrue(folder.exists())

    def went_on(self):
        """Files saved with a note, and after that two newer versions of one of them in commits. The server has the first."""
        folder = self.branch_with_a_commit()
        (folder / "n.txt").write_text("v1", encoding="utf-8")
        (folder / "scratch.txt").write_text("s", encoding="utf-8")
        self.push_files(folder)
        for text in ("v2", "v3"):
            (folder / "n.txt").write_text(text, encoding="utf-8")
            self.git(folder, "add", "n.txt", env=self.mac)
            self.git(folder, "commit", "-qm", text, env=self.mac)
            if text == "v2":
                self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        self.save(folder)
        self.assertNotEqual("", self.files_of())
        return folder

    def test_a_new_folder_starts_at_the_newer_branch_of_the_server(self):  # [WS-28]
        self.went_on()
        env, two = self.other()
        text = self.work(env, two, "take", "work/x", "--words", "go")
        there = two.parent / "app-x"
        self.assertEqual("v2", (there / "n.txt").read_text(encoding="utf-8"))
        self.assertEqual("A  scratch.txt", self.git(there, "status", "--porcelain", env=env).strip())
        self.assertRegex(text, r"changed there too.*: n\.txt\.")
        self.assertRegex(text, r"git show \w+:<path>")
        self.assertEqual("", self.git(there, "rev-list", "HEAD...origin/work/x", env=env).strip())

    def test_a_local_branch_that_is_like_the_newer_one_of_the_server(self):  # [WS-28]
        self.went_on()
        env, two = self.other()
        self.git(two, "branch", "-q", "work/x", "origin/work/x", env=env)
        self.work(env, two, "take", "work/x", "--words", "go")
        self.assertEqual("v2", (two.parent / "app-x/n.txt").read_text(encoding="utf-8"))

    def test_a_deleted_file_that_was_saved_is_deleted_on_the_newer_branch_too(self):  # [WS-28]
        folder = self.branch_with_a_commit()
        (folder / "own.txt").unlink()
        self.push_files(folder)
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "more", env=self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        env, two = self.other()
        self.work(env, two, "take", "work/x", "--words", "go")
        there = two.parent / "app-x"
        self.assertEqual("D  own.txt", self.git(there, "status", "--porcelain", env=env).strip())
        self.assertEqual("more", self.git(there, "log", "-1", "--format=%s", env=env).strip())

    def test_a_saved_file_where_the_newer_branch_has_a_folder(self):  # [WS-28]
        folder = self.branch_with_a_commit()
        (folder / "docs").write_text("mine", encoding="utf-8")
        self.push_files(folder)
        (folder / "docs").unlink()
        (folder / "docs").mkdir()
        (folder / "docs/r.txt").write_text("r", encoding="utf-8")
        self.commit(folder, "docs", self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        env, two = self.other()
        text = self.work(env, two, "take", "work/x", "--words", "go")
        self.assertRegex(text, "changed there too.*: docs[.]")
        self.assertEqual("", self.git(two.parent / "app-x", "status", "--porcelain", env=env))

    def test_the_push_that_replaces_a_rewritten_branch(self):  # [WS-28]
        folder = self.branch_with_a_commit()
        there = self.git(folder, "rev-parse", "HEAD", env=self.mac)
        self.git(folder, "commit", "-q", "--amend", "-m", "better", env=self.mac)
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        self.push_files(folder)
        env, two = self.other()
        text = self.work(env, two, "take", "work/x", "--words", "go")
        self.assertIn(f"--force-with-lease=refs/heads/work/x:{there}", text)
        self.assertEqual("better", self.git(two.parent / "app-x", "log", "-1", "--format=%s", env=env))

    def test_a_failed_take_leaves_a_local_branch_where_it_was(self):  # [WS-25]
        self.went_on()
        env, two = self.other()
        self.git(two, "branch", "-q", "work/x", "origin/work/x~1", env=env)
        before = self.git(two, "rev-parse", "work/x", env=env)
        self.failing_hook(two)
        self.work(env, two, "take", "work/x", "--words", "go", code=1)
        self.assertEqual(before, self.git(two, "rev-parse", "work/x", env=env))


class Cleaning(WithClones):
    def test_a_finished_worktree_goes_only_with_apply_and_its_branch_stays(self):  # [WS-31, WS-33, WS-34]
        folder = self.new()
        (folder / "node_modules").mkdir()
        (folder / "node_modules/x.js").write_text("x", encoding="utf-8")
        self.assertRegex(self.clean("--apply"), r"app-x.*working")
        self.done()
        self.assertRegex(self.clean(), r"can go")
        self.assertTrue(folder.exists())
        self.clean("--apply")
        self.assertFalse(folder.exists())
        self.assertIn("work/x", self.git(self.one, "branch", env=self.mac))

    def test_what_exists_only_there_stays(self):  # [WS-32]
        def write(name, text="x"):
            def harm(folder):
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text(text, encoding="utf-8")
            return harm

        def git(*args):
            return lambda folder: self.git(folder, *args, env=self.mac)

        def both(*steps):
            return lambda folder: [step(folder) for step in steps]

        def nested(folder):
            write("node_modules/inner/f.txt")(folder)
            self.git(folder / "node_modules/inner", "init", "-q", env=self.mac)

        def tracked_build(folder):
            write("build/keep.txt")(folder)
            write(".gitignore", "build/.env\n")(folder)
            self.commit(folder, "build", self.mac)
            write("build/.env", "secret")(folder)

        def merge(folder):
            write("m.txt", "1")(folder)
            self.commit(folder, "m", self.mac)
            self.git(folder, "merge", "-q", "--no-ff", "--no-commit", "-s", "ours", self.git(folder, "commit-tree", "HEAD^{tree}", "-m", "o", env=self.mac),
                     "--allow-unrelated-histories", env=self.mac)

        cases = {
            "file": write("new.txt"),
            "changed": write("a.txt", "two"),
            "staged": both(write("a.txt", "two"), git("add", "a.txt"), write("a.txt", "one\n")),
            "ignored": write("notes/n.md"),
            "locked": lambda f: self.git(self.one, "worktree", "lock", str(f), env=self.mac),
            "broken": lambda f: ((f / ".git").unlink(), write(".git", "gitdir: /nowhere")(f)),  # Windows hides .git, and does not write to it then
            "assume": both(git("update-index", "--assume-unchanged", "a.txt"), write("a.txt", "two")),
            "skip": both(git("update-index", "--skip-worktree", "a.txt"), write("a.txt", "two")),
            "nested": nested,
            "tracked": tracked_build,
            "merge": merge,
            "deep": write("deep/data/notes.csv"),
            "envfile": write("dist/.gitignore", "secret.txt\n"),
            "hides-itself": lambda f: (write("dist/.gitignore", ".gitignore\nsecret.txt\n")(f), write("dist/secret.txt")(f)),
            "no-tool": lambda f: (write("letters/.gitignore", "*\n")(f), write("letters/a.txt")(f)),
        }
        self.git(self.one, "config", "--global", "status.showUntrackedFiles", "no", env=self.mac)
        self.settings(data=["data"])
        folders = {}
        for name, harm in cases.items():
            folders[name] = self.new(branch=f"work/{name}")
            harm(folders[name])
        self.done()
        text = self.clean("--apply")
        for name, folder in folders.items():
            with self.subTest(name):
                self.assertTrue(folder.exists())
                self.assertRegex(text, rf"app-{name}\b.*stays")

    def test_shared_data_goes_only_when_it_is_the_same_as_in_the_main_checkout(self):  # [WS-32]
        (self.one / "data").mkdir()
        (self.one / "data/big.bin").write_bytes(b"x" * 1000)
        self.settings(data=["data"])
        folder = self.new()
        (folder / "data").mkdir(exist_ok=True)
        (folder / "data/big.bin").write_bytes(b"y" * 1000)
        self.done()
        self.assertRegex(self.clean("--apply"), "data")
        self.assertTrue(folder.exists())
        (folder / "data/big.bin").write_bytes(b"x" * 1000)
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_a_commit_on_no_branch_stays(self):  # [WS-32]
        key, folder = self.copy()
        (folder / "a.txt").write_text("three", encoding="utf-8")
        self.commit(folder, "only here", self.mac)
        self.work(self.mac, self.one, "finish", key)
        self.assertRegex(self.clean("--apply"), r"commit")
        self.assertTrue(folder.exists())
        self.git(self.one, "branch", "keep", self.git(folder, "rev-parse", "HEAD", env=self.mac), env=self.mac)
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_commits_that_only_the_history_of_the_folder_knows_get_a_name(self):  # [WS-35]
        folder = self.new()
        self.git(folder, "switch", "-q", "--detach", env=self.mac)
        (folder / "a.txt").write_text("three", encoding="utf-8")
        self.commit(folder, "forgotten", self.mac)
        lost = self.git(folder, "rev-parse", "HEAD", env=self.mac)
        self.git(folder, "switch", "-q", "work/x", env=self.mac)
        self.done()
        self.clean("--apply")
        self.assertFalse(folder.exists())
        self.assertIn(lost, self.git(self.one, "for-each-ref", "refs/removed", env=self.mac))

    def test_work_in_a_submodule_stays(self):  # [WS-32, WS-43]
        self.fill_plans()
        folder = self.with_submodule()
        sub = folder / "sub"
        recorded = self.git(sub, "rev-parse", "HEAD", env=self.mac)

        def stays():
            self.assertRegex(self.clean("--apply"), r"submodule sub")
            self.assertTrue(folder.exists())
            self.assertIn("sub", self.work(self.mac, folder, "save", "--files", code=3))

        self.done()
        (sub / "new.txt").write_text("x", encoding="utf-8")
        stays()
        (sub / "new.txt").unlink()
        (sub / "p.txt").write_text("loose", encoding="utf-8")
        self.commit(sub, "loose", self.mac)
        self.git(sub, "switch", "-qc", "inner", env=self.mac)
        self.git(sub, "switch", "-q", "--detach", recorded, env=self.mac)
        stays()
        self.assertIn("no branch", self.work(self.mac, sub, "save", "--files", code=3))
        self.git(sub, "switch", "-q", "inner", env=self.mac)
        text = self.work(self.mac, sub, "save", "--files")
        self.work(self.mac, sub, "save", self.note(), "--confirm-first", "--files", "--push", re.search(r"--push ([0-9a-f]+)", text)[1])
        self.git(sub, "switch", "-q", "--detach", recorded, env=self.mac)
        self.work(self.mac, folder, "save", "--files")
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_a_commit_that_only_the_history_of_a_submodule_knows_is_carried_over(self):  # [WS-35]
        self.fill_plans()
        folder = self.with_submodule()
        sub = folder / "sub"
        (sub / "p.txt").write_text("loose", encoding="utf-8")
        self.commit(sub, "loose", self.mac)
        loose = self.git(sub, "rev-parse", "HEAD", env=self.mac)
        self.git(folder, "submodule", "update", "-q", env=self.mac)
        self.assertEqual("", self.git(folder, "status", "--porcelain", env=self.mac))
        self.done()
        self.assertRegex(self.clean("--apply"), "refs/removed/")
        self.assertFalse(folder.exists())
        self.assertIn(loose, self.git(self.one, "for-each-ref", "refs/removed", env=self.mac))
        self.assertEqual("loose", self.git(self.one, "show", f"{loose}:p.txt", env=self.mac))

    def test_commits_that_were_replaced_in_a_submodule_do_not_block(self):  # [WS-35, WS-43]
        self.fill_plans()
        folder = self.with_submodule()
        sub = folder / "sub"
        recorded = self.git(sub, "rev-parse", "HEAD", env=self.mac)
        self.git(sub, "switch", "-qc", "inner", env=self.mac)
        (sub / "p.txt").write_text("first", encoding="utf-8")
        self.commit(sub, "first", self.mac)
        first = self.git(sub, "rev-parse", "HEAD", env=self.mac)
        self.git(sub, "commit", "-q", "--amend", "-m", "second", env=self.mac)
        self.git(sub, "push", "-q", "origin", "inner", env=self.mac)
        self.git(sub, "switch", "-q", "--detach", recorded, env=self.mac)
        self.work(self.mac, folder, "save", "--files")
        self.done()
        self.clean("--apply")
        self.assertFalse(folder.exists())
        self.assertIn(first, self.git(self.one, "for-each-ref", "refs/removed", env=self.mac))
        self.assertEqual("first", self.git(self.one, "show", f"{first}:p.txt", env=self.mac))

    def test_a_safety_copy_of_a_submodule_counts_only_while_the_server_has_it(self):  # [WS-32]
        self.fill_plans()
        folder = self.with_submodule()
        sub = folder / "sub"
        self.git(sub, "switch", "-qc", "inner", env=self.mac)
        (sub / "p.txt").write_text("only here", encoding="utf-8")
        self.commit(sub, "inner", self.mac)
        self.git(sub, "update-ref", "refs/work/x", "HEAD", env=self.mac)
        self.git(folder, "submodule", "update", "-q", env=self.mac)
        self.done()
        self.assertRegex(self.clean("--apply"), "submodule sub")
        self.assertTrue(folder.exists())

    def test_a_worktree_of_a_submodule_keeps_the_folder(self):  # [WS-32]
        self.fill_plans()
        folder = self.with_submodule()
        self.git(folder / "sub", "worktree", "add", "-q", "--detach", str(self.root / "elsewhere"), env=self.mac)
        self.done()
        self.assertRegex(self.clean("--apply"), "submodule sub")
        self.assertTrue(folder.exists())

    def test_caches_with_an_ignore_file_of_their_own_can_go(self):  # [WS-31]
        folder = self.new()
        for name in (".pytest_cache", ".venv"):
            (folder / name / "inner").mkdir(parents=True)
            (folder / name / "inner/x").write_text("x", encoding="utf-8")
            (folder / name / ".gitignore").write_text("# made by a tool\n*\n", encoding="utf-8")
        self.done()
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_a_sparse_checkout(self):  # [WS-32, WS-40]
        (self.one / "far").mkdir()
        (self.one / "far/f.txt").write_text("far\n", encoding="utf-8")
        self.commit(self.one, "far", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        folder = self.new()
        self.git(folder, "sparse-checkout", "set", "--no-cone", "/a.txt", env=self.mac)
        self.assertFalse((folder / "far").exists())
        self.assertNotIn("far", self.work(self.mac, folder, "save", "--files"))
        self.done()
        self.clean("--apply")
        self.assertFalse(folder.exists())

    @unittest.skipIf(os.name == "nt", "needs sed")
    def test_what_a_filter_leaves_out_exists_only_in_the_file(self):  # [WS-32]
        (self.one / ".gitattributes").write_text("*.nb filter=strip\n", encoding="utf-8")
        self.commit(self.one, "attributes", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        self.git(self.one, "config", "filter.strip.clean", "sed /output/d", env=self.mac)
        folder = self.new()
        (folder / "x.nb").write_text("code\noutput\n", encoding="utf-8")
        self.commit(folder, "nb", self.mac)
        self.assertEqual("", self.git(folder, "status", "--porcelain", env=self.mac))
        self.assertIn("x.nb", self.work(self.mac, folder, "save", "--files"))
        self.done()
        self.assertRegex(self.clean("--apply"), "x.nb")
        self.assertTrue(folder.exists())

    @unittest.skipIf(os.name == "nt", "needs sed")
    def test_a_new_file_with_a_filter_stays_also_with_a_safety_copy(self):  # [WS-32]
        (self.one / ".gitattributes").write_text("*.nb filter=strip\n", encoding="utf-8")
        self.commit(self.one, "attributes", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        self.git(self.one, "config", "filter.strip.clean", "sed /output/d", env=self.mac)
        folder = self.new()
        (folder / "x.nb").write_text("code\noutput\n", encoding="utf-8")
        text = self.work(self.mac, folder, "save", "--files")
        self.assertRegex(text, r"(?s)do not have these parts:\s+x.nb")
        self.work(self.mac, folder, "save", "--files", "--push", re.search(r"--push ([0-9a-f]+)", text)[1])
        self.assertIn("only in this folder: 1 file", self.save(folder, text="later"))
        self.done()
        self.assertRegex(self.clean("--apply"), "x.nb")
        self.assertTrue(folder.exists())

    def test_the_store_of_an_unused_submodule_keeps_the_folder(self):  # [WS-32]
        self.fill_plans()
        folder = self.with_submodule()
        sub = folder / "sub"
        recorded = self.git(sub, "rev-parse", "HEAD", env=self.mac)
        self.git(sub, "switch", "-qc", "inner", env=self.mac)
        (sub / "p.txt").write_text("only here", encoding="utf-8")
        self.commit(sub, "inner", self.mac)
        self.git(sub, "switch", "-q", "--detach", recorded, env=self.mac)
        self.git(folder, "submodule", "deinit", "-q", "sub", env=self.mac)
        self.done()
        self.assertRegex(self.clean("--apply"), "submodule")
        self.assertTrue(folder.exists())

    def test_a_shallow_submodule_is_not_said_to_be_carried_over(self):  # [WS-35]
        self.fill_plans()
        plans = self.root / "places/filler/plans"
        self.git(plans, "commit", "-q", "--allow-empty", "-m", "more", env=self.mac)
        self.git(plans, "push", "-q", "origin", "HEAD:main", env=self.mac)
        folder = self.with_submodule()
        sub = folder / "sub"
        self.git(folder, "submodule", "deinit", "-q", "-f", "sub", env=self.mac)
        modules = Path(self.git(folder, "rev-parse", "--absolute-git-dir", env=self.mac)) / "modules"
        for file in modules.rglob("*"):
            file.chmod(0o755)  # Windows does not delete the files that Git made read-only
        shutil.rmtree(modules)
        self.git(self.one, "config", "submodule.sub.url", (self.root / "team/plans.git").as_uri(), env=self.mac)
        self.git(folder, "submodule", "update", "-q", "--init", "--depth", "1", env=self.mac)
        self.assertEqual("true", self.git(sub, "rev-parse", "--is-shallow-repository", env=self.mac))
        (sub / "p.txt").write_text("loose", encoding="utf-8")
        self.commit(sub, "loose", self.mac)
        loose = self.git(sub, "rev-parse", "HEAD", env=self.mac)
        self.git(folder, "submodule", "update", "-q", env=self.mac)
        self.done()
        for _ in range(2):
            text = self.clean("--apply")
            if folder.exists():
                self.assertIn("stays", text)
            else:
                self.assertIn(loose, self.git(self.one, "for-each-ref", "refs/removed", env=self.mac))

    def test_a_submodule_commit_that_only_an_old_memory_names_is_carried_over(self):  # [WS-35]
        self.fill_plans()
        folder = self.with_submodule()
        sub = folder / "sub"
        self.git(sub, "commit", "-q", "--allow-empty", "-m", "loose", env=self.mac)
        loose = self.git(sub, "rev-parse", "HEAD", env=self.mac)
        self.git(sub, "push", "-q", "origin", "HEAD:refs/heads/inner", env=self.mac)
        self.git(folder, "submodule", "update", "-q", env=self.mac)
        self.server("branch", "-D", "inner", of="plans")
        self.done()
        self.clean("--apply")
        self.assertFalse(folder.exists())
        self.assertIn(loose, self.git(self.one, "for-each-ref", "refs/removed", env=self.mac))

    def test_data_that_the_main_checkout_only_links_to_stays(self):  # [WS-32]
        self.settings(data=["data"])
        folder = self.new()
        deep = Path("data/2026/12/30/run.bin")
        (folder / deep).parent.mkdir(parents=True)
        (folder / deep).write_text("only here", encoding="utf-8")
        (self.one / deep).parent.mkdir(parents=True)
        self.link(self.one / deep, folder / deep)
        self.done()
        self.assertIn("data", self.clean("--apply"))
        self.assertTrue((folder / deep).exists())

    def test_a_mount_keeps_the_folder(self):  # [WS-32]
        folder = self.new()
        (folder / "node_modules").mkdir()
        (folder / "node_modules/x").write_text("x", encoding="utf-8")
        self.done()
        with mock.patch.object(work.os.path, "ismount", side_effect=lambda path: Path(path).name == "node_modules"):
            self.assertIn("mount", self.inside(self.mac, self.one, "clean", "--apply")[1])
        self.assertTrue(folder.exists())

    def test_stashes_and_tags_of_a_submodule_stay(self):  # [WS-32]
        self.fill_plans()
        folder = self.with_submodule()
        sub = folder / "sub"
        self.done()
        (sub / "p.txt").write_text("stashed", encoding="utf-8")
        self.git(sub, "stash", "-q", env=self.mac)
        self.assertRegex(self.clean("--apply"), "submodule sub")
        self.git(sub, "stash", "drop", "-q", env=self.mac)
        recorded = self.git(sub, "rev-parse", "HEAD", env=self.mac)
        self.git(sub, "commit", "-q", "--allow-empty", "-m", "tagged", env=self.mac)
        self.git(sub, "tag", "mine", env=self.mac)
        self.git(sub, "switch", "-q", "--detach", recorded, env=self.mac)
        self.assertRegex(self.clean("--apply"), "submodule sub")
        self.git(sub, "push", "-q", "origin", "mine", env=self.mac)
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_a_submodule_whose_server_went_on_can_go(self):  # [WS-31]
        self.fill_plans()
        folder = self.with_submodule()
        plans = self.root / "places/filler/plans"
        (plans / "q.txt").write_text("q", encoding="utf-8")
        self.commit(plans, "q", self.mac)
        self.git(plans, "push", "-q", "origin", "HEAD:main", env=self.mac)
        self.done()
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_a_submodule_commit_that_the_server_lost_stays(self):  # [WS-32]
        self.fill_plans()
        folder = self.with_submodule()
        sub = folder / "sub"
        recorded = self.git(sub, "rev-parse", "HEAD", env=self.mac)
        self.git(sub, "switch", "-qc", "inner", env=self.mac)
        self.git(sub, "commit", "-q", "--allow-empty", "-m", "inner", env=self.mac)
        self.git(sub, "push", "-q", "origin", "inner", env=self.mac)
        self.server("branch", "-D", "inner", of="plans")
        self.git(sub, "switch", "-q", "--detach", recorded, env=self.mac)
        self.done()
        self.assertRegex(self.clean("--apply"), "submodule sub")
        self.assertTrue(folder.exists())

    def test_each_step_of_git_that_is_not_finished_stays(self):  # [WS-32]
        folder = self.new()
        own = Path(self.git(folder, "rev-parse", "--absolute-git-dir", env=self.mac))
        self.done()
        for sign in ("rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG"):
            with self.subTest(sign):
                (own / sign).mkdir()
                self.assertIn(sign, self.clean("--apply"))
                self.assertTrue(folder.exists())
                (own / sign).rmdir()

    def test_staged_content_that_no_copy_has_stays(self):  # [WS-32]
        folder = self.new()
        (folder / "a.txt").write_text("staged\n", encoding="utf-8")
        self.git(folder, "add", ".", env=self.mac)
        (folder / "a.txt").write_text("later\n", encoding="utf-8")
        text = self.work(self.mac, folder, "save", "--files")
        self.work(self.mac, folder, "save", "--files", "--push", re.search(r"--push ([0-9a-f]+)", text)[1])
        self.done()
        self.assertIn("a.txt", self.clean("--apply"))
        self.assertTrue(folder.exists())

    def test_a_worktree_inside_the_main_checkout_can_go(self):  # [WS-31]
        (self.one / "AGENTS.md").write_text("x", encoding="utf-8")
        (self.one / ".gitignore").write_text(".worktrees/\nnode_modules/\n", encoding="utf-8")
        self.link(self.one / "CLAUDE.md", "AGENTS.md")
        self.commit(self.one, "link", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        folder = self.one / ".worktrees/x"
        self.new("a", "work/x", "--folder", folder)
        self.done()
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_a_link_through_another_link_is_seen(self):  # [WS-32]
        folder = self.new()
        self.link(self.root / "way", folder.parent, directory=True)
        self.link(self.one / "node_modules", self.root / "way" / folder.name, directory=True)
        self.done()
        self.assertRegex(self.clean("--apply"), "links into it")
        self.assertTrue(folder.exists())

    def link(self, path, target, directory=False):
        try:
            path.symlink_to(target, target_is_directory=directory)
        except OSError:
            self.skipTest("this account may not make links")

    def test_a_folder_that_git_moved_is_found(self):  # [WS-20]
        folder = self.new()
        moved = folder.with_name("moved")
        self.git(self.one, "worktree", "move", str(folder), str(moved), env=self.mac)
        self.assertRegex(self.work(self.mac, self.one, "start"), "moved, here")
        self.done()
        self.clean("--apply")
        self.assertFalse(moved.exists())

    def test_the_address_of_the_server_may_change(self):  # [WS-31]
        folder = self.new()
        self.done()
        (self.root / "team/app.git").rename(self.root / "team/renamed.git")
        self.git(self.one, "remote", "set-url", "origin", str(self.root / "team/renamed.git"), env=self.mac)
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_a_file_in_an_empty_submodule_stays(self):  # [WS-32]
        self.fill_plans()
        folder = self.with_submodule()
        self.git(folder, "submodule", "deinit", "-q", "-f", "sub", env=self.mac)
        (folder / "sub/precious.txt").write_text("x", encoding="utf-8")
        self.done()
        self.assertRegex(self.clean("--apply"), "sub")
        self.assertTrue(folder.exists())

    def test_a_folder_with_a_safety_copy_can_go(self):  # [WS-32]
        folder = self.new()
        (folder / "new.txt").write_text("x", encoding="utf-8")
        text = self.work(self.mac, folder, "save", "--files")
        self.work(self.mac, folder, "save", "--files", "--push", re.search(r"--push ([0-9a-f]+)", text)[1])
        self.done()
        (folder / "new.txt").write_text("y", encoding="utf-8")
        self.clean("--apply")
        self.assertTrue(folder.exists())
        (folder / "new.txt").write_text("x", encoding="utf-8")
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_changed_data_below_a_folder_of_results_stays(self):  # [WS-32]
        (self.one / ".gitignore").write_text("build/\n", encoding="utf-8")
        (self.one / "build/corpus").mkdir(parents=True)
        (self.one / "build/corpus/d.bin").write_text("same", encoding="utf-8")
        self.settings(data=["build/corpus"])
        folder = self.new()
        (folder / "build/corpus").mkdir(parents=True, exist_ok=True)
        (folder / "build/corpus/d.bin").write_text("same", encoding="utf-8")
        (folder / "build/out.js").write_text("made", encoding="utf-8")
        self.done()
        self.assertIn("can go", self.clean())
        (folder / "build/corpus/new.bin").write_text("new", encoding="utf-8")
        self.assertRegex(self.clean("--apply"), "stays, data that differs.*build/corpus")
        self.assertTrue((folder / "build/corpus/new.bin").exists())

    def test_data_that_only_the_main_checkout_names_counts_too(self):  # [WS-32]
        (self.one / ".gitignore").write_text("build/\n", encoding="utf-8")
        self.commit(self.one, "ignore", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        self.settings(data=["data"])
        folder = self.new()
        self.settings(data=["build"])
        (folder / "build").mkdir()
        (folder / "build/new.bin").write_text("new", encoding="utf-8")
        self.done()
        self.assertRegex(self.clean("--apply"), "stays, data that differs")

    def own_submodule(self):
        """A submodule with a .git folder of its own, with a commit and a file that exist only there."""
        self.fill_plans()
        folder = self.with_submodule()
        self.git(folder, "submodule", "deinit", "-q", "-f", "sub", env=self.mac)
        shutil.rmtree(folder / "sub")
        modules = Path(self.git(folder, "rev-parse", "--absolute-git-dir", env=self.mac)) / "modules"
        for file in modules.rglob("*"):
            file.chmod(0o755)
        shutil.rmtree(modules)
        self.git(folder, "clone", "-q", str(self.root / "team/plans.git"), "sub", env=self.mac)
        (folder / "sub/own.txt").write_text("own", encoding="utf-8")
        self.commit(folder / "sub", "own", self.mac)
        (folder / "sub/loose.txt").write_text("loose", encoding="utf-8")
        return folder

    def test_a_submodule_that_left_the_index_is_not_lost(self):  # [WS-32, WS-43]
        folder = self.own_submodule()
        self.git(folder, "rm", "-q", "--cached", "sub", env=self.mac)
        self.assertRegex(self.work(self.mac, folder, "save", "--files", code=3), "sub")
        self.done()
        self.assertRegex(self.clean("--apply"), "stays")
        self.assertTrue((folder / "sub/loose.txt").exists())

    def test_a_safety_copy_refuses_a_filled_submodule_that_is_not_in_use(self):  # [WS-43]
        self.assertRegex(self.work(self.mac, self.own_submodule(), "save", "--files", code=3), "sub")

    def test_a_new_submodule_is_saved_when_its_server_has_it(self):  # [WS-40, WS-43]
        self.fill_plans()
        folder = self.new()
        self.git(folder, "submodule", "add", "-q", str(self.root / "team/plans.git"), "lib", env=self.mac)
        self.assertRegex(self.work(self.mac, folder, "save", "--files"), r"A\s+lib")
        (folder / "lib/loose.txt").write_text("x", encoding="utf-8")
        self.assertIn("lib", self.work(self.mac, folder, "save", "--files", code=3))

    def test_a_submodule_that_git_ignores_is_saved_with_its_commit(self):  # [WS-40]
        self.fill_plans()
        folder = self.with_submodule()
        self.git(folder, "config", "-f", ".gitmodules", "submodule.sub.ignore", "all", env=self.mac)
        self.commit(folder, "ignore", self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        sub = folder / "sub"
        self.git(sub, "commit", "-q", "--allow-empty", "-m", "newer", env=self.mac)
        self.git(sub, "push", "-q", "origin", "HEAD:main", env=self.mac)
        listed = re.search(r"--push ([0-9a-f]+)", self.work(self.mac, folder, "save", "--files"))[1]
        self.work(self.mac, folder, "save", "--files", "--push", listed)
        self.assertEqual(self.git(sub, "rev-parse", "HEAD", env=self.mac), self.server("rev-parse", f"{self.files_of()}:sub"))

    def test_a_folder_that_git_still_knows_keeps_its_record(self):  # [WS-31]
        folder = self.new()
        self.done()
        folder.rename(self.root / "away")
        text = self.clean("--apply")
        self.assertIn("worktree remove", text)
        (self.root / "away").rename(folder)
        self.assertIn("app-x, here", self.work(self.mac, self.one, "show", "work/x"))
        shutil.rmtree(folder)
        self.git(self.one, "worktree", "remove", str(folder), env=self.mac)
        self.clean("--apply")
        self.assertEqual({}, self.registry(self.mac))

    def test_a_folder_that_is_gone_gives_its_commits_a_name(self):  # [WS-35]
        folder = self.new()
        self.git(folder, "switch", "-q", "--detach", env=self.mac)
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "older", env=self.mac)
        older = self.git(folder, "rev-parse", "HEAD", env=self.mac)
        self.git(folder, "commit", "-q", "--amend", "--allow-empty", "-m", "newer", env=self.mac)
        newer = self.git(folder, "rev-parse", "HEAD", env=self.mac)
        self.done()
        shutil.rmtree(folder)
        self.assertIn("refs/removed/", self.clean())
        self.git(self.one, "worktree", "remove", str(folder), env=self.mac)
        named = self.git(self.one, "for-each-ref", "--format=%(objectname)", "refs/removed", env=self.mac).split()
        self.assertEqual({older, newer}, set(named))

    def test_a_folder_that_is_gone_with_a_submodule_gets_no_command(self):  # [WS-35]
        self.fill_plans()
        folder = self.with_submodule()
        self.done()
        shutil.rmtree(folder)
        text = self.clean()
        self.assertIn("submodule", text)
        self.assertNotIn("worktree remove", text)

    def test_a_committed_file_with_mixed_line_ends_keeps_nothing(self):  # [WS-32]
        (self.one / "m.txt").write_bytes(b"a\r\nb\n")
        self.commit(self.one, "mixed", self.mac)
        (self.one / ".gitattributes").write_text("* text=auto\n", encoding="utf-8")
        self.commit(self.one, "attributes", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        folder = self.new()
        self.done()
        self.assertIn("can go", self.clean())
        (folder / "m.txt").write_bytes(b"a\r\nb\nc\r\n")
        self.assertIn("removed", self.saved(folder))

    def test_a_file_that_is_as_git_has_it_keeps_nothing(self):  # [WS-32]
        self.git(self.one, "config", "--global", "filter.up.clean", "cat", env=self.mac)
        self.git(self.one, "config", "--global", "filter.up.smudge", "tr a-z A-Z", env=self.mac)
        folder = self.new()
        (folder / "f.up").write_text("as it is", encoding="utf-8")
        (folder / ".gitattributes").write_text("*.up filter=up\n", encoding="utf-8")
        self.commit(folder, "filter", self.mac)
        self.done()
        self.assertIn("can go", self.clean())

    def test_line_ends_in_a_file_with_a_nul_byte(self):  # [WS-32]
        folder = self.new()
        (folder / ".gitattributes").write_text("*.dat text\n", encoding="utf-8")
        (folder / "n.dat").write_bytes(b"\0a\r\nb\nc\r\n")
        self.assertRegex(self.saved(folder), "stays.*n.dat")

    def test_the_settings_are_read_once_and_not_for_each_ignored_file(self):  # [WS-32]
        folder = self.new()
        for number in range(30):
            (folder / f"p{number}/node_modules").mkdir(parents=True)
            (folder / f"p{number}/node_modules/f").write_text("x", encoding="utf-8")
        self.done()
        with mock.patch.object(work, "Project", wraps=work.Project) as project:
            self.assertIn("can go", self.inside(self.mac, self.one, "clean")[1])
        self.assertLess(project.call_count, 15)

    def test_shared_data_in_an_ignored_folder_of_its_own(self):  # [WS-32]
        (self.one / ".gitignore").write_text("/assets/\n", encoding="utf-8")
        (self.one / "assets/big").mkdir(parents=True)
        (self.one / "assets/big/d.bin").write_text("same", encoding="utf-8")
        self.settings(data=["assets/big"])
        folder = self.new()
        shutil.copytree(self.one / "assets", folder / "assets", dirs_exist_ok=True)
        self.done()
        self.assertIn("can go", self.clean())
        (folder / "assets/own.txt").write_text("x", encoding="utf-8")
        self.assertRegex(self.clean("--apply"), "stays, .*assets")

    def test_a_worktree_of_a_bare_repository(self):  # [WS-32]
        bare = self.root / "places/mac/store.git"
        self.git(self.root, "clone", "-q", "--bare", str(self.root / "team/app.git"), str(bare), env=self.mac)
        self.git(bare, "worktree", "add", "-q", "-b", "work/b", "../tree", env=self.mac)
        tree = bare.parent / "tree"
        (tree / "node_modules").mkdir()
        (tree / "node_modules/f").write_text("x", encoding="utf-8")
        self.save(tree)
        self.work(self.mac, tree, "save", "--state", "done")
        self.assertIn("can go", self.clean())

    def test_a_link_through_the_folder_keeps_it(self):  # [WS-32]
        folder = self.new()
        (folder / "node_modules").mkdir()
        (self.root / "outside").mkdir()
        (self.root / "outside/f").write_text("x", encoding="utf-8")
        try:
            (folder / "node_modules/tool").symlink_to(self.root / "outside", target_is_directory=True)
            (self.one / "ln").symlink_to(folder / "node_modules/tool/f")
        except OSError:
            self.skipTest("this account may not make links")
        self.done()
        self.assertIn("links into it", self.clean("--apply"))

    def test_a_sparse_checkout_saves_what_is_staged_outside_it(self):  # [WS-40]
        (self.one / "out").mkdir()
        for name in "fg":
            (self.one / "out" / name).write_text("old", encoding="utf-8")
        self.commit(self.one, "out", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        folder = self.new()
        (folder / "out/f").write_text("new", encoding="utf-8")
        (folder / "out/new").write_text("new", encoding="utf-8")
        self.git(folder, "rm", "-q", "out/g", env=self.mac)
        self.git(folder, "add", ".", env=self.mac)
        self.git(folder, "update-index", "--skip-worktree", "out/f", "out/new", env=self.mac)
        shutil.rmtree(folder / "out")
        listed = self.work(self.mac, folder, "save", "--files")
        for line in (r"M\s+out/f", r"A\s+out/new", r"D\s+out/g"):
            self.assertRegex(listed, line)
        self.assertIn("removed", self.saved(folder))

    def test_a_folder_that_cannot_be_read_beside_shared_data_stays(self):  # [WS-32]
        (self.one / ".gitignore").write_text("/assets/\n", encoding="utf-8")
        (self.one / "assets/big").mkdir(parents=True)
        (self.one / "assets/big/d.bin").write_text("same", encoding="utf-8")
        self.settings(data=["assets/big"])
        folder = self.new()
        shutil.copytree(self.one / "assets", folder / "assets", dirs_exist_ok=True)
        self.done()

        def walk(top, onerror=None, real=os.walk, **more):
            if Path(top).name == "assets" and onerror:
                onerror(PermissionError("closed"))
            return real(top, onerror=onerror, **more)
        with mock.patch.object(work.os, "walk", walk):
            self.assertIn("stays", self.inside(self.mac, self.one, "clean", "--apply")[1])
        self.assertTrue((folder / ".git").exists())

    def test_one_broken_worktree_that_is_gone_does_not_stop_the_others(self):  # [WS-31]
        broken, other = self.new(), self.new("b", "work/y")
        self.done("a")
        self.done("b")
        shutil.rmtree(broken)
        with mock.patch.object(work, "name_forgotten_commits", side_effect=[subprocess.CalledProcessError(128, "git", b"", b"damaged"), 0]):
            code, text = self.inside(self.mac, self.one, "clean", "--apply")
        self.assertIn("damaged", text)
        self.assertNotIn("worktree remove", text)
        self.assertFalse(other.exists())

    def test_a_relative_path_of_a_worktree_that_is_gone(self):  # [WS-35]
        folder = self.new()
        self.done()
        file = Path(self.git(folder, "rev-parse", "--absolute-git-dir", env=self.mac)) / "gitdir"
        file.write_text(os.path.relpath(folder / ".git", file.parent) + "\n", encoding="utf-8")
        shutil.rmtree(folder)
        real = work.worktrees
        with mock.patch.object(work, "worktrees", lambda at: {**real(at), folder: ""}):
            self.assertIn("worktree remove", self.inside(self.mac, self.one, "clean")[1])

    def test_a_deep_link_into_the_folder_keeps_it(self):  # [WS-32]
        folder = self.new()
        (folder / "node_modules").mkdir()
        (folder / "node_modules/run.bin").write_text("x", encoding="utf-8")
        deep = self.one / "data/a/b/c/d/e"
        deep.mkdir(parents=True)
        try:
            (deep / "run.bin").symlink_to(folder / "node_modules/run.bin")
        except OSError:
            self.skipTest("this account may not make links")
        self.done()
        self.assertIn("links into it", self.clean("--apply"))
        self.assertTrue(folder.exists())

    def test_a_bare_repository_in_a_folder_of_results_stays(self):  # [WS-32]
        folder = self.new()
        self.git(folder, "init", "-q", "--bare", "node_modules/store.git", env=self.mac)
        self.done()
        self.assertIn("a repository in", self.clean("--apply"))

    def test_line_ends_that_git_would_change_keep_the_folder(self):  # [WS-32]
        folder = self.new()
        (folder / ".gitattributes").write_text("*.dat text\n", encoding="utf-8")
        (folder / "m.dat").write_bytes(b"a\r\nb\nc\r\n")
        self.assertRegex(self.saved(folder), "stays.*m.dat")
        self.assertTrue((folder / "m.dat").exists())

    def test_a_staged_version_that_a_mark_hides_keeps_the_folder(self):  # [WS-32]
        folder = self.new()
        (folder / "a.txt").write_text("staged only", encoding="utf-8")
        self.git(folder, "add", "a.txt", env=self.mac)
        self.git(folder, "update-index", "--skip-worktree", "a.txt", env=self.mac)
        (folder / "a.txt").write_text("in the file", encoding="utf-8")
        self.assertRegex(self.saved(folder), "stays.*a.txt")

    def test_a_folder_that_another_one_links_into_stays(self):  # [WS-32]
        folder, other = self.new(), self.new("b", "work/y")
        (folder / "node_modules").mkdir()
        (other / "node_modules").mkdir()
        try:
            (other / "node_modules/deep").symlink_to(folder / "node_modules", target_is_directory=True)
        except OSError:
            self.skipTest("this system does not allow links")
        self.done()
        self.assertRegex(self.clean("--apply"), r"app-x.*app-y")
        self.assertTrue(folder.exists())

    def test_a_folder_in_which_a_program_works_stays(self):  # [WS-32]
        folder = self.new()
        self.done()
        program = subprocess.Popen([sys.executable, "-c", "import sys; print('up', flush=True); sys.stdin.read()"], cwd=folder,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            program.stdout.readline()
            self.assertIn("program", self.clean("--apply"))
            self.assertTrue((folder / "a.txt").exists())
        finally:
            program.communicate()
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_only_folders_of_this_program_and_place_are_looked_at(self):  # [WS-30]
        self.git(self.one, "worktree", "add", "-q", "--detach", "../by-hand", env=self.mac)
        folder = self.new()
        self.done()
        other = self.person("other", "ann")
        self.assertNotIn("app-x", self.clean("--apply", env=other))
        self.assertTrue(folder.exists())
        self.assertNotIn("by-hand", self.clean("--apply"))
        self.assertTrue((self.one.parent / "by-hand").exists())

    def test_another_worktree_at_the_same_path_stays(self):  # [WS-30]
        folder = self.new()
        self.git(self.one, "worktree", "remove", str(folder), env=self.mac)
        self.git(self.one, "worktree", "add", "-q", "--detach", str(folder), env=self.mac)
        self.done()
        self.assertRegex(self.clean("--apply"), "not the recorded")
        self.assertTrue(folder.exists())

    def test_a_disk_that_is_away_is_not_forgotten(self):
        folder = self.new()
        path = Path(self.mac["WORK_SESSIONS_HOME"]) / "folders.json"
        folders = json.loads(path.read_text(encoding="utf-8"))
        for one in folders.values():
            one["path"] = str(self.root / "away/disk/app-x")
        path.write_text(json.dumps(folders), encoding="utf-8")
        self.clean("--apply")
        self.assertEqual(1, len(self.registry(self.mac)))
        self.assertTrue(folder.exists())

    def test_a_main_checkout_never_goes(self):  # [WS-32]
        self.save(self.one, "--state", "done")
        self.clean("--apply")
        self.assertTrue(self.one.exists())

    def test_nothing_goes_when_the_note_cannot_be_read_or_is_not_there(self):  # [WS-31, WS-32]
        folder = self.new()
        self.save(folder)
        (self.root / "team/app.git").rename(self.root / "team/away.git")
        self.assertRegex(self.clean("--apply"), r"cannot be read")
        (self.root / "team/away.git").rename(self.root / "team/app.git")
        self.server("update-ref", "-d", "refs/work/work/x")
        self.assertRegex(self.clean("--apply"), r"no note")
        self.assertTrue(folder.exists())

    def test_a_server_that_fails_keeps_every_folder(self):  # [WS-32]
        folders = [self.new("a", "work/x"), self.new("a", "work/y")]
        self.done()
        (self.root / "team/app.git").rename(self.root / "team/away.git")
        self.assertEqual(2, self.clean("--apply").count("cannot be read"))
        self.assertEqual([True, True], [one.exists() for one in folders])

    def test_a_first_note_with_files_counts_as_saved_files(self):  # [WS-32, WS-42]
        self.git(self.one, "worktree", "add", "-q", "-b", "work/hand", "../by-hand", env=self.mac)
        folder = self.one.parent / "by-hand"
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        listed = re.search(r"--push ([0-9a-f]+)", self.work(self.mac, folder, "save", "--files"))[1]
        self.save(folder, "--files", "--push", listed)
        self.work(self.mac, folder, "save", "--state", "done")
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_the_note_of_the_branch_that_is_there_now_counts(self):  # [WS-31]
        folder = self.new()
        self.done()
        self.git(folder, "switch", "-qc", "work/next", env=self.mac)
        self.assertRegex(self.clean("--apply"), r"app-x.*work/next")
        self.git(folder, "switch", "-q", "--detach", env=self.mac)
        self.assertRegex(self.clean("--apply"), r"app-x.*no branch")
        self.assertTrue(folder.exists())

    def test_the_user_can_switch_on_automatic_clean_up_and_a_project_cannot(self):  # [WS-33]
        folder = self.new()
        self.done()
        self.settings(autoclean=True)
        self.git(self.one, "config", "work.autoclean", "true", env=self.mac)
        self.save(self.one)
        self.assertTrue(folder.exists())
        self.git(self.one, "config", "--global", "work.autoclean", "true", env=self.mac)
        self.save(self.one)
        self.assertFalse(folder.exists())


class SavedFiles(WithClones):
    def push(self, *more, code=0):
        listed = self.work(self.mac, self.one, "save", "--files", *more)
        return self.save(self.one, "--files", *more, "--push", re.search(r"--push ([0-9a-f]+)", listed)[1], code=code)

    def published(self):
        """The commit with the saved files that the server has, or an empty text."""
        listed = self.server("for-each-ref", "--format=%(refname)", "refs/work")
        return self.files_of(listed.splitlines()[0][len("refs/work/"):]) if listed else ""

    def test_the_list_hides_nothing_that_is_published(self):  # [WS-41]
        mac, one = self.mac, self.one
        for name, value in (("log.showRoot", "false"), ("diff.ignoreSubmodules", "all")):
            self.git(one, "config", name, value, env=mac)
        self.git(one, "switch", "-q", "--orphan", "work/root", env=mac)
        (one / "secret.txt").write_text("s", encoding="utf-8")
        self.git(one, "add", "secret.txt", env=mac)
        self.git(one, "commit", "-qm", "first\n\ntoken=abc123", env=mac)
        text = self.work(mac, one, "save", "--files")
        self.assertIn("secret.txt", text)
        self.assertIn("token=abc123", text)
        real = self.git(one, "rev-parse", "HEAD", env=mac)
        harmless = self.git(one, "commit-tree", "origin/main^{tree}", "-m", "harmless", env=mac)
        self.git(one, "replace", real, harmless, env=mac)
        text = self.work(mac, one, "save", "--files")
        self.assertNotIn("harmless", text)
        self.assertIn("secret.txt", text)

    def test_it_saves_everything_and_changes_nothing(self):  # [WS-40, WS-41, WS-42]
        (self.one / "a.txt").write_text("staged\n", encoding="utf-8")
        self.git(self.one, "add", ".", env=self.mac)
        (self.one / "a.txt").write_text("later\n", encoding="utf-8")
        (self.one / "ünï code.txt").write_text("new\n", encoding="utf-8")
        (self.one / "notes").mkdir()
        (self.one / "notes/forced.md").write_text("forced\n", encoding="utf-8")
        self.git(self.one, "add", "-f", "notes/forced.md", env=self.mac)

        def look():
            return [self.git(self.one, *args, env=self.mac) for args in (("status", "--porcelain"), ("diff", "--cached"), ("rev-parse", "HEAD"))]

        before = look()
        text = self.work(self.mac, self.one, "save", "--files")
        for name in ("a.txt", "ünï code.txt", "notes/forced.md"):
            self.assertIn(name, text)
        self.assertEqual("", self.published())
        self.push()
        ref = self.published()
        self.assertRegex(ref, r"^[0-9a-f]{40}$")
        for name, content in (("a.txt", "later"), ("ünï code.txt", "new"), ("notes/forced.md", "forced")):
            self.assertEqual(content, self.server("show", f"{ref}:{name}"))
        self.assertEqual(before, look())
        (self.one / "a.txt").write_text("still later\n", encoding="utf-8")
        self.push()
        self.assertNotEqual(ref, self.published())
        self.assertIn(ref, self.server("rev-list", "refs/work/main"))

    def test_what_changed_after_the_list_is_not_published(self):  # [WS-41]
        listed = self.work(self.mac, self.one, "save", "--files")
        (self.one / ".env").write_text("secret", encoding="utf-8")
        self.work(self.mac, self.one, "save", self.note(), "--confirm-first", "--files", "--push", re.search(r"--push ([0-9a-f]+)", listed)[1], code=3)
        self.assertEqual("", self.published())

    def test_a_file_that_is_left_out_is_not_published(self):  # [WS-41]
        (self.one / "secret.txt").write_text("secret", encoding="utf-8")
        self.git(self.one, "add", "secret.txt", env=self.mac)
        self.work(self.mac, self.one, "save", "--files", "--leave-out", "secrets.txt", code=3)
        self.work(self.mac, self.one, "save", "--files", "--leave-out", "Secret.txt", code=3)
        (self.one / "secrets").mkdir()
        (self.one / "secrets/key").write_text("secret", encoding="utf-8")
        self.git(self.one, "add", "secrets/key", env=self.mac)
        self.push("--leave-out", "secret.txt", "--leave-out", "secrets")
        self.assertNotIn("secret", self.server("ls-tree", "-r", "--name-only", self.published()))
        self.commit(self.one, "with secrets", self.mac)
        self.assertIn("commit", self.work(self.mac, self.one, "save", "--files", "--leave-out", "secrets", code=3))

    def test_the_list_is_about_the_server_that_gets_the_copy(self):  # [WS-41]
        self.git(self.root, "init", "-q", "--bare", "private.git")
        self.git(self.one, "remote", "add", "private", str(self.root / "private.git"), env=self.mac)
        self.git(self.one, "switch", "-qc", "topic", env=self.mac)
        (self.one / "key.txt").write_text("secret", encoding="utf-8")
        self.commit(self.one, "key", self.mac)
        self.git(self.one, "push", "-q", "private", "topic", env=self.mac)
        text = self.work(self.mac, self.one, "save", "--files")
        self.assertIn("key.txt", text)
        self.assertIn(str(self.root / "team/app.git"), text)
        self.git(self.one, "push", "-q", "origin", "topic", env=self.mac)
        self.assertNotIn("key.txt", self.work(self.mac, self.one, "save", "--files"))
        self.server("branch", "-D", "topic")
        self.assertIn("key.txt", self.work(self.mac, self.one, "save", "--files"))

    def test_another_server_or_a_lost_branch_after_the_list_is_refused(self):  # [WS-45]
        def name():
            return re.search(r"--push ([0-9a-f]+)", self.work(self.mac, self.one, "save", "--files"))[1]
        self.git(self.one, "switch", "-qc", "topic", env=self.mac)
        self.commit_empty("on a branch")
        self.git(self.one, "push", "-q", "origin", "topic", env=self.mac)
        listed = name()
        self.server("branch", "-D", "topic")
        self.work(self.mac, self.one, "save", self.note(), "--confirm-first", "--files", "--push", listed, code=3)
        listed = name()
        self.git(self.root, "clone", "-q", "--bare", "team/app.git", "other.git")
        self.git(self.one, "remote", "set-url", "--push", "origin", str(self.root / "other.git"), env=self.mac)
        self.work(self.mac, self.one, "save", self.note(), "--confirm-first", "--files", "--push", listed, code=3)

    def commit_empty(self, message):
        self.git(self.one, "commit", "-q", "--allow-empty", "-m", message, env=self.mac)

    def test_the_list_is_short_when_the_server_went_on(self):  # [WS-41]
        other = self.person("other", "ann")
        two = self.clone("other", other)
        (two / "b.txt").write_text("b", encoding="utf-8")
        self.commit(two, "b", other)
        self.git(two, "push", "-q", "origin", "main", env=other)
        (self.one / "c.txt").write_text("c", encoding="utf-8")
        text = self.work(self.mac, self.one, "save", "--files")
        self.assertNotIn("a.txt", text)
        self.assertNotIn("b.txt", text)

    def test_branches_of_submodules_are_not_pushed(self):  # [WS-41]
        plans = self.clone("filler", self.mac, of="plans")
        self.git(plans, "commit", "-q", "--allow-empty", "-m", "p", env=self.mac)
        self.git(plans, "push", "-q", "origin", "HEAD:main", env=self.mac)
        self.git(self.one, "submodule", "add", "-q", str(self.root / "team/plans.git"), "sub", env=self.mac)
        self.commit(self.one, "sub", self.mac)
        self.git(self.one / "sub", "switch", "-qc", "inner", env=self.mac)
        self.git(self.one / "sub", "commit", "-q", "--allow-empty", "-m", "inner", env=self.mac)
        sub = self.work(self.mac, self.one / "sub", "save", "--files")
        self.work(self.mac, self.one / "sub", "save", self.note(), "--confirm-first", "--files", "--push", re.search(r"--push ([0-9a-f]+)", sub)[1])
        self.git(self.one, "config", "push.recurseSubmodules", "on-demand", env=self.mac)
        self.git(self.one, "config", "push.default", "current", env=self.mac)
        self.push()
        self.assertEqual("", self.server("branch", "--list", "inner", of="plans"))

    def test_a_new_commit_after_the_list_is_not_published(self):  # [WS-41]
        listed = self.work(self.mac, self.one, "save", "--files")
        (self.one / "key").write_text("secret", encoding="utf-8")
        self.commit(self.one, "key", self.mac)
        self.git(self.one, "rm", "-q", "key", env=self.mac)
        self.git(self.one, "commit", "-qm", "no key", env=self.mac)
        self.work(self.mac, self.one, "save", self.note(), "--confirm-first", "--files", "--push", re.search(r"--push ([0-9a-f]+)", listed)[1], code=3)
        self.assertEqual("", self.published())

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "this account may read everything")
    def test_a_folder_that_cannot_be_read_is_named(self):  # [WS-40]
        (self.one / "closed").mkdir()
        (self.one / "closed/f.txt").write_text("x", encoding="utf-8")
        (self.one / "closed").chmod(0)
        try:
            self.assertIn("closed", self.work(self.mac, self.one, "save", "--files", code=3))
        finally:
            (self.one / "closed").chmod(0o755)

    def test_line_endings_and_a_repository_without_commits(self):
        self.git(self.one, "config", "core.autocrlf", "input", env=self.mac)
        self.git(self.one, "config", "core.safecrlf", "true", env=self.mac)
        (self.one / "w.txt").write_bytes(b"a\r\nb\r\n")
        self.push()
        empty = self.clone("empty", self.mac, of="plans")
        self.assertIn("no commit", self.work(self.mac, empty, "save", "--files", code=3))

    def test_files_that_git_hides_are_saved_and_nested_repositories_refused(self):  # [WS-40]
        self.git(self.one, "update-index", "--assume-unchanged", "a.txt", env=self.mac)
        (self.one / "a.txt").write_text("hidden\n", encoding="utf-8")
        self.push()
        self.assertEqual("hidden", self.server("show", f"{self.published()}:a.txt"))
        (self.one / "inner").mkdir()
        self.git(self.one / "inner", "init", "-q", env=self.mac)
        (self.one / "inner/f.txt").write_text("x", encoding="utf-8")
        self.commit(self.one / "inner", "x", self.mac)
        self.assertIn("inner", self.work(self.mac, self.one, "save", "--files", code=3))

    def test_only_the_copy_is_published(self):
        self.git(self.one, "config", "push.followTags", "true", env=self.mac)
        (self.one / "a.txt").write_text("x", encoding="utf-8")
        self.commit(self.one, "x", self.mac)
        self.git(self.one, "tag", "-a", "private", "-m", "x", env=self.mac)
        self.push()
        self.assertEqual("", self.server("tag"))
        self.assertEqual("", self.server("for-each-ref", "refs/heads/private"))


class Pieces(unittest.TestCase):
    def test_no_command_of_git_sees_a_replaced_commit(self):  # [WS-32, WS-41]
        self.assertEqual("1", work.environment()["GIT_NO_REPLACE_OBJECTS"])

    def test_the_name_of_a_repository_has_no_account_and_no_host(self):  # [WS-5]
        for url, name in {
            "ssh://me@host:22/team/app.git/": "team/app", "git@github.com:team/app.git": "team/app",
            r"C:\Users\me\team\app": "team/app", "me@myhost:app.git": "app", "https://me:token@host/team/app": "team/app",
            "https://host/app": "app", "alias:team/app": "team/app",
        }.items():
            self.assertEqual(name, work.repository_name(url))

    def test_an_address_is_stored_without_a_token(self):  # [WS-5]
        self.assertEqual("https://host/team/app", work.without_secret("https://me:token@host/team/app"))
        self.assertEqual("git@host:team/app", work.without_secret("git@host:team/app"))
        self.assertEqual("ssh://git@host/team/app", work.without_secret("ssh://git@host/team/app"))

    def test_versions_compare_as_numbers(self):
        self.assertLess(work.version("1.9"), work.version("1.10.0"))

    def test_no_question_on_the_terminal(self):  # [WS-51]
        old = dict(os.environ)
        try:
            os.environ.update(GIT_DIR="/nowhere", GIT_INDEX_FILE="/nowhere")
            env = work.environment()
            self.assertEqual("0", env["GIT_TERMINAL_PROMPT"])
            self.assertNotIn("GIT_DIR", env)
            self.assertNotIn("GIT_INDEX_FILE", env)
            os.environ.pop("GIT_SSH_COMMAND", None)
            with tempfile.TemporaryDirectory() as folder:
                self.assertIn("BatchMode=yes", work.reach(folder)["GIT_SSH_COMMAND"])
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_a_server_that_does_not_answer_is_an_error(self):  # [WS-51]
        with socket.create_server(("127.0.0.1", 0)) as server, mock.patch.dict(work.LIMITS, {"ls-remote": 2}):
            begun = time.monotonic()
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                work.output("ls-remote", f"git://127.0.0.1:{server.getsockname()[1]}/x")
            self.assertLess(time.monotonic() - begun, 15)
            self.assertIn("does not answer", work.reason(caught.exception))

    @unittest.skipIf(os.name == "nt", "Windows ends a program without a signal")
    def test_a_stopped_command_stops_its_push(self):  # [WS-53]
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "git"
            fake.write_text(f"#!/bin/sh\necho $$ > '{folder}/pid'\nsleep 30\n", encoding="utf-8")
            fake.chmod(0o755)
            code = f"import sys; sys.path.insert(0, {str(PROGRAM.parent)!r}); import work; work.listen(); work.output('push')"
            program = subprocess.Popen([sys.executable, "-c", code], env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}"}, stderr=subprocess.DEVNULL)
            for _ in range(100):
                if (Path(folder) / "pid").exists() and (Path(folder) / "pid").read_text().strip():
                    break
                time.sleep(0.1)
            program.terminate()
            self.assertNotEqual(0, program.wait(10))
            with self.assertRaises(ProcessLookupError):
                for _ in range(20):
                    os.kill(int((Path(folder) / "pid").read_text()), 0)
                    time.sleep(0.1)

    def test_one_program_at_a_time_changes_the_files_of_a_place(self):  # [WS-21]
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, WORK_SESSIONS_HOME=folder):
            with work.alone():
                other = subprocess.Popen([sys.executable, str(PROGRAM), "place", "--name", "x"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                time.sleep(1.5)
                self.assertIsNone(other.poll())
            self.assertIn(b"x", other.communicate(timeout=30)[0])
            self.assertEqual(0, other.returncode)

    @unittest.skipIf(os.name == "nt", "Windows is asked in another way")
    def test_a_folder_stays_when_the_system_does_not_tell_about_programs(self):  # [WS-32]
        with mock.patch.object(work, "working_folders", return_value=None):
            self.assertTrue(work.in_use(Path.cwd()))

    def test_a_folder_with_a_mount_stays(self):  # [WS-32]
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "a/data").mkdir(parents=True)
            self.assertEqual("", work.foreign(Path(folder)))
            with mock.patch.object(work.os.path, "ismount", side_effect=lambda path: Path(path).name == "data"):
                self.assertIn("data", work.foreign(Path(folder)))

    @unittest.skipUnless(sys.platform == "darwin", "the other systems do not ask a program")
    def test_a_machine_that_cannot_be_named_is_an_error(self):  # [WS-3]
        nothing = subprocess.CompletedProcess([], 1, b"", b"")
        with mock.patch.object(work.subprocess, "run", return_value=nothing), mock.patch.dict(os.environ, WORK_SESSIONS_PLACE=""):
            self.assertRaises(RuntimeError, work.machine)

    def test_a_name_without_latin_letters(self):
        self.assertRegex(work.plain("\u0b9a\u0bc6\u0baf\u0bb2\u0bbf"), r"^[a-z0-9][a-z0-9-]+$")
        self.assertNotEqual(work.plain("\u0b9a"), work.plain("\u0b85"))

    def test_what_can_be_made_again(self):
        for name, answer in {"node_modules/": True, "a/dist/": True, "x.pyc": True, ".env": False, "app.db": False, "build/.env": False, "notes/": False}.items():
            self.assertEqual(answer, work.can_be_made_again(name, work.REMAKE), name)


if __name__ == "__main__":
    unittest.main()
