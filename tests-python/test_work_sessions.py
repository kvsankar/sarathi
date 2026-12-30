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
        seed = self.clone("seed", self.person("seed", None))
        (seed / ".gitignore").write_text("node_modules/\nnotes/\ndata/\n", encoding="utf-8")
        (seed / "a.txt").write_text("one\n", encoding="utf-8")
        self.git(seed, "add", ".")
        self.git(seed, "commit", "-qm", "first")
        self.git(seed, "push", "-q", "origin", "main")

    def person(self, place, owner, **settings):
        """An environment: its own home, Git settings and place."""
        home = self.root / "homes" / place
        home.mkdir(parents=True, exist_ok=True)
        lines = ["[user]\nname = Secret Name\nemail = secret@example.org\n[protocol \"file\"]\nallow = always\n[work]\n"]
        lines += [f"owner = {owner}\n"] if owner else []
        lines += [f"{k} = {json.dumps(str(v))}\n" for k, v in settings.items()]
        (home / "gitconfig").write_text("".join(lines), encoding="utf-8")
        return {**self.base, "GIT_CONFIG_GLOBAL": str(home / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1",
                "WORK_SESSIONS_HOME": str(home / "state")}

    def git(self, where, *args, env=None):
        return subprocess.run(["git", *args], cwd=where, env=env or {**self.base, **getattr(self, "seed_env", {})},
                              capture_output=True, text=True, check=True).stdout.strip()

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

    def begin(self, env, where, *more):
        return self.run_of(self.work(env, where, "take-over", "--as", "agent", "--new", "--confirm-visible", *more))

    def run_of(self, text):
        return re.search(r"[a-z0-9-]+\.\d+\.[0-9a-f]+", text)[0]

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


class Identity(Case):
    def test_without_an_owner_saved_work_is_named_and_nothing_can_be_written(self):  # [WS-1, WS-2]
        ann = self.person("mac", "ann")
        one = self.clone("mac", ann)
        nobody = self.person("new", None)
        two = self.clone("new", nobody)
        self.assertIn("No work is saved", self.work(nobody, two, "start"))
        self.begin(ann, one)
        text = self.work(nobody, two, "start")
        self.assertRegex(text, r"no owner name")
        self.assertIn("ann", text)
        self.assertNotIn("No work is saved", text)
        self.assertIn("work.owner", self.work(nobody, two, "take-over", "--as", "x", "--words", "go", code=3))

    def test_every_account_of_the_owner_sees_the_same_state(self):  # [WS-1, WS-4]
        mac, wsl = self.person("mac", "ann"), self.person("wsl", "Ann")
        one, two = self.clone("mac", mac), self.clone("wsl", wsl)
        run = self.begin(mac, one)
        self.work(mac, one, "set", "--run", run, "--state", "waiting", "--words", "I change the agent")
        self.assertIn("main.2.", self.work(wsl, two, "take-over", "--as", "another agent, another account"))
        self.assertIn("another agent", self.work(mac, one, "start"))

    def test_places_differ_and_a_label_can_change(self):  # [WS-3]
        mac, wsl = self.person("mac", "ann"), self.person("wsl", "ann")
        one, two = self.clone("mac", mac), self.clone("wsl", wsl)
        first, second = self.work(mac, one, "place"), self.work(wsl, two, "place")
        self.assertNotEqual(first, second)
        self.assertEqual(first, self.work(mac, one, "place"))
        self.assertIn("laptop", self.work(mac, one, "place", "--name", "laptop"))

    def test_the_state_holds_nothing_private_that_the_program_adds(self):  # [WS-5]
        mac = self.person("mac", "ann")
        one = self.clone("mac", mac)
        run = self.begin(mac, one)
        self.work(mac, one, "session", "a", "--task", "t", "--run", run)
        self.work(mac, one, "new", "a", "--branch", "work/x", "--run", run)
        ref = "refs/work/ann/app/main"
        everything = self.git(self.root / "team/app.git", "log", "-p", "--format=fuller", ref)
        for private in ("Secret Name", "secret@", str(self.root), os.uname().nodename if hasattr(os, "uname") else "no-such-host"):
            self.assertNotIn(private, everything)


class State(Case):
    def setUp(self):
        super().setUp()
        self.mac = self.person("mac", "ann")
        self.one = self.clone("mac", self.mac)

    def test_the_first_state_needs_a_confirmation(self):  # [WS-12]
        self.assertIn("--new", self.work(self.mac, self.one, "take-over", "--as", "x", code=3))
        self.assertIn("can read", self.work(self.mac, self.one, "take-over", "--as", "x", "--new", code=3))
        self.assertEqual("", self.git(self.one, "ls-remote", "origin", "refs/work/*"))
        self.begin(self.mac, self.one)

    def test_only_the_owners_words_end_a_pause_or_take_running_work(self):  # [WS-16]
        run = self.begin(self.mac, self.one)
        self.assertIn("owner", self.work(self.mac, self.one, "take-over", "--as", "y", code=3))
        self.work(self.mac, self.one, "session", "a", "--task", "t", "--run", run)
        self.work(self.mac, self.one, "set", "--run", run, "--state", "paused", "--words", "stop")
        self.assertIn("paused", self.work(self.mac, self.one, "check", "--run", run, code=3))
        self.work(self.mac, self.one, "new", "a", "--branch", "work/p", "--run", run, code=3)
        self.work(self.mac, self.one, "save", "a", self.note(), "--run", run)
        self.work(self.mac, self.one, "take-over", "--as", "y", code=3)
        self.work(self.mac, self.one, "set", "--run", run, "--state", "running", code=3)
        self.work(self.mac, self.one, "set", "--run", run, "--state", "waiting", code=3)
        run = self.run_of(self.work(self.mac, self.one, "take-over", "--as", "y", "--words", "continue please"))
        self.assertIn("continue please", self.work(self.mac, self.one, "start"))
        self.work(self.mac, self.one, "check", "--run", run)
        self.work(self.mac, self.one, "set", "--run", run, "--state", "waiting", code=3)

    def test_an_older_run_cannot_write(self):  # [WS-14]
        run = self.begin(self.mac, self.one)
        self.work(self.mac, self.one, "session", "a", "--task", "t", "--run", run)
        self.work(self.mac, self.one, "take-over", "--as", "y", "--words", "go on here")
        before = self.git(self.one, "ls-remote", "origin", "refs/work/*")
        self.assertIn("Stop", self.work(self.mac, self.one, "save", "a", self.note(), "--run", run, code=3))
        self.work(self.mac, self.one, "session", "a", "--status", "done", "--run", run, code=3)
        self.work(self.mac, self.one, "new", "a", "--branch", "work/z", "--run", run, code=3)
        self.assertEqual(before, self.git(self.one, "ls-remote", "origin", "refs/work/*"))
        self.assertFalse((self.one.parent / "app-z").exists())

    def test_a_stream_that_began_again_refuses_the_first_run(self):  # [WS-14]
        old = self.begin(self.mac, self.one)
        self.server("update-ref", "-d", "refs/work/ann/app/main")
        new = self.begin(self.mac, self.one)
        self.work(self.mac, self.one, "check", "--run", old, code=3)
        self.work(self.mac, self.one, "check", "--run", new)

    def slow_git(self):
        """A git that waits before each push, so that two programs always meet."""
        folder = self.root / "slow"
        folder.mkdir()
        real = shutil.which("git")
        (folder / "git").write_text(f'#!/bin/sh\ncase " $* " in *" push "*) sleep 1;; esac\nexec "{real}" "$@"\n', encoding="utf-8")
        (folder / "git").chmod(0o755)
        return {**self.mac, "PATH": f"{folder}{os.pathsep}{self.mac['PATH']}"}

    @unittest.skipIf(os.name == "nt", "needs a shell script")
    def test_one_of_two_take_overs_wins_and_all_saves_arrive(self):  # [WS-13, WS-15]
        run = self.begin(self.mac, self.one)
        names = [f"s{i}" for i in range(4)]
        for name in names:
            self.work(self.mac, self.one, "session", name, "--task", "t", "--run", run)
        self.work(self.mac, self.one, "set", "--run", run, "--state", "waiting", "--words", "change")
        slow = self.slow_git()

        def together(*calls):
            running = [subprocess.Popen([sys.executable, "-I", str(PROGRAM), *map(str, call)], cwd=self.one, env=slow,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for call in calls]
            texts = [one.communicate()[0] for one in running]
            return sorted(one.returncode for one in running), "".join(texts)

        codes, text = together(*[("take-over", "--as", f"x{i}") for i in range(3)])
        self.assertEqual([0, 3, 3], codes)
        run = self.run_of(text)
        codes, text = together(*[("save", n, self.note(), "--run", run) for n in names])
        self.assertEqual([0] * 4, codes, text)
        for name in names:
            self.assertIn("State", self.work(self.mac, self.one, "show", name))

    @unittest.skipIf(os.name == "nt", "needs a shell script")
    def test_a_lost_answer_of_a_push_is_no_failure(self):
        run = self.begin(self.mac, self.one)
        folder = self.root / "lossy"
        folder.mkdir()
        real = shutil.which("git")
        (folder / "git").write_text(f'#!/bin/sh\n"{real}" "$@" || exit $?\ncase " $* " in *" push "*) exit 1;; esac\n', encoding="utf-8")
        (folder / "git").chmod(0o755)
        lossy = {**self.mac, "PATH": f"{folder}{os.pathsep}{self.mac['PATH']}"}
        self.work(lossy, self.one, "session", "a", "--task", "t", "--run", run)

    def test_streams_and_owners_are_separate(self):  # [WS-17]
        run = self.begin(self.mac, self.one)
        docs = self.begin(self.mac, self.one, "--stream", "docs")
        self.assertTrue(docs.startswith("docs.1."))
        self.work(self.mac, self.one, "set", "--run", docs, "--state", "paused", "--words", "stop")
        self.work(self.mac, self.one, "check", "--run", run)
        self.work(self.mac, self.one, "check", "--run", docs, code=3)
        text = self.work(self.mac, self.one, "start")
        self.assertRegex(text, r"main: running")
        self.assertRegex(text, r"docs: paused")
        bob = self.person("bob", "bob")
        two = self.clone("bob", bob)
        before = self.git(self.one, "ls-remote", "origin", "refs/work/ann/*")
        self.assertRegex(self.work(bob, two, "start"), r"No work of bob.*\n.*ann")
        self.work(bob, two, "take-over", "--as", "x", "--words", "continue", code=3)
        self.begin(bob, two)
        self.assertEqual(before, self.git(self.one, "ls-remote", "origin", "refs/work/ann/*"))

    def test_two_projects_in_one_state_repository_are_separate(self):  # [WS-17]
        self.git(self.root, "init", "-q", "--bare", "mine.git")
        env = self.person("both", "ann", state=self.root / "mine.git")
        app, plans = self.clone("both", env), self.clone("both", env, of="plans")
        run = self.begin(env, app)
        self.work(env, app, "set", "--run", run, "--state", "waiting", "--words", "change")
        self.assertNotIn("Take over now", self.work(env, plans, "start"))
        self.work(env, plans, "take-over", "--as", "x", code=3)
        self.begin(env, plans)

    def test_the_state_repository_can_be_set(self):  # [WS-11]
        (self.one / ".agents").mkdir()
        (self.one / ".agents/work-sessions.json").write_text('{"state_repository": "plans"}', encoding="utf-8")
        self.begin(self.mac, self.one)
        self.assertEqual("", self.git(self.one, "ls-remote", "origin", "refs/work/*"))
        self.assertIn("refs/work/ann/plans/main", self.server("for-each-ref", of="plans"))
        self.git(self.root, "init", "-q", "--bare", "mine.git")
        fork = self.person("fork", "cat", state=self.root / "mine.git")
        two = self.clone("fork", fork)
        self.begin(fork, two)
        self.assertIn("refs/work/cat/app/main", self.git(self.root / "mine.git", "for-each-ref"))

    def test_a_newer_state_or_a_too_old_program_is_refused(self):  # [WS-18]
        run = self.begin(self.mac, self.one)
        (self.one / ".agents").mkdir()
        (self.one / ".agents/work-sessions.json").write_text('{"least_version": "99.0"}', encoding="utf-8")
        self.assertIn("99.0", self.work(self.mac, self.one, "start", code=3))
        (self.one / ".agents/work-sessions.json").unlink()
        for text, answer, code in ((b'{"format": "work-sessions/2"}', "newer", 3), (b"not a state", "damaged", 1)):
            blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.one, input=text, env=self.mac,
                                  capture_output=True, check=True).stdout.decode().strip()
            tree = subprocess.run(["git", "mktree"], cwd=self.one, input=f"100644 blob {blob}\tstate.json\n".encode(), env=self.mac,
                                  capture_output=True, check=True).stdout.decode().strip()
            commit = self.git(self.one, "commit-tree", tree, "-m", "x", env=self.mac)
            self.git(self.one, "push", "-q", "-f", "origin", f"{commit}:refs/work/ann/app/main", env=self.mac)
            self.assertIn(answer, self.work(self.mac, self.one, "check", "--run", run, code=code))
            self.assertIn(answer, self.work(self.mac, self.one, "start", code=code))

    def test_an_unreadable_state_is_not_reported_as_empty(self):  # [WS-19, WS-51]
        self.git(self.one, "remote", "set-url", "origin", str(self.root / "gone.git"), env=self.mac)
        text = self.work(self.mac, self.one, "start", code=1)
        self.assertIn("cannot be read", text)
        self.assertNotIn("No work", text)

    def test_outside_a_repository_known_states_are_listed(self):
        self.begin(self.mac, self.one)
        self.assertIn("main: running", self.work(self.mac, self.root, "start"))
        self.git(self.root, "init", "-q", "--bare", "other.git")
        known = Path(self.mac["WORK_SESSIONS_HOME"]) / "known.json"
        known.write_text(json.dumps([str(self.root / "gone.git"), *json.loads(known.read_text(encoding="utf-8"))]), encoding="utf-8")
        text = self.work(self.mac, self.root, "start", code=1)
        self.assertIn("cannot be read", text)
        self.assertIn("main: running", text)

    def test_what_start_cannot_know_it_does_not_report_as_nothing(self):  # [WS-19]
        self.begin(self.mac, self.one)
        new = self.person("new", "ann")
        two = self.clone("new", new)
        text = self.work(new, two.parent, "start", code=1)
        self.assertNotIn("No work", text)
        self.assertIn("checkout", text)
        self.git(two, "remote", "rename", "origin", "upstream", env=new)
        self.assertIn("main: running", self.work(new, two, "start"))
        self.git(two, "remote", "add", "another", "x", env=new)
        self.git(two, "branch", "--unset-upstream", env=new)
        self.assertNotIn("No work", self.work(new, two, "start", code=1))
        wrong = self.person("wrong", "Ann Lee")
        self.work(wrong, self.clone("wrong", wrong), "start", code=3)

    def test_settings_of_the_checkout_reach_the_server(self):  # [WS-11]
        self.git(self.one, "config", f"url.{self.root}/team/.insteadOf", "short:", env=self.mac)
        self.git(self.one, "remote", "set-url", "origin", "short:app.git", env=self.mac)
        self.begin(self.mac, self.one)
        self.assertIn("main: running", self.work(self.mac, self.one, "start"))

    def test_a_home_that_cannot_be_written_is_named_at_once(self):
        self.begin(self.mac, self.one)
        (self.root / "file").write_text("x", encoding="utf-8")
        env = {**self.mac, "WORK_SESSIONS_HOME": str(self.root / "file/home")}
        self.assertIn("main: running", self.work(env, self.one, "start"))
        begun = time.monotonic()
        self.assertIn("WORK_SESSIONS_HOME", self.work(env, self.one, "take-over", "--as", "x", "--words", "go", code=1))
        self.assertLess(time.monotonic() - begun, 10)

    def test_strict_git_settings_do_not_stop_it(self):
        self.git(self.one, "config", "--global", "safe.bareRepository", "explicit", env=self.mac)
        self.git(self.one, "config", "--global", "init.defaultObjectFormat", "sha256", env=self.mac)
        self.begin(self.mac, self.one)
        self.assertIn("main: running", self.work(self.mac, self.one, "start"))

    def test_one_home_on_two_machines_is_two_places_and_the_first_is_found_again(self):  # [WS-3]
        run = self.begin(self.mac, self.one)
        self.work(self.mac, self.one, "session", "a", "--task", "t", "--run", run)
        self.work(self.mac, self.one, "new", "a", "--branch", "work/x", "--run", run)
        there = {**self.mac, "WORK_SESSIONS_PLACE": "another machine"}
        first = self.work(self.mac, self.one, "place")
        self.assertNotEqual(first, self.work(there, self.one, "place"))
        self.assertIn("in another place", self.work(there, self.one, "show"))
        self.assertNotIn("app-x", self.work(there, self.one, "clean", "--apply"))
        self.assertEqual(first, self.work(self.mac, self.one, "place"))
        self.assertIn("here, 0 file", self.work(self.mac, self.one, "show"))
        link = self.root / "link"
        try:
            link.symlink_to(self.mac["WORK_SESSIONS_HOME"], target_is_directory=True)
        except OSError:
            return
        self.assertEqual(first, self.work({**self.mac, "WORK_SESSIONS_HOME": str(link)}, self.one, "place"))

    def test_two_projects_with_the_same_last_name(self):  # [WS-17]
        self.git(self.root, "init", "-q", "--bare", "mine.git")
        env = self.person("both", "ann", state=self.root / "mine.git")
        one = self.clone("both", env)
        two = self.root / "places/both/app2"
        self.git(self.root, "clone", "-q", str(self.root / "team/app.git"), str(two), env=env)
        self.git(one, "remote", "set-url", "origin", "git@host.invalid:Team/App.git", env=env)
        self.git(two, "remote", "set-url", "origin", "git@host.invalid:group/app.git", env=env)
        run = self.begin(env, one)
        self.work(env, one, "set", "--run", run, "--state", "waiting", "--words", "change")
        text = self.work(env, two, "start")
        self.assertNotIn("Take over now", text)
        self.assertIn("team/app", text)
        self.assertIn("team/app", self.work(env, two, "take-over", "--as", "x", "--words", "go", code=3))
        self.work(env, two, "take-over", "--as", "x", "--same-project", code=3)
        self.work(env, two, "take-over", "--as", "x", "--words", "yes, the same", "--same-project")
        self.assertNotIn("begun for", self.work(env, two, "start"))
        self.git(one, "remote", "set-url", "origin", "git@host.invalid:team/app.git", env=env)
        self.assertNotIn("begun for", self.work(env, one, "start"))

    def test_a_branch_without_the_settings_finds_the_same_state(self):  # [WS-11, WS-19]
        self.git(self.one, "branch", "old", env=self.mac)
        (self.one / ".agents").mkdir()
        (self.one / ".agents/work-sessions.json").write_text('{"state_repository": "plans"}', encoding="utf-8")
        run = self.begin(self.mac, self.one)
        old = self.root / "old"
        self.git(self.one, "worktree", "add", "-q", str(old), "old", env=self.mac)
        self.assertIn(run, self.work(self.mac, old, "start"))
        self.commit(self.one, "settings", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
        other = self.person("fresh", "ann")
        two = self.clone("fresh", other)
        self.git(two, "switch", "-q", "--detach", "HEAD~1", env=other)
        self.assertFalse((two / ".agents").exists())
        self.assertIn(run, self.work(other, two, "start"))

    def test_a_checkout_older_than_the_settings(self):  # [WS-19]
        for name, how in (("late", ()), ("narrow", ("--single-branch", "-b", "old"))):
            self.server("branch", "-f", "old", "main") if name == "late" else None
            env = self.person(name, "ann")
            if name == "late":
                late = self.clone(name, env)
                (self.one / ".agents").mkdir()
                (self.one / ".agents/work-sessions.json").write_text('{"state_repository": "plans"}', encoding="utf-8")
                self.commit(self.one, "settings", self.mac)
                self.git(self.one, "push", "-q", "origin", "main", env=self.mac)
                self.begin(self.mac, self.one)
            else:
                late = self.root / "places" / name
                self.git(self.root, "clone", "-q", *how, str(self.root / "team/app.git"), str(late), env=env)
            with self.subTest(name):
                text = self.work(env, late, "start")
                self.assertIn("main: running", text)
                self.assertIn("older than", text)
                self.assertIn("older than", self.work(env, late, "take-over", "--as", "x", "--new", "--confirm-visible", code=3))

    def test_nothing_saved_names_the_other_known_repositories(self):  # [WS-19]
        plans = self.clone("mac", self.mac, of="plans")
        self.git(plans, "commit", "-q", "--allow-empty", "-m", "x", env=self.mac)
        self.begin(self.mac, plans)
        self.assertRegex(self.work(self.mac, self.one, "start"), r"(?s)No work is saved in team/app.*team/plans")

    def test_a_take_over_that_arrived_is_reported(self):  # [WS-13]
        if os.name == "nt" or os.geteuid() == 0:
            self.skipTest("this account may write everywhere")
        self.begin(self.mac, self.one)
        home = Path(self.mac["WORK_SESSIONS_HOME"])
        (home / "known.json").unlink()
        folders = [Path(top) for top, _, _ in os.walk(home)]
        for one in folders:
            one.chmod(0o555)
        (home / "lock").chmod(0o444)
        try:
            self.assertIn("main.2.", self.work(self.mac, self.one, "take-over", "--as", "x", "--words", "go"))
        finally:
            for one in folders:
                one.chmod(0o755)

    def test_the_coordinator_can_save_at_once(self):  # [WS-15]
        run = self.begin(self.mac, self.one)
        self.work(self.mac, self.one, "save", "coordinator", self.note("the plan"), "--run", run)
        self.assertIn("the plan", self.work(self.mac, self.one, "show", "coordinator"))

    def test_notes_come_from_the_input_too(self):  # [WS-15]
        run = self.begin(self.mac, self.one)
        for text, code in (("the pl\u00e4n", 0), ("", 3)):
            done = subprocess.run([sys.executable, str(PROGRAM), "save", "coordinator", "-", "--run", run], cwd=self.one, env=self.mac,
                                  input=text.encode(), capture_output=True)
            self.assertEqual(code, done.returncode, done.stderr)
        self.assertIn("the pl\u00e4n", self.work(self.mac, self.one, "show", "coordinator"))

    def test_a_stream_beside_the_run_must_be_the_same(self):
        run = self.begin(self.mac, self.one)
        self.work(self.mac, self.one, "check", "--run", run, "--stream", "main")
        self.assertIn("docs", self.work(self.mac, self.one, "check", "--run", run, "--stream", "docs", code=3))

    def test_work_under_another_name_is_no_quiet_nothing(self):  # [WS-19]
        self.begin(self.mac, self.one)
        (self.one / ".agents").mkdir()
        (self.one / ".agents/work-sessions.json").write_text('{"project": "app-fork"}', encoding="utf-8")
        self.assertIn("Ask the user", self.work(self.mac, self.one, "start"))
        blob = self.git(self.one, "rev-parse", "HEAD", env=self.mac)
        self.server("update-ref", "-d", "refs/work/ann/app/main")
        self.server("update-ref", "refs/work/ann/old", blob)
        self.assertNotIn("No work is saved", self.work(self.mac, self.one, "start"))

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "this account may write everywhere")
    def test_a_store_that_can_only_be_read(self):  # [WS-19]
        self.begin(self.mac, self.one)
        store = Path(self.mac["WORK_SESSIONS_HOME"]) / "store"
        shutil.rmtree(store)
        self.work(self.mac, self.one, "start")
        folders = [Path(top) for top, _, _ in os.walk(store)]
        self.work(self.mac, self.one, "set", "--state", "waiting", "--words", "x", "--run", self.run_of(self.work(self.mac, self.one, "start")))
        shutil.rmtree(store)
        self.git(self.root, "init", "-q", "--bare", str(folders[1]))
        folders = [Path(top) for top, _, _ in os.walk(store)]
        for one in folders:
            one.chmod(0o555)
        try:
            self.assertIn("main: waiting", self.work(self.mac, self.one, "start"))
        finally:
            for one in folders:
                one.chmod(0o755)

    def test_settings_of_the_caller_stay(self):  # [WS-11]
        self.git(self.one, "config", "http.version", "HTTP/2", env=self.mac)
        self.git(self.one, "remote", "set-url", "origin", "short:app.git", env=self.mac)
        env = {**self.mac, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{self.root}/team/.insteadOf", "GIT_CONFIG_VALUE_0": "short:"}
        self.begin(env, self.one)


class WithSessions(Case):
    def setUp(self):
        super().setUp()
        self.mac = self.person("mac", "ann")
        self.one = self.clone("mac", self.mac)
        self.run_name = self.begin(self.mac, self.one)
        for name in ("a", "b"):
            self.session(name, "--task", "t")

    def session(self, name, *more):
        self.work(self.mac, self.one, "session", name, *more, "--run", self.run_name)

    def new(self, session="a", branch="work/x"):
        self.work(self.mac, self.one, "new", session, "--branch", branch, "--run", self.run_name)
        return self.one.parent / f"app-{branch.split('/')[-1]}"

    def copy(self, session="a", days=1):
        self.work(self.mac, self.one, "copy", session, "--purpose", "review", "--days", days, "--run", self.run_name)
        return next((k, Path(e["path"])) for k, e in self.registry(self.mac).items() if e["kind"] == "copy")

    def settings(self, **entries):
        (self.one / ".agents").mkdir(exist_ok=True)
        (self.one / ".agents/work-sessions.json").write_text(json.dumps(entries), encoding="utf-8")
        self.commit(self.one, "settings", self.mac)
        self.git(self.one, "push", "-q", "origin", "main", env=self.mac)

    def done(self, session="a"):
        self.session(session, "--status", "done")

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


class Worktrees(WithSessions):
    def test_the_same_folder_name_in_another_place_is_not_here(self):  # [WS-20]
        folder = self.new()
        self.assertTrue(folder.is_dir())
        (folder / "new.txt").write_text("x", encoding="utf-8")
        self.assertRegex(self.work(self.mac, self.one, "show"), r"app-x .*here, 1 file")
        other = self.person("other", "ann")
        two = self.clone("other", other)
        self.git(two, "worktree", "add", "-q", "-b", "work/x", "../app-x", env=other)
        text = self.work(other, two, "show")
        self.assertNotIn("here,", text)
        self.assertRegex(text, r"app-x .*in another place")

    def test_a_worktree_belongs_to_one_session(self):  # [WS-21]
        folder = self.new()
        self.assertIn("session a", self.work(self.mac, self.one, "adopt", "b", folder, "--run", self.run_name, code=3))
        docs = self.begin(self.mac, self.one, "--stream", "docs")
        self.work(self.mac, self.one, "session", "c", "--task", "t", "--run", docs)
        self.work(self.mac, self.one, "adopt", "c", folder, "--run", docs, code=3)
        self.work(self.mac, self.one, "adopt", "a", folder, "--run", self.run_name)
        self.done()
        self.work(self.mac, self.one, "adopt", "b", folder, "--run", self.run_name)
        self.assertRegex(self.work(self.mac, self.one, "show"), r"(?s)b \[active\].*app-x")
        self.assertEqual(1, len(self.registry(self.mac)))
        self.assertRegex(self.clean("--apply"), "session b is active")

    def test_an_adopted_copy_is_no_copy_any_more(self):  # [WS-21, WS-31]
        _, folder = self.copy(days=0)
        self.git(folder, "switch", "-qc", "good", env=self.mac)
        self.work(self.mac, self.one, "adopt", "b", folder, "--run", self.run_name)
        self.clean("--apply")
        self.assertTrue(folder.exists())

    def test_an_existing_branch_comes_from_the_server_and_is_never_old(self):
        other_env = self.person("other", "ann")
        other = self.clone("other", other_env)
        self.git(other, "switch", "-qc", "work/far", env=other_env)
        for text in ("one", "two"):
            (other / "far.txt").write_text(text, encoding="utf-8")
            self.commit(other, text, other_env)
            self.git(other, "push", "-q", "origin", "work/far", env=other_env)
            if text == "one":
                self.git(self.one, "fetch", "-q", env=self.mac)
                self.git(self.one, "branch", "-q", "work/far", "origin/work/far", env=self.mac)
        self.assertEqual("two", (self.new(branch="work/far") / "far.txt").read_text(encoding="utf-8"))
        self.git(self.one, "branch", "-q", "work/split", "main", env=self.mac)
        folder = self.one.parent / "tmp"
        self.git(self.one, "worktree", "add", "-q", str(folder), "work/split", env=self.mac)
        (folder / "s.txt").write_text("mine", encoding="utf-8")
        self.commit(folder, "mine", self.mac)
        self.git(self.one, "worktree", "remove", str(folder), env=self.mac)
        self.git(other, "push", "-q", "origin", "work/far:work/split", env=other_env)
        self.assertIn("both", self.work(self.mac, self.one, "new", "a", "--branch", "work/split", "--run", self.run_name, code=3))

    def test_a_failure_leaves_no_folder_and_no_record(self):
        hook = self.root / "team/app.git/hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self.work(self.mac, self.one, "new", "a", "--branch", "work/x", "--run", self.run_name, code=1)
        self.assertFalse((self.one.parent / "app-x").exists())
        self.assertEqual("main", self.git(self.one, "branch", "--format=%(refname:short)", env=self.mac))
        self.assertEqual({}, self.registry(self.mac))

    def test_a_copy_is_a_detached_worktree_that_is_only_recorded_here(self):  # [WS-22]
        key, folder = self.copy()
        self.assertEqual("", self.git(folder, "branch", "--show-current", env=self.mac))
        self.assertEqual([], [t for s in json.loads(self.server("show", "refs/work/ann/app/main:state.json"))["sessions"] for t in s["worktrees"]])
        self.assertRegex(self.clean("--apply"), "in use until")
        self.assertTrue(folder.exists())
        self.work(self.mac, self.one, "finish", key)
        self.clean("--apply")
        self.assertFalse(folder.exists())

    def test_the_way_there_and_back(self):  # [WS-26]
        folder = self.new()
        (folder / "loose.txt").write_text("x", encoding="utf-8")
        other = self.person("other", "ann")
        two = self.clone("other", other)
        run = self.run_of(self.work(other, two, "take-over", "--as", "y", "--words", "I am at the other machine"))
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        self.work(other, two, "new", "a", "--branch", "work/x", "--run", run)
        there = two.parent / "app-x"
        (there / "more.txt").write_text("x", encoding="utf-8")
        self.commit(there, "more", other)
        self.git(there, "push", "-q", "origin", "work/x", env=other)
        text = self.work(self.mac, self.one, "show")
        self.assertRegex(text, r"app-x .*here, 1 file")
        self.assertRegex(text, r"the server has commits that are not here")
        self.assertRegex(text, r"went on later in")
        self.git(folder, "pull", "-q", "origin", "work/x", env=self.mac)
        run = self.run_of(self.work(self.mac, self.one, "take-over", "--as", "z", "--words", "back"))
        self.work(self.mac, self.one, "adopt", "a", folder, "--run", run)
        line = next(line for line in self.work(self.mac, self.one, "show").splitlines() if "here," in line)
        self.assertNotIn("not here", line)
        self.assertNotIn("later", line)

    def test_a_branch_of_the_server_that_this_clone_does_not_follow(self):  # [WS-24]
        folder = self.new(branch="work/far")
        (folder / "far.txt").write_text("far", encoding="utf-8")
        self.commit(folder, "far", self.mac)
        self.git(folder, "push", "-q", "origin", "work/far", env=self.mac)
        env = self.person("narrow", "ann")
        two = self.root / "places/narrow/app"
        two.parent.mkdir(parents=True)
        self.git(self.root, "clone", "-q", "--single-branch", str(self.root / "team/app.git"), str(two), env=env)
        run = self.run_of(self.work(env, two, "take-over", "--as", "y", "--words", "go"))
        self.assertIn("from the server", self.work(env, two, "new", "a", "--branch", "work/far", "--run", run))
        self.assertTrue((two.parent / "app-far/far.txt").exists())

    def test_finished_work(self):  # [WS-16]
        def set_(code=0):
            return self.work(self.mac, self.one, "set", "--state", "finished", "--run", self.run_name, code=code)
        self.assertIn("a, b", set_(code=3))
        folder = self.new()
        self.done("a")
        self.done("b")
        self.done("coordinator")
        self.assertIn("here", self.work(self.mac, self.one, "show"))
        self.clean("--apply")
        self.assertFalse(folder.exists())
        self.assertNotIn("use its branch", self.work(self.mac, self.one, "show"))
        set_()
        self.assertRegex(self.work(self.mac, self.one, "start"), "(?s)main: finished.*Nothing is left to do")
        self.work(self.mac, self.one, "new", "a", "--branch", "work/y", "--run", self.run_name, code=3)
        self.work(self.mac, self.one, "take-over", "--as", "x", code=3)
        self.work(self.mac, self.one, "take-over", "--as", "x", "--words", "one more option")
        self.assertIn("coordinator [active]", self.work(self.mac, self.one, "show"))

    def test_a_rewritten_branch_is_not_called_newer(self):  # [WS-26]
        folder = self.new()
        (folder / "b.txt").write_text("b", encoding="utf-8")
        self.commit(folder, "b", self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        two = self.clone("other", self.person("other", "ann"))
        env = self.seed_env
        self.git(two, "switch", "-q", "work/x", env=env)
        self.git(two, "commit", "-q", "--amend", "-m", "rewritten", env=env)
        self.git(two, "push", "-q", "--force", "origin", "work/x", env=env)
        text = self.work(self.mac, self.one, "show")
        self.assertIn("commits that are not here", text)
        self.assertNotIn("newer", text)
        self.git(folder, "fetch", "-q", env=self.mac)
        self.assertIn("both have commits", self.work(self.mac, self.one, "show"))

    def test_a_safety_copy_comes_back_as_it_was(self):  # [WS-28]
        folder = self.new()
        (folder / "a.txt").write_text("first\n", encoding="utf-8")
        self.commit(folder, "before the rebase", self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        old = self.git(folder, "rev-parse", "HEAD", env=self.mac)
        self.git(folder, "commit", "-q", "--amend", "-m", "after the rebase", env=self.mac)
        (folder / "a.txt").write_text("later\n", encoding="utf-8")
        (folder / "notes").mkdir()
        (folder / "notes/n.txt").write_text("forced", encoding="utf-8")
        self.git(folder, "add", "-f", "notes/n.txt", env=self.mac)
        text = self.work(self.mac, folder, "safety-copy", "x")
        text = self.work(self.mac, folder, "safety-copy", "x", "--push", re.search(r"--push ([0-9a-f]+)", text)[1])
        ref = re.search(r"refs/archive/\S+", text)[0]
        env = self.person("other", "ann")
        two = self.clone("other", env)
        run = self.run_of(self.work(env, two, "take-over", "--as", "y", "--words", "go"))

        def back(branch="work/x", copy=ref, code=0):
            return self.work(env, two, "new", "a", "--branch", branch, "--safety-copy", copy, "--run", run, code=code)
        self.assertIn("refs/archive", back(copy="refs/heads/work/x", code=3))
        self.assertIn("does not have", back(copy=ref + "y", code=3))
        self.git(two, "branch", "work/x", "main", env=env)
        self.assertIn(old, back())
        there = two.parent / "app-x"
        self.assertEqual("after the rebase", self.git(there, "log", "-1", "--format=%s", env=env))
        self.assertEqual("later\n", (there / "a.txt").read_text(encoding="utf-8"))
        self.assertEqual({"a.txt", "notes/n.txt"}, set(self.git(there, "diff", "--name-only", "HEAD", env=env).split()))
        self.git(two, "switch", "-qc", "work/own", env=env)
        self.git(two, "commit", "-q", "--allow-empty", "-m", "own", env=env)
        self.git(two, "switch", "-q", "main", env=env)
        self.assertIn("work/own-2", back("work/own", code=3))
        self.assertFalse((two.parent / "app-own").exists())

    def copied(self, *after):
        """A worktree with one commit and one loose file, in a safety copy that a second place can get."""
        folder = self.new()
        (folder / "a.txt").write_text("first\n", encoding="utf-8")
        self.commit(folder, "own work", self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        (folder / "wip.txt").write_text("wip", encoding="utf-8")
        listed = re.search(r"--push ([0-9a-f]+)", self.work(self.mac, folder, "safety-copy", "x"))[1]
        ref = re.search(r"refs/archive/\S+", self.work(self.mac, folder, "safety-copy", "x", "--push", listed))[0]
        env = self.person("other", "ann")
        two = self.clone("other", env)
        run = self.run_of(self.work(env, two, "take-over", "--as", "y", "--words", "go"))
        return folder, env, two, ("new", "a", "--branch", "work/x", "--safety-copy", ref, "--run", run)

    def test_a_failure_leaves_no_branch_on_the_unfinished_commit(self):  # [WS-25, WS-28]
        _, env, two, command = self.copied()
        hook = two / ".git/hooks/post-checkout"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        for before in ("", self.git(two, "rev-parse", "HEAD", env=env)):
            if before:
                self.git(two, "branch", "work/x", before, env=env)
            self.work(env, two, *command, code=1)
            self.assertEqual(before, self.git(two, "for-each-ref", "--format=%(objectname)", "refs/heads/work/x", env=env))
            self.assertFalse((two.parent / "app-x").exists())
        hook.unlink()
        self.work(env, two, *command)
        self.assertEqual("own work", self.git(two, "log", "-1", "--format=%s", "work/x", env=env))
        self.assertEqual("wip.txt", self.git(two.parent / "app-x", "diff", "--cached", "--name-only", env=env))

    def test_a_commit_of_another_session_in_between_stays_on_its_branch(self):  # [WS-25]
        _, env, two, command = self.copied()
        self.git(two, "worktree", "add", "-q", "--no-track", "-b", "work/x", "../other", "origin/work/x~1", env=env)
        there = two.parent / "other"
        self.assertIn("in use in another worktree", self.work(env, two, *command, code=3))

        def another(*args, look=work.from_copy):
            found = look(*args)
            self.git(there, "commit", "-q", "--allow-empty", "-m", "of the other session", env=env)
            return found

        def later(main, *args):
            self.git(main, "update-ref", "refs/heads/work/x", self.git(there, "rev-parse", "HEAD", env=env), env=env)
            raise RuntimeError("stopped")
        with mock.patch.object(work, "from_copy", another):
            self.assertNotEqual(0, self.inside(env, two, *command)[0])
        mine = self.git(there, "rev-parse", "HEAD", env=env)
        self.assertEqual("of the other session", self.git(two, "log", "-1", "--format=%s", "work/x", env=env))
        self.git(there, "switch", "-q", "--detach", env=env)
        self.git(two, "branch", "-f", "work/x", "origin/work/x~1", env=env)
        with mock.patch.object(work, "made", later):
            self.assertNotEqual(0, self.inside(env, two, *command)[0])
        self.assertEqual(mine, self.git(two, "rev-parse", "work/x", env=env))
        self.assertFalse((two.parent / "app-x").exists())

    def test_files_that_git_calls_changed_in_a_fresh_checkout_come_back(self):  # [WS-28]
        (self.one / "m.txt").write_bytes(b"a\r\nb\r\n")
        self.git(self.one, "add", "m.txt", env=self.mac)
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

    def test_work_that_went_on_after_the_copy_is_not_called_a_rebase(self):  # [WS-28]
        folder, env, two, command = self.copied()
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "later work of another session", env=self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        text = self.work(env, two, *command)
        self.assertIn("went on", text)
        self.assertNotIn("force", text)

    def test_show_knows_before_a_fetch_that_both_have_commits(self):  # [WS-26]
        folder, env, two, _ = self.copied()
        self.git(two, "switch", "-q", "work/x", env=env)
        self.git(two, "commit", "-q", "--allow-empty", "-m", "there", env=env)
        self.git(two, "push", "-q", "origin", "work/x", env=env)
        self.assertNotIn("both have", self.work(self.mac, self.one, "show"))
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "here", env=self.mac)
        self.assertIn("both have", self.work(self.mac, self.one, "show"))

    def test_finished_work_gets_no_session_without_a_take_over(self):  # [WS-16]
        self.done("a")
        self.done("b")
        self.work(self.mac, self.one, "set", "--state", "finished", "--run", self.run_name)
        self.done("coordinator")
        for change in (("c", "--task", "more"), ("a", "--status", "active")):
            self.assertIn("take over", self.work(self.mac, self.one, "session", *change, "--run", self.run_name, code=3))

    def test_bad_settings_of_a_second_repository_leave_nothing(self):  # [WS-25]
        plans = self.clone("mac", self.mac, of="plans")
        (plans / ".agents").mkdir()
        (plans / ".agents/work-sessions.json").write_text('{"least_version": "99"}', encoding="utf-8")
        self.commit(plans, "settings", self.mac)
        self.work(self.mac, self.one, "new", "a", "--branch", "work/p", "--repo", plans, "--run", self.run_name, code=3)
        self.work(self.mac, self.one, "copy", "a", "--purpose", "p", "--repo", plans, "--run", self.run_name, code=3)
        self.assertFalse((plans.parent / "plans-p").exists())
        self.assertEqual("", self.git(plans, "branch", "--list", "work/p", env=self.mac))
        self.assertEqual(1, len(self.git(plans, "worktree", "list", env=self.mac).splitlines()))

    def test_a_copy_says_that_it_lacks_loose_files(self):  # [WS-22]
        copy = ("copy", "a", "--purpose", "review", "--run", self.run_name)
        self.assertNotIn("without a commit", self.work(self.mac, self.one, *copy))
        (self.one / "loose.txt").write_text("x", encoding="utf-8")
        self.assertIn("without a commit", self.work(self.mac, self.one, *copy))

    def test_a_branch_that_was_never_pushed_is_not_replaced_by_an_empty_one(self):  # [WS-24]
        self.new()
        env = self.person("other", "ann")
        two = self.clone("other", env)
        run = self.run_of(self.work(env, two, "take-over", "--as", "y", "--words", "go"))
        self.assertIn("only in", self.work(env, two, "new", "a", "--branch", "work/x", "--run", run, code=3))
        self.assertFalse((two.parent / "app-x").exists())
        self.assertIn("new branch", self.work(env, two, "new", "a", "--branch", "work/x", "--base", "main", "--run", run))

    def test_a_worktree_that_was_deleted_by_hand(self):  # [WS-25]
        folder = self.new()
        shutil.rmtree(folder)
        text = self.work(self.mac, self.one, "new", "a", "--branch", "work/x", "--run", self.run_name, code=3)
        self.assertIn(f"git worktree remove", text)
        self.assertNotIn("prune", text)
        self.assertFalse(folder.exists())
        self.git(self.one, "worktree", "remove", str(folder), env=self.mac)
        self.new()

    def test_a_failure_does_not_touch_the_folder_of_another_session(self):  # [WS-25]
        bring = work.bring

        def slow(*args):
            if args[2] == "fix/login":
                self.new("a", "feat/login")
                (self.one.parent / "app-login/loose.txt").write_text("x", encoding="utf-8")
            return bring(*args)
        with mock.patch.object(work, "bring", slow):
            code, text = self.inside(self.mac, self.one, "new", "b", "--branch", "fix/login", "--run", self.run_name)
        self.assertEqual(3, code, text)
        self.assertTrue((self.one.parent / "app-login/loose.txt").exists())
        self.assertEqual("", self.git(self.one, "branch", "--list", "fix/login", env=self.mac))

    def test_a_failure_does_not_delete_the_branch_of_another_session(self):  # [WS-25]
        bring = work.bring

        def slow(*args):
            self.git(self.one, "branch", "work/x", env=self.mac)
            self.git(self.one, "commit", "-q", "--allow-empty", "-m", "x", env=self.mac)
            return bring(*args)
        with mock.patch.object(work, "bring", slow), mock.patch.object(work, "record", side_effect=RuntimeError("no")):
            self.assertEqual(1, self.inside(self.mac, self.one, "new", "b", "--branch", "work/x", "--run", self.run_name)[0])
        self.assertIn("work/x", self.git(self.one, "branch", "--list", "work/x", env=self.mac))

    def test_the_same_branch_name_in_two_repositories(self):  # [WS-27]
        plans = self.clone("mac", self.mac, of="plans")
        self.git(plans, "commit", "-q", "--allow-empty", "-m", "x", env=self.mac)
        self.new()
        self.work(self.mac, self.one, "new", "a", "--branch", "work/x", "--repo", plans, "--run", self.run_name)
        there = plans.parent / "plans-x"
        self.work(self.mac, there, "save", "a", self.note("from there"), "--run", self.run_name)
        self.work(self.mac, there, "check", "--run", self.run_name)
        self.assertIn("main: running", self.work(self.mac, there, "start"))

    def test_a_worktree_in_a_second_repository(self):  # [WS-20]
        plans = self.clone("mac", self.mac, of="plans")
        self.git(plans, "commit", "-q", "--allow-empty", "-m", "x", env=self.mac)
        self.work(self.mac, self.one, "new", "a", "--branch", "work/p", "--repo", plans, "--run", self.run_name)
        self.assertRegex(self.work(self.mac, self.one, "show"), r"plans-p .*here, 0 file")

    @unittest.skipIf(os.name == "nt", "needs a shell script")
    def test_a_hook_that_fails_leaves_nothing(self):  # [WS-25]
        hook = self.one / ".git/hooks/post-checkout"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\ntouch made\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self.work(self.mac, self.one, "new", "a", "--branch", "work/x", "--run", self.run_name, code=1)
        self.work(self.mac, self.one, "copy", "a", "--purpose", "x", "--run", self.run_name, code=1)
        self.assertEqual("", self.git(self.one, "branch", "--list", "work/x", env=self.mac))
        self.assertEqual(1, len(self.git(self.one, "worktree", "list", env=self.mac).splitlines()))

    def test_days_are_not_negative(self):  # [WS-22]
        self.work(self.mac, self.one, "copy", "a", "--purpose", "x", "--days", "-1", "--run", self.run_name, code=3)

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
        out = self.work(self.mac, self.one, "new", "a", "--branch", "work/x", "--run", self.run_name)
        shared = self.one.parent / "app-x/data"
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
        self.work(self.mac, folder, "new", "a", "--branch", "work/s", "--repo", "sub", "--run", self.run_name, code=3)


class Cleaning(WithSessions):
    def test_a_finished_worktree_goes_only_with_apply_and_its_branch_stays(self):  # [WS-31, WS-33, WS-34]
        folder = self.new()
        (folder / "node_modules").mkdir()
        (folder / "node_modules/x.js").write_text("x", encoding="utf-8")
        self.assertRegex(self.clean("--apply"), r"app-x.*active")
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
            self.assertIn("sub", self.work(self.mac, folder, "safety-copy", "x", code=3))

        self.done()
        (sub / "new.txt").write_text("x", encoding="utf-8")
        stays()
        (sub / "new.txt").unlink()
        (sub / "p.txt").write_text("loose", encoding="utf-8")
        self.commit(sub, "loose", self.mac)
        self.git(sub, "switch", "-qc", "inner", env=self.mac)
        self.git(sub, "switch", "-q", "--detach", recorded, env=self.mac)
        stays()
        text = self.work(self.mac, sub, "safety-copy", "inner")
        self.git(sub, "switch", "-q", "inner", env=self.mac)
        text = self.work(self.mac, sub, "safety-copy", "inner")
        self.work(self.mac, sub, "safety-copy", "inner", "--push", re.search(r"--push ([0-9a-f]+)", text)[1])
        self.git(sub, "switch", "-q", "--detach", recorded, env=self.mac)
        self.work(self.mac, folder, "safety-copy", "x")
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
        self.work(self.mac, folder, "safety-copy", "x")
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
        self.git(sub, "update-ref", "refs/archive/ann/2026-01-01/x", "HEAD", env=self.mac)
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
        self.assertNotIn("far", self.work(self.mac, folder, "safety-copy", "x"))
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
        self.assertIn("x.nb", self.work(self.mac, folder, "safety-copy", "x"))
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
        text = self.work(self.mac, folder, "safety-copy", "x")
        self.assertRegex(text, r"(?s)does not have these parts:\s+x.nb")
        self.work(self.mac, folder, "safety-copy", "x", "--push", re.search(r"--push ([0-9a-f]+)", text)[1])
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
        text = self.work(self.mac, folder, "safety-copy", "x")
        self.work(self.mac, folder, "safety-copy", "x", "--push", re.search(r"--push ([0-9a-f]+)", text)[1])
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
        self.work(self.mac, self.one, "new", "a", "--branch", "work/x", "--folder", folder, "--run", self.run_name)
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
        self.assertRegex(self.work(self.mac, self.one, "show"), "moved, here")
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
        text = self.work(self.mac, folder, "safety-copy", "x")
        self.work(self.mac, folder, "safety-copy", "x", "--push", re.search(r"--push ([0-9a-f]+)", text)[1])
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
        self.assertRegex(self.work(self.mac, folder, "safety-copy", "x", code=3), "sub")
        self.done()
        self.assertRegex(self.clean("--apply"), "stays")
        self.assertTrue((folder / "sub/loose.txt").exists())

    def test_a_safety_copy_refuses_a_filled_submodule_that_is_not_in_use(self):  # [WS-43]
        self.assertRegex(self.work(self.mac, self.own_submodule(), "safety-copy", "x", code=3), "sub")

    def test_a_new_submodule_is_saved_when_its_server_has_it(self):  # [WS-40, WS-43]
        self.fill_plans()
        folder = self.new()
        self.git(folder, "submodule", "add", "-q", str(self.root / "team/plans.git"), "lib", env=self.mac)
        self.assertRegex(self.work(self.mac, folder, "safety-copy", "x"), r"A\s+lib")
        (folder / "lib/loose.txt").write_text("x", encoding="utf-8")
        self.assertIn("lib", self.work(self.mac, folder, "safety-copy", "x", code=3))

    def test_a_submodule_that_git_ignores_is_saved_with_its_commit(self):  # [WS-40]
        self.fill_plans()
        folder = self.with_submodule()
        self.git(folder, "config", "-f", ".gitmodules", "submodule.sub.ignore", "all", env=self.mac)
        self.commit(folder, "ignore", self.mac)
        self.git(folder, "push", "-q", "origin", "work/x", env=self.mac)
        sub = folder / "sub"
        self.git(sub, "commit", "-q", "--allow-empty", "-m", "newer", env=self.mac)
        self.git(sub, "push", "-q", "origin", "HEAD:main", env=self.mac)
        listed = re.search(r"--push ([0-9a-f]+)", self.work(self.mac, folder, "safety-copy", "x"))[1]
        ref = re.search(r"refs/archive/\S+", self.work(self.mac, folder, "safety-copy", "x", "--push", listed))[0]
        self.assertEqual(self.git(sub, "rev-parse", "HEAD", env=self.mac), self.git(folder, "rev-parse", f"{ref}:sub", env=self.mac))

    def test_a_folder_that_git_still_knows_keeps_its_record(self):  # [WS-31]
        folder = self.new()
        self.done()
        folder.rename(self.root / "away")
        text = self.clean("--apply")
        self.assertIn("worktree remove", text)
        (self.root / "away").rename(folder)
        self.assertIn("here", self.work(self.mac, self.one, "show"))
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
        self.work(self.mac, self.one, "adopt", "a", tree, "--run", self.run_name)
        self.done()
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
        listed = self.work(self.mac, folder, "safety-copy", "x")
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

    def saved(self, folder):
        listed = re.search(r"--push ([0-9a-f]+)", self.work(self.mac, folder, "safety-copy", "x"))[1]
        self.work(self.mac, folder, "safety-copy", "x", "--push", listed)
        self.done()
        return self.clean("--apply")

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
        self.work(self.mac, self.one, "adopt", "a", self.one, "--run", self.run_name)
        self.done()
        self.assertRegex(self.clean("--apply"), r"main checkout")
        self.assertTrue(self.one.exists())

    def test_nothing_goes_when_the_state_cannot_be_read_or_does_not_know_the_session(self):  # [WS-32]
        folder = self.new()
        self.done()
        (self.root / "team/app.git").rename(self.root / "team/away.git")
        self.assertRegex(self.clean("--apply"), r"cannot be read")
        (self.root / "team/away.git").rename(self.root / "team/app.git")
        self.server("update-ref", "-d", "refs/work/ann/app/main")
        self.begin(self.mac, self.one)
        self.assertRegex(self.clean("--apply"), r"not in the state")
        self.assertTrue(folder.exists())

    def test_the_user_can_switch_on_automatic_clean_up_and_a_project_cannot(self):  # [WS-33]
        folder = self.new()
        self.done()
        self.settings(autoclean=True)
        self.git(self.one, "config", "work.autoclean", "true", env=self.mac)
        self.work(self.mac, self.one, "save", "b", self.note(), "--run", self.run_name)
        self.assertTrue(folder.exists())
        self.git(self.one, "config", "--global", "work.autoclean", "true", env=self.mac)
        self.work(self.mac, self.one, "save", "b", self.note(), "--run", self.run_name)
        self.assertFalse(folder.exists())


class SafetyCopy(Case):
    def setUp(self):
        super().setUp()
        self.mac = self.person("mac", "ann")
        self.one = self.clone("mac", self.mac)

    def push(self, *more, code=0, name="topic"):
        listed = self.work(self.mac, self.one, "safety-copy", name, *more)
        return self.work(self.mac, self.one, "safety-copy", name, *more, "--push", re.search(r"--push ([0-9a-f]+)", listed)[1], code=code)

    def published(self):
        listed = self.git(self.one, "ls-remote", "origin", "refs/archive/*", env=self.mac)
        return listed.split()[1] if listed else ""

    def test_the_list_hides_nothing_that_is_published(self):  # [WS-41]
        mac, one = self.mac, self.one
        for name, value in (("log.showRoot", "false"), ("diff.ignoreSubmodules", "all")):
            self.git(one, "config", name, value, env=mac)
        self.git(one, "switch", "-q", "--orphan", "work/root", env=mac)
        (one / "secret.txt").write_text("s", encoding="utf-8")
        self.git(one, "add", "secret.txt", env=mac)
        self.git(one, "commit", "-qm", "first\n\ntoken=abc123", env=mac)
        text = self.work(mac, one, "safety-copy", "x")
        self.assertIn("secret.txt", text)
        self.assertIn("token=abc123", text)
        real = self.git(one, "rev-parse", "HEAD", env=mac)
        harmless = self.git(one, "commit-tree", "origin/main^{tree}", "-m", "harmless", env=mac)
        self.git(one, "replace", real, harmless, env=mac)
        text = self.work(mac, one, "safety-copy", "x")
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
        text = self.work(self.mac, self.one, "safety-copy", "topic")
        for name in ("a.txt", "ünï code.txt", "notes/forced.md"):
            self.assertIn(name, text)
        self.assertEqual("", self.published())
        self.push()
        ref = self.published()
        self.assertRegex(ref, r"^refs/archive/ann/\d{4}-\d\d-\d\d/topic$")
        for name, content in (("a.txt", "later"), ("ünï code.txt", "new"), ("notes/forced.md", "forced")):
            self.assertEqual(content, self.server("show", f"{ref}:{name}"))
        self.assertEqual(before, look())
        self.assertIn("exists", self.push(code=3))

    def test_what_changed_after_the_list_is_not_published(self):  # [WS-41]
        listed = self.work(self.mac, self.one, "safety-copy", "topic")
        (self.one / ".env").write_text("secret", encoding="utf-8")
        self.work(self.mac, self.one, "safety-copy", "topic", "--push", re.search(r"--push ([0-9a-f]+)", listed)[1], code=3)
        self.assertEqual("", self.published())

    def test_a_file_that_is_left_out_is_not_published(self):  # [WS-41]
        (self.one / "secret.txt").write_text("secret", encoding="utf-8")
        self.git(self.one, "add", "secret.txt", env=self.mac)
        self.work(self.mac, self.one, "safety-copy", "topic", "--leave-out", "secrets.txt", code=3)
        self.work(self.mac, self.one, "safety-copy", "topic", "--leave-out", "Secret.txt", code=3)
        (self.one / "secrets").mkdir()
        (self.one / "secrets/key").write_text("secret", encoding="utf-8")
        self.git(self.one, "add", "secrets/key", env=self.mac)
        self.push("--leave-out", "secret.txt", "--leave-out", "secrets")
        self.assertNotIn("secret", self.server("ls-tree", "-r", "--name-only", self.published()))
        self.commit(self.one, "with secrets", self.mac)
        self.assertIn("commit", self.work(self.mac, self.one, "safety-copy", "two", "--leave-out", "secrets", code=3))

    def test_the_list_is_about_the_server_that_gets_the_copy(self):  # [WS-41]
        self.git(self.root, "init", "-q", "--bare", "private.git")
        self.git(self.one, "remote", "add", "private", str(self.root / "private.git"), env=self.mac)
        self.git(self.one, "switch", "-qc", "topic", env=self.mac)
        (self.one / "key.txt").write_text("secret", encoding="utf-8")
        self.commit(self.one, "key", self.mac)
        self.git(self.one, "push", "-q", "private", "topic", env=self.mac)
        text = self.work(self.mac, self.one, "safety-copy", "topic")
        self.assertIn("key.txt", text)
        self.assertIn(str(self.root / "team/app.git"), text)
        self.git(self.one, "push", "-q", "origin", "topic", env=self.mac)
        self.assertNotIn("key.txt", self.work(self.mac, self.one, "safety-copy", "topic"))
        self.server("branch", "-D", "topic")
        self.assertIn("key.txt", self.work(self.mac, self.one, "safety-copy", "topic"))

    def test_another_server_or_a_lost_branch_after_the_list_is_refused(self):  # [WS-45]
        def name():
            return re.search(r"--push ([0-9a-f]+)", self.work(self.mac, self.one, "safety-copy", "topic"))[1]
        self.git(self.one, "switch", "-qc", "topic", env=self.mac)
        self.commit_empty("on a branch")
        self.git(self.one, "push", "-q", "origin", "topic", env=self.mac)
        listed = name()
        self.server("branch", "-D", "topic")
        self.work(self.mac, self.one, "safety-copy", "topic", "--push", listed, code=3)
        listed = name()
        self.git(self.root, "clone", "-q", "--bare", "team/app.git", "other.git")
        self.git(self.one, "remote", "set-url", "--push", "origin", str(self.root / "other.git"), env=self.mac)
        self.work(self.mac, self.one, "safety-copy", "topic", "--push", listed, code=3)

    def commit_empty(self, message):
        self.git(self.one, "commit", "-q", "--allow-empty", "-m", message, env=self.mac)

    def test_the_list_is_short_when_the_server_went_on(self):  # [WS-41]
        other = self.person("other", "ann")
        two = self.clone("other", other)
        (two / "b.txt").write_text("b", encoding="utf-8")
        self.commit(two, "b", other)
        self.git(two, "push", "-q", "origin", "main", env=other)
        (self.one / "c.txt").write_text("c", encoding="utf-8")
        text = self.work(self.mac, self.one, "safety-copy", "topic")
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
        sub = self.work(self.mac, self.one / "sub", "safety-copy", "inner")
        self.work(self.mac, self.one / "sub", "safety-copy", "inner", "--push", re.search(r"--push ([0-9a-f]+)", sub)[1])
        self.git(self.one, "config", "push.recurseSubmodules", "on-demand", env=self.mac)
        self.git(self.one, "config", "push.default", "current", env=self.mac)
        self.push()
        self.assertEqual("", self.server("branch", "--list", "inner", of="plans"))

    def test_a_new_commit_after_the_list_is_not_published(self):  # [WS-41]
        listed = self.work(self.mac, self.one, "safety-copy", "topic")
        (self.one / "key").write_text("secret", encoding="utf-8")
        self.commit(self.one, "key", self.mac)
        self.git(self.one, "rm", "-q", "key", env=self.mac)
        self.git(self.one, "commit", "-qm", "no key", env=self.mac)
        self.work(self.mac, self.one, "safety-copy", "topic", "--push", re.search(r"--push ([0-9a-f]+)", listed)[1], code=3)
        self.assertEqual("", self.published())

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "this account may read everything")
    def test_a_folder_that_cannot_be_read_is_named(self):  # [WS-40]
        (self.one / "closed").mkdir()
        (self.one / "closed/f.txt").write_text("x", encoding="utf-8")
        (self.one / "closed").chmod(0)
        try:
            self.assertIn("closed", self.work(self.mac, self.one, "safety-copy", "topic", code=3))
        finally:
            (self.one / "closed").chmod(0o755)

    def test_line_endings_and_a_repository_without_commits(self):
        self.git(self.one, "config", "core.autocrlf", "input", env=self.mac)
        self.git(self.one, "config", "core.safecrlf", "true", env=self.mac)
        (self.one / "w.txt").write_bytes(b"a\r\nb\r\n")
        self.push()
        empty = self.clone("empty", self.mac, of="plans")
        self.assertIn("no commit", self.work(self.mac, empty, "safety-copy", "x", code=3))

    def test_files_that_git_hides_are_saved_and_nested_repositories_refused(self):  # [WS-40]
        self.git(self.one, "update-index", "--assume-unchanged", "a.txt", env=self.mac)
        (self.one / "a.txt").write_text("hidden\n", encoding="utf-8")
        self.push()
        self.assertEqual("hidden", self.server("show", f"{self.published()}:a.txt"))
        (self.one / "inner").mkdir()
        self.git(self.one / "inner", "init", "-q", env=self.mac)
        (self.one / "inner/f.txt").write_text("x", encoding="utf-8")
        self.commit(self.one / "inner", "x", self.mac)
        self.assertIn("inner", self.work(self.mac, self.one, "safety-copy", "two", code=3))

    def test_only_the_copy_is_published(self):
        self.git(self.one, "config", "push.followTags", "true", env=self.mac)
        (self.one / "a.txt").write_text("x", encoding="utf-8")
        self.commit(self.one, "x", self.mac)
        self.git(self.one, "tag", "-a", "private", "-m", "x", env=self.mac)
        self.push()
        self.assertEqual("", self.server("tag"))
        self.work(self.mac, self.one, "safety-copy", "my topic", code=3)


class Pieces(unittest.TestCase):
    def test_no_command_of_git_sees_a_replaced_commit(self):  # [WS-32, WS-41]
        self.assertEqual("1", work.environment()["GIT_NO_REPLACE_OBJECTS"])

    def test_a_repository_beside_origin(self):  # [WS-11]
        for origin, beside in {
            "git@github.com:team/app.git": "git@github.com:team/plans.git",
            "git@alias:team/app": "git@alias:team/plans",
            "https://host/group/sub/app.git": "https://host/group/sub/plans.git",
            r"C:\repos\team\app.git": r"C:\repos\team\plans.git",
        }.items():
            self.assertEqual(beside, work.beside(origin, "plans"))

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

    def test_a_local_address_gives_no_name_of_an_account(self):  # [WS-5]
        one, two = work.label("/Users/ann/app.git"), work.label("/Users/bob/app.git")
        self.assertTrue(one.startswith("app~"))
        self.assertNotIn("ann", one)
        self.assertNotEqual(one, two)
        self.assertEqual("team/app", work.label("git@host:Team/App.git"))

    def test_a_name_without_latin_letters(self):
        self.assertRegex(work.plain("\u0b9a\u0bc6\u0baf\u0bb2\u0bbf"), r"^[a-z0-9][a-z0-9-]+$")
        self.assertNotEqual(work.plain("\u0b9a"), work.plain("\u0b85"))

    def test_what_can_be_made_again(self):
        for name, answer in {"node_modules/": True, "a/dist/": True, "x.pyc": True, ".env": False, "app.db": False, "build/.env": False, "notes/": False}.items():
            self.assertEqual(answer, work.can_be_made_again(name, work.REMAKE), name)


if __name__ == "__main__":
    unittest.main()
