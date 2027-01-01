"""Tests of skills/agent-mail/scripts/agent_mail.py. The names in brackets are the requirements in specs/agent-mail.md.

    python tests-python/test_agent_mail.py

The test with two accounts runs only if AGENT_MAIL_SECOND_ACCOUNT names an account that "sudo -n -u <name>" can use.
"""

import errno
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "agent-mail" / "scripts" / "agent_mail.py"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPT.parent))
import agent_mail as am  # noqa: E402

POSIX = os.name == "posix"
# Git for Windows also has a program setfacl, but share does not work there.
CAN_SHARE = POSIX and (sys.platform == "darwin" or bool(shutil.which("setfacl")))

NAME_RE = re.compile(r"^\d{8}T\d{6}Z-[a-z0-9-]+-[a-z0-9-]+\.md$")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def make_git_repo(self, path):
        (path / ".git" / "info").mkdir(parents=True)
        return path

    def make_mailbox(self, agents=("planner", "builder")):
        box = self.root / "repo" / ".agent-mail"
        (self.root / "repo").mkdir(exist_ok=True)
        for agent in agents:
            am.init_mailbox(box, agent, "test session")
        return box


class LocateTest(Base):
    def test_folder_without_git_uses_the_folder(self):
        """[AM-01]"""
        folder = self.root / "owner" / "deck"
        folder.mkdir(parents=True)
        self.assertEqual(am.locate(folder), folder / ".agent-mail")

    def test_subfolder_of_git_repo_uses_the_repo_root(self):
        """[AM-01]"""
        repo = self.make_git_repo(self.root / "owner" / "repo")
        sub = repo / "src" / "pkg"
        sub.mkdir(parents=True)
        self.assertEqual(am.locate(sub), repo / ".agent-mail")

    def test_worktree_uses_the_main_checkout(self):
        """[AM-01]"""
        repo = self.make_git_repo(self.root / "owner" / "repo")
        wt_git = repo / ".git" / "worktrees" / "feature"
        wt_git.mkdir(parents=True)
        (wt_git / "commondir").write_text("../..\n", encoding="utf-8")
        worktree = self.root / "owner" / "repo-feature"
        worktree.mkdir()
        (worktree / ".git").write_text(
            "gitdir: " + str(wt_git) + "\n", encoding="utf-8")
        self.assertEqual(am.locate(worktree), repo / ".agent-mail")

    def test_owner_scope_uses_the_parent_of_the_repo(self):
        """[AM-01]"""
        repo = self.make_git_repo(self.root / "owner" / "repo")
        self.assertEqual(
            am.locate(repo, scope="owner"), self.root / "owner" / ".agent-mail")


class InitTest(Base):
    def test_creates_inbox_done_and_readme(self):
        """[AM-02]"""
        box = self.make_mailbox()
        for agent in ("planner", "builder"):
            self.assertTrue((box / agent / "inbox").is_dir())
            self.assertTrue((box / agent / "done").is_dir())
        readme = (box / "README.md").read_text(encoding="utf-8")
        self.assertIn("- planner: test session", readme)
        self.assertIn("- builder: test session", readme)

    def test_is_idempotent(self):
        """[AM-02]"""
        box = self.make_mailbox()
        am.init_mailbox(box, "planner", "test session")
        readme = (box / "README.md").read_text(encoding="utf-8")
        self.assertEqual(readme.count("- planner:"), 1)

    def test_excludes_mailbox_in_git_repo_once(self):
        """[AM-03]"""
        repo = self.make_git_repo(self.root / "repo")
        box = am.locate(repo)
        am.init_mailbox(box, "planner", "a")
        am.init_mailbox(box, "builder", "b")
        exclude = (repo / ".git" / "info" / "exclude").read_text(
            encoding="utf-8")
        self.assertEqual(exclude.splitlines().count("/.agent-mail/"), 1)

    def test_git_does_not_see_a_mailbox_in_any_folder(self):
        """[AM-03]"""
        repo, tree = self.root / "repo", self.root / "tree"
        git = ["git", "-c", "user.name=a", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false", "-C"]
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run([*git, str(repo), "commit", "-q", "--allow-empty", "-m", "a"], check=True)
        subprocess.run([*git, str(repo), "worktree", "add", "-q", str(tree)], check=True)
        for box, top in ((repo / "docs/mail", repo), (tree / ".agent-mail", tree)):
            am.init_mailbox(box, "planner", "a")
            status = subprocess.run([*git, str(top), "status", "--porcelain"], capture_output=True, text=True, check=True)
            self.assertEqual(status.stdout, "")

    def test_a_project_folder_is_no_mailbox(self):
        """[AM-06]"""
        readme = self.root / "README.md"
        readme.write_text("# Project\n", encoding="utf-8")
        with self.assertRaisesRegex(am.MailError, "not a mailbox"):
            am.init_mailbox(self.root, "planner", "a")
        self.assertEqual([path.name for path in self.root.iterdir()], ["README.md"])
        self.assertEqual(readme.read_text(encoding="utf-8"), "# Project\n")

    def test_worktree_exclude_goes_to_main_git_dir(self):
        """[AM-03]"""
        repo = self.make_git_repo(self.root / "repo")
        wt_git = repo / ".git" / "worktrees" / "wt"
        wt_git.mkdir(parents=True)
        (wt_git / "commondir").write_text("../..\n", encoding="utf-8")
        worktree = self.root / "wt"
        worktree.mkdir()
        (worktree / ".git").write_text("gitdir: " + str(wt_git) + "\n",
                                       encoding="utf-8")
        am.init_mailbox(am.locate(worktree), "builder", "a")
        exclude = repo / ".git" / "info" / "exclude"
        self.assertIn("/.agent-mail/", exclude.read_text(encoding="utf-8"))

    def test_no_exclude_outside_git(self):
        """[AM-03]"""
        self.make_mailbox()
        self.assertFalse(any(self.root.rglob("exclude")))

    def test_rejects_bad_agent_name(self):
        """[AM-02]"""
        with self.assertRaises(am.MailError):
            am.init_mailbox(self.root / ".agent-mail", "Bad Name", "x")


    def test_exclude_names_the_folder_of_the_mailbox(self):
        """[AM-03]"""
        repo = self.make_git_repo(self.root / "repo")
        am.init_mailbox(repo / "mail", "planner", "a")
        self.assertEqual((repo / ".git/info/exclude").read_text(encoding="utf-8"), "/mail/\n")

    @unittest.skipIf(not POSIX or os.geteuid() == 0, "needs access rights that hold")
    def test_a_closed_git_folder_leaves_the_mailbox_ready(self):
        """[AM-03]"""
        repo = self.make_git_repo(self.root / "repo")
        (repo / ".git/info").chmod(0o555)
        try:
            with self.assertRaisesRegex(am.MailError, "mailbox is ready.*/.agent-mail/"):
                am.init_mailbox(am.locate(repo), "planner", "a")
        finally:
            (repo / ".git/info").chmod(0o755)
        am.send(am.locate(repo), sender="planner", to="planner", kind="info", topic="t", body="x")
        self.assertIn("- planner:", (am.locate(repo) / "README.md").read_text(encoding="utf-8"))

    @unittest.skipUnless(POSIX, "Windows has no append that two programs can share")
    def test_many_at_the_same_time_are_all_listed(self):
        """[AM-04]"""
        box = self.root / ".agent-mail"
        names = [f"agent-{n}" for n in range(12)]
        programs = [subprocess.Popen([sys.executable, str(SCRIPT), "init", "--mailbox", str(box), "--agent", name,
                                      "--describe", "x"], stdout=subprocess.DEVNULL) for name in names]
        self.assertEqual([program.wait() for program in programs], [0] * 12)
        lines = (box / "README.md").read_text(encoding="utf-8").splitlines()
        self.assertEqual(sorted(line for line in lines if line.startswith("- ")), sorted(f"- {name}: x" for name in names))


class SendTest(Base):
    def test_writes_message_with_header_and_body(self):
        """[AM-10]"""
        box = self.make_mailbox()
        name = am.send(box, sender="planner", to="builder", kind="info",
                       topic="hello", body="Plain text.\n")
        self.assertRegex(name, NAME_RE)
        path = box / "builder" / "inbox" / name
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nfrom: planner\nto: builder\n"))
        self.assertIn("kind: info\n", text)
        self.assertIn("needs-user: false\n", text)
        self.assertTrue(text.endswith("Plain text.\n"))
        self.assertEqual(list((box / "builder" / "inbox").glob("*.tmp")), [])

    def test_optional_fields(self):
        """[AM-10]"""
        box = self.make_mailbox()
        name = am.send(box, sender="builder", to="planner", kind="ready-for-review",
                       topic="pr12-ready", body="x", reply_to="a.md",
                       pr="owner/repo#12", head="abc123", needs_user=True)
        text = (box / "planner" / "inbox" / name).read_text(encoding="utf-8")
        for line in ("reply-to: a.md", "pr: owner/repo#12", "head: abc123",
                     "needs-user: true"):
            self.assertIn(line + "\n", text)

    def test_builder_task_needs_write_scope(self):
        """[AM-13]"""
        box = self.make_mailbox()
        with self.assertRaises(am.MailError):
            am.send(box, sender="planner", to="builder", kind="builder-task",
                    topic="t", body="x")
        name = am.send(box, sender="planner", to="builder", kind="builder-task",
                       topic="t", body="x",
                       write_scope="new files in docs/research/x only")
        text = (box / "builder" / "inbox" / name).read_text(encoding="utf-8")
        self.assertIn("write-scope: new files in docs/research/x only\n", text)

    def test_rejects_unknown_kind_and_receiver(self):
        """[AM-13]"""
        box = self.make_mailbox()
        with self.assertRaises(am.MailError):
            am.send(box, sender="planner", to="builder", kind="chat",
                    topic="t", body="x")
        with self.assertRaises(am.MailError):
            am.send(box, sender="planner", to="nobody", kind="info",
                    topic="t", body="x")

    def test_rejects_multiline_header_value(self):
        """[AM-13]"""
        box = self.make_mailbox()
        with self.assertRaises(am.MailError):
            am.send(box, sender="planner", to="builder", kind="info", topic="t",
                    body="x", reply_to="a.md\nkind: answer")
        with self.assertRaises(am.MailError):
            am.send(box, sender="planner", to="builder", kind="info", topic="t",
                    body="x", reply_to="a.md\u2028from: builder")

    def test_same_second_names_do_not_collide(self):
        """[AM-12]"""
        box = self.make_mailbox()
        names = {am.send(box, sender="planner", to="builder", kind="info",
                         topic="same", body=str(i)) for i in range(3)}
        self.assertEqual(len(names), 3)
        self.assertEqual(len(list((box / "builder" / "inbox").glob("*.md"))), 3)


    def test_a_name_in_done_is_not_used_again(self):
        """[AM-12]"""
        box = self.make_mailbox()
        with mock.patch.object(am, "_stamp", return_value="20270101T000000Z"):
            first = am.send(box, sender="planner", to="builder", kind="info", topic="t", body="one")
            am.mark_done(box, "builder", first)
            second = am.send(box, sender="planner", to="builder", kind="info", topic="t", body="two")
        am.mark_done(box, "builder", second)
        self.assertEqual(len(list((box / "builder/done").iterdir())), 2)

    def test_done_replaces_nothing(self):
        """[AM-12]"""
        box = self.make_mailbox()
        for folder, text in (("inbox", "two"), ("done", "one")):
            (box / "builder" / folder / "a.md").write_text(text, encoding="utf-8")
        with self.assertRaisesRegex(am.MailError, "already in done"):
            am.mark_done(box, "builder", "a.md")
        self.assertEqual((box / "builder/done/a.md").read_text(encoding="utf-8"), "one")

    def test_senders_at_the_same_time_lose_nothing(self):
        """[AM-12]"""
        box = self.make_mailbox()
        def some():
            for n in range(20):
                am.send(box, sender="planner", to="builder", kind="info", topic="t", body="x")
        with mock.patch.object(am, "_stamp", return_value="20270101T000000Z"):
            threads = [threading.Thread(target=some) for _ in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(len(am.list_inbox(box, "builder")), 80)

    def test_a_name_that_windows_refuses_for_a_moment(self):
        """[AM-12] Windows refuses a name while another sender renames or removes that file."""
        box = self.make_mailbox()
        refusals = [PermissionError(errno.EACCES, "Permission denied")] * 3

        def refuse_first(*args, **kwargs):
            if refusals:
                raise refusals.pop()
            return open(*args, **kwargs)

        with mock.patch.object(am, "WINDOWS", True), mock.patch.object(am.time, "sleep"), \
                mock.patch.object(am, "open", refuse_first, create=True):
            name = am.send(box, sender="planner", to="builder", kind="info", topic="t", body="x")
        self.assertEqual(am.list_inbox(box, "builder"), [name])

    def test_a_folder_that_refuses_every_name_is_an_error(self):
        """[AM-11]"""
        box = self.make_mailbox()
        refused = PermissionError(errno.EACCES, "Permission denied")
        for windows in (True, False):
            with self.subTest(windows=windows), mock.patch.object(am, "WINDOWS", windows), \
                    mock.patch.object(am.time, "sleep"), \
                    mock.patch.object(am, "open", side_effect=refused, create=True):
                with self.assertRaises(PermissionError):
                    am.send(box, sender="planner", to="builder", kind="info", topic="t", body="x")
        self.assertEqual(am.list_inbox(box, "builder"), [])

    def test_a_failed_send_leaves_nothing(self):
        """[AM-11]"""
        box = self.make_mailbox()
        with mock.patch.object(am.os, "replace", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            with self.assertRaises(OSError):
                am.send(box, sender="planner", to="builder", kind="info", topic="t", body="x")
        with self.assertRaises(UnicodeError):
            am.send(box, sender="planner", to="builder", kind="info", topic="t", body="\udcff")
        self.assertEqual(list((box / "builder/inbox").iterdir()), [])


class InboxTest(Base):
    def test_lists_oldest_first_and_ignores_tmp(self):
        """[AM-15]"""
        box = self.make_mailbox()
        inbox = box / "builder" / "inbox"
        (inbox / "20261205T010000Z-planner-b.md").write_text("x")
        (inbox / "20261205T000000Z-planner-a.md").write_text("x")
        (inbox / "20261205T020000Z-planner-c.tmp").write_text("x")
        self.assertEqual(am.list_inbox(box, "builder"), [
            "20261205T000000Z-planner-a.md", "20261205T010000Z-planner-b.md"])

    def test_order_within_one_second(self):
        """[AM-15]"""
        box = self.make_mailbox()
        with mock.patch.object(am, "_stamp", return_value="20270101T000000Z"):
            sent = []
            for n in range(12):
                sent.append(am.send(box, sender="planner", to="builder", kind="info", topic="t", body="x"))
                os.utime(box / "builder/inbox" / sent[-1], ns=(n * 10**9, n * 10**9))
        self.assertEqual(am.list_inbox(box, "builder"), sent)

    def test_a_file_that_goes_away_is_no_error(self):
        """[AM-15]"""
        box = self.make_mailbox()
        gone = box / "builder/inbox/gone.md"
        with mock.patch.object(am.Path, "iterdir", return_value=iter([gone])):
            self.assertEqual(am.list_inbox(box, "builder"), [])

    def test_done_moves_message(self):
        """[AM-16]"""
        box = self.make_mailbox()
        name = am.send(box, sender="planner", to="builder", kind="info",
                       topic="t", body="x")
        am.mark_done(box, "builder", name)
        self.assertEqual(am.list_inbox(box, "builder"), [])
        self.assertTrue((box / "builder" / "done" / name).is_file())

    def test_done_refuses_names_outside_inbox(self):
        """[AM-16]"""
        box = self.make_mailbox()
        with self.assertRaises(am.MailError):
            am.mark_done(box, "builder", "../../README.md")

    def test_stray_files_are_reported(self):
        """[AM-05]"""
        box = self.make_mailbox()
        (box / "builder" / "inbox" / "notes.txt").write_text("x")
        (box / "work").mkdir()
        strays = am.stray_paths(box)
        self.assertIn(Path("builder") / "inbox" / "notes.txt", strays)
        self.assertIn(Path("work"), strays)
        self.assertNotIn(Path("README.md"), strays)


    @unittest.skipUnless(POSIX, "links need a right on Windows")
    def test_links_are_not_messages(self):
        """[AM-05, AM-15]"""
        box = self.make_mailbox()
        secret = self.root / "secret.md"
        secret.write_text("x", encoding="utf-8")
        (box / "builder/inbox/a.md").symlink_to(secret)
        os.link(secret, box / "builder/inbox/b.md")
        (box / "other").symlink_to(box / "builder")
        self.assertEqual(am.list_inbox(box, "builder"), [])
        self.assertEqual([str(path) for path in am.stray_paths(box)], ["builder/inbox/a.md", "builder/inbox/b.md", "other"])

    def test_a_file_of_the_finder_is_no_stray(self):
        """[AM-05]"""
        box = self.make_mailbox()
        (box / ".DS_Store").write_text("x", encoding="utf-8")
        (box / "builder" / ".DS_Store").write_text("x", encoding="utf-8")
        self.assertEqual(am.stray_paths(box), [])


class ReplyTest(Base):
    def send_task(self, box, **extra):
        return am.send(box, sender="planner", to="builder", kind="builder-task",
                       topic="log-study", body="Do it.\n",
                       write_scope="new files in docs/x only", **extra)

    def test_reply_addresses_the_sender_and_names_the_message(self):
        """[AM-14]"""
        box = self.make_mailbox()
        task = self.send_task(box)
        name = am.reply(box, "builder", task, kind="answer", body="Done.\n")
        self.assertIn("-builder-log-study", name)
        text = (box / "planner" / "inbox" / name).read_text(encoding="utf-8")
        for line in ("from: builder", "to: planner", "kind: answer",
                     "reply-to: " + task):
            self.assertIn(line + "\n", text)

    def test_reply_finds_a_message_already_in_done(self):
        """[AM-14]"""
        box = self.make_mailbox()
        task = self.send_task(box)
        am.mark_done(box, "builder", task)
        name = am.reply(box, "builder", task, kind="answer", body="Done.\n",
                        topic="other")
        self.assertIn("-builder-other", name)

    def test_reply_carries_pr_and_head(self):
        """[AM-14]"""
        box = self.make_mailbox()
        task = self.send_task(box, pr="owner/repo#7", head="abc")
        name = am.reply(box, "builder", task, kind="ready-for-review", body="x")
        text = (box / "planner" / "inbox" / name).read_text(encoding="utf-8")
        self.assertIn("pr: owner/repo#7\n", text)
        self.assertIn("head: abc\n", text)

    def test_reply_to_unknown_message_fails(self):
        """[AM-14]"""
        box = self.make_mailbox()
        with self.assertRaises(am.MailError):
            am.reply(box, "builder", "20261205T000000Z-planner-none.md",
                     kind="answer", body="x")

    def test_reply_to_a_long_topic(self):
        """[AM-14]"""
        box = self.make_mailbox()
        with mock.patch.object(am, "_stamp", return_value="20270101T000000Z"):
            names = [am.send(box, sender="planner", to="builder", kind="info", topic="t" * 60, body="x") for _ in "ab"]
        am.reply(box, "builder", names[1], kind="answer", body="x")
        self.assertEqual(len(am.list_inbox(box, "planner")), 1)

    def test_read_header(self):
        box = self.make_mailbox()
        task = self.send_task(box, needs_user=True)
        header = am.read_header(box / "builder" / "inbox" / task)
        self.assertEqual(header["from"], "planner")
        self.assertEqual(header["write-scope"], "new files in docs/x only")
        self.assertEqual(header["needs-user"], "true")


class WatchTest(Base):
    def test_returns_at_once_when_mail_is_waiting(self):
        """[AM-17]"""
        box = self.make_mailbox()
        name = am.send(box, sender="planner", to="builder", kind="info",
                       topic="t", body="x")
        self.assertEqual(am.watch(box, "builder", timeout=5, interval=0.05),
                         [name])

    def test_limit(self):
        """[AM-17]"""
        args = am._parser().parse_args(["watch", "--mailbox", "x", "--agent", "builder"])
        self.assertEqual(args.timeout, 30 * 60)

    def test_times_out_with_empty_list(self):
        """[AM-17]"""
        box = self.make_mailbox()
        start = time.monotonic()
        self.assertEqual(am.watch(box, "builder", timeout=0.3, interval=0.05), [])
        self.assertLess(time.monotonic() - start, 3)

    def test_sees_mail_that_arrives_later(self):
        """[AM-17]"""
        box = self.make_mailbox()
        sent = []

        def later():
            time.sleep(0.3)
            sent.append(am.send(box, sender="planner", to="builder", kind="info",
                                topic="late", body="x"))

        thread = threading.Thread(target=later)
        thread.start()
        got = am.watch(box, "builder", timeout=5, interval=0.05)
        thread.join()
        self.assertEqual(got, sent)


class ShareTest(Base):
    """"daemon" is an account of every macOS and Linux system."""

    def rights(self, path):
        if sys.platform == "darwin":
            return subprocess.run(["/bin/ls", "-led", str(path)], capture_output=True, text=True, check=True).stdout
        return subprocess.run(["getfacl", "-pE", str(path)], capture_output=True, text=True, check=True).stdout

    def entries(self, path, name="daemon"):
        return [line for line in self.rights(path).splitlines()[1:] if f"user:{name}" in line]

    def everything(self, box):
        return [box, *sorted(box.rglob("*"))]

    @unittest.skipUnless(CAN_SHARE, "no access lists")
    def test_old_and_new_files_get_the_rights_once(self):
        """[AM-20, AM-21]"""
        import pwd
        me = pwd.getpwuid(os.getuid()).pw_name
        old = os.umask(0o077)
        try:
            box = self.make_mailbox()
            am.send(box, sender="planner", to="builder", kind="info", topic="old", body="x")
            am.share(box, ["daemon"])
            am.init_mailbox(box, "third", "x")
            name = am.send(box, sender="planner", to="builder", kind="info", topic="new", body="x")
            am.mark_done(box, "builder", name)
            am.share(box, ["daemon"])
            once = {path: self.rights(path).splitlines()[1:] for path in self.everything(box)}
            am.share(box, ["daemon", "daemon", me])
            self.assertEqual(once, {path: self.rights(path).splitlines()[1:] for path in self.everything(box)})
        finally:
            os.umask(old)
        self.assertEqual(len(once), 13)
        for path in once:
            for account in ("daemon", me):
                found = self.entries(path, account)
                with self.subTest(path=path, account=account):
                    if sys.platform == "darwin":
                        self.assertEqual(len(found), 1)
                        self.assertIn("list,add_file,search,delete" if path.is_dir() else "read,write", found[0])
                    else:
                        self.assertEqual(len(found), 2 if path.is_dir() else 1)
                        for line in found:
                            self.assertRegex(line, ":rw")
                        self.assertNotIn("mask::---", self.rights(path))

    @unittest.skipUnless(CAN_SHARE, "no access lists")
    def test_changes_nothing_outside(self):
        """[AM-22]"""
        box = self.make_mailbox()
        (box.parent / "code.txt").write_text("x", encoding="utf-8")
        am.share(box, ["daemon"])
        self.assertEqual(self.entries(box.parent) + self.entries(box.parent / "code.txt"), [])

    @unittest.skipUnless(CAN_SHARE, "no access lists")
    def test_refuses_what_is_no_mailbox(self):
        """[AM-22]"""
        box = self.make_mailbox()
        folder = self.root / "folder"
        folder.mkdir()
        (folder / "README.md").write_text("x", encoding="utf-8")
        link = self.root / "link"
        link.symlink_to(box)
        for path in (folder, link, self.root / "none", folder / "README.md"):
            with self.subTest(path=path), self.assertRaisesRegex(am.MailError, "not a mailbox"):
                am.share(path, ["daemon"])
        with self.assertRaisesRegex(am.MailError, "no account 'no-such-account'"):
            am.share(box, ["daemon", "no-such-account"])
        secret = self.root / "secret.md"
        secret.write_text("x", encoding="utf-8")
        os.link(secret, box / "builder/inbox/a.md")
        with self.assertRaisesRegex(am.MailError, "a.md"):
            am.share(box, ["daemon"])
        self.assertEqual([entry for path in (folder, secret, *self.everything(box)) for entry in self.entries(path)], [])

    @unittest.skipUnless(CAN_SHARE, "no access lists")
    def test_a_link_that_comes_during_the_run(self):
        """[AM-22]"""
        box = self.make_mailbox()
        secret = self.root / "secret.md"
        secret.write_text("x", encoding="utf-8")
        os.link(secret, box / "builder/inbox/a.md")
        (box / "builder/inbox/b.md").symlink_to(secret)
        with mock.patch.object(am, "stray_paths", return_value=[]):
            am.share(box, ["daemon"])
        self.assertEqual(self.entries(secret), [])

    def test_other_systems(self):
        """[AM-24]"""
        box = self.make_mailbox()
        with mock.patch.object(am.sys, "platform", "win32"), self.assertRaisesRegex(am.MailError, "macOS and Linux"):
            am.share(box, ["daemon"])
        if POSIX:
            with mock.patch.object(am.sys, "platform", "linux"), mock.patch.object(am.shutil, "which", return_value=None):
                with self.assertRaisesRegex(am.MailError, "setfacl"):
                    am.share(box, ["daemon"])

    @unittest.skipUnless(CAN_SHARE, "no access lists")
    def test_nothing_of_this_account(self):
        """[AM-23]"""
        box = self.make_mailbox()
        with mock.patch.object(am.os, "getuid", return_value=1), self.assertRaisesRegex(am.MailError, "must run share"):
            am.share(box, ["daemon"])


@unittest.skipUnless(os.environ.get("AGENT_MAIL_SECOND_ACCOUNT"), "AGENT_MAIL_SECOND_ACCOUNT is not set")
class TwoAccountsTest(unittest.TestCase):
    def setUp(self):
        self.other = os.environ["AGENT_MAIL_SECOND_ACCOUNT"]
        self.root = Path(tempfile.mkdtemp(dir="/tmp")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.root.chmod(0o755)
        self.script = self.root / "agent_mail.py"
        shutil.copyfile(SCRIPT, self.script)
        self.script.chmod(0o644)
        self.box = self.root / "box" / ".agent-mail"

    def mail(self, other, command, *args, body="x\n", code=0):
        run = ["sudo", "-n", "-u", self.other, "/usr/bin/python3"] if other else [sys.executable]
        line = " ".join(["umask 077;", "exec", '"$@"'])
        done = subprocess.run(["/bin/sh", "-c", line, "sh", *run, str(self.script), command, "--mailbox", str(self.box), *args],
                              input=body, capture_output=True, text=True, cwd="/")
        self.assertEqual(done.returncode, code, done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done.stderr if code else done.stdout.strip()

    def test_all_commands_in_both_directions(self):
        """[AM-23, AM-25, AM-31]"""
        import pwd
        self.mail(False, "init", "--agent", "planner", "--describe", "x")
        self.box.parent.chmod(0o755)
        self.box.chmod(0o755)
        refused = self.mail(True, "init", "--agent", "builder", "--describe", "x", code=2)
        self.assertIn(f"share --mailbox {self.box} --account {self.other}", refused)
        self.assertIn("must run share", self.mail(True, "share", "--account", self.other, code=2))

        self.mail(False, "share", "--account", self.other)
        self.mail(True, "init", "--agent", "builder", "--describe", "x")
        self.assertIn("- builder: x", (self.box / "README.md").read_text(encoding="utf-8"))
        for me, mine, his in ((False, "planner", "builder"), (True, "builder", "planner")):
            name = self.mail(me, "send", "--from", mine, "--to", his, "--kind", "question", "--topic", "q")
            self.assertEqual(self.mail(not me, "watch", "--agent", his, "--timeout", "1"), name)
            answer = self.mail(not me, "reply", "--agent", his, "--message", name, "--kind", "answer")
            self.assertEqual(self.mail(me, "list", "--agent", mine), answer)
            self.mail(not me, "done", "--agent", his, name)
            self.mail(me, "done", "--agent", mine, answer)
        # The user looks after both agents from one account.
        name = self.mail(True, "send", "--from", "builder", "--to", "builder", "--kind", "info", "--topic", "own")
        self.mail(False, "done", "--agent", "builder", name)
        self.assertEqual(self.mail(True, "check"), "")
        self.assertIn(f"of {self.other}", self.mail(False, "share", "--account", self.other))
        self.mail(True, "share", "--account", pwd.getpwuid(os.getuid()).pw_name)


class CliTest(Base):
    def run_cli(self, *args, stdin=""):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], input=stdin,
            capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})

    def test_send_reads_body_from_stdin_and_lists(self):
        """[AM-10, AM-15]"""
        box = self.make_mailbox()
        result = self.run_cli("send", "--mailbox", str(box), "--from", "planner",
                              "--to", "builder", "--kind", "question",
                              "--topic", "q1", stdin="Why?\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        name = result.stdout.strip()
        self.assertRegex(name, NAME_RE)
        listed = self.run_cli("list", "--mailbox", str(box), "--agent", "builder")
        self.assertEqual(listed.stdout.strip(), name)

    def test_reply_cli(self):
        """[AM-14]"""
        box = self.make_mailbox()
        task = am.send(box, sender="planner", to="builder", kind="question",
                       topic="q", body="Why?\n")
        result = self.run_cli("reply", "--mailbox", str(box), "--agent", "builder",
                              "--message", task, "--kind", "answer",
                              stdin="Because.\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(am.list_inbox(box, "planner"), [result.stdout.strip()])

    def test_watch_timeout_message(self):
        """[AM-17]"""
        box = self.make_mailbox()
        result = self.run_cli("watch", "--mailbox", str(box), "--agent", "builder",
                              "--timeout", "0.2", "--interval", "0.05")
        self.assertEqual(result.returncode, 0)
        self.assertIn("no mail", result.stdout)

    def test_errors_exit_nonzero_without_traceback(self):
        """[AM-30]"""
        box = self.make_mailbox()
        result = self.run_cli("send", "--mailbox", str(box), "--from", "planner",
                              "--to", "nobody", "--kind", "info",
                              "--topic", "t", stdin="x")
        self.assertEqual((result.returncode, len(result.stderr.splitlines())), (2, 1))

    def test_wrong_commands(self):
        """[AM-13, AM-30]"""
        box = str(self.make_mailbox())
        send = ("send", "--mailbox", box, "--from", "planner", "--to", "builder", "--topic", "t", "--kind")
        watch = ("watch", "--mailbox", box, "--agent", "builder")
        for command in ((), ("send",), (*send, "chat"), (*send, "info"), (*watch, "--interval", "-1"), (*watch, "--timeout", "nan")):
            with self.subTest(command=command):
                result = self.run_cli(*command, stdin=" \n")
                self.assertEqual((result.returncode, len(result.stderr.splitlines())), (2, 1), result.stderr)

    @unittest.skipUnless(POSIX, "needs a shell")
    def test_no_stdin(self):
        """[AM-30]"""
        box = str(self.make_mailbox())
        result = subprocess.run(["/bin/sh", "-c", 'exec "$@" <&-', "sh", sys.executable, str(SCRIPT), "send", "--mailbox", box, "--from",
                                 "planner", "--to", "builder", "--topic", "t", "--kind", "info"], capture_output=True, text=True)
        self.assertEqual((result.returncode, len(result.stderr.splitlines())), (2, 1), result.stderr)

    def test_body_is_utf8_on_each_system(self):
        """[AM-10, AM-40]"""
        box = self.make_mailbox()
        name = self.run_cli("send", "--mailbox", str(box), "--from", "planner", "--to", "builder", "--kind", "info",
                            "--topic", "t", stdin="caf\u00e9 \u2192\n").stdout.strip()
        self.assertTrue((box / "builder/inbox" / name).read_text(encoding="utf-8").endswith("caf\u00e9 \u2192\n"))

    def test_a_body_that_is_no_text(self):
        """[AM-30]"""
        box = self.make_mailbox()
        body = self.root / "body"
        body.write_bytes(b"\xff\xfe\x00")
        result = self.run_cli("send", "--mailbox", str(box), "--from", "planner", "--to", "builder", "--kind", "info",
                              "--topic", "t", "--body-file", str(body))
        self.assertEqual((result.returncode, len(result.stderr.splitlines())), (2, 1), result.stderr)

    @unittest.skipIf(not POSIX or os.geteuid() == 0, "needs access rights that hold")
    def test_closed_folders(self):
        """[AM-30, AM-31]"""
        box = self.make_mailbox()
        send = ("send", "--mailbox", str(box), "--from", "planner", "--to", "builder", "--kind", "info", "--topic", "t")
        init = ("init", "--mailbox", str(box), "--agent", "third", "--describe", "x")
        show = ("list", "--mailbox", str(box), "--agent", "builder")
        for folder, mode, commands in ((box / "builder/inbox", 0o555, (send,)), (box, 0o555, (init,)), (box, 0, (send, init, show))):
            folder.chmod(mode)
            for command in commands:
                with self.subTest(mode=mode, command=command[0]):
                    result = self.run_cli(*command, stdin="x")
                    self.assertEqual((result.returncode, result.stdout, len(result.stderr.splitlines())), (2, "", 1), result.stderr)
                    self.assertIn("share --mailbox", result.stderr)
                    self.assertIn("sandbox", result.stderr)
            folder.chmod(0o755)
        self.assertEqual(am.list_inbox(box, "builder"), [])

    @unittest.skipIf(not POSIX or os.geteuid() == 0, "needs access rights that hold")
    def test_a_mailbox_with_closed_agents(self):
        """[AM-31] Another account that made its mailbox with umask 077, but left the top open."""
        box = self.make_mailbox(("planner",))
        (box / "planner").chmod(0)
        try:
            result = self.run_cli("init", "--mailbox", str(box), "--agent", "builder", "--describe", "x")
        finally:
            (box / "planner").chmod(0o755)
        self.assertEqual((result.returncode, len(result.stderr.splitlines())), (2, 1), result.stderr)
        self.assertIn("share --mailbox", result.stderr)

    def test_a_sandbox_and_a_file_elsewhere(self):
        """[AM-31]"""
        box = self.root / "box"
        line = am.explain(PermissionError(errno.EPERM, "Operation not permitted", str(box / "a")), box)
        self.assertIn(f"add {box}", line)
        self.assertNotIn("share", line)
        line = am.explain(PermissionError(errno.EACCES, "Permission denied", str(self.root / "body")), box)
        self.assertNotIn("share", line)

    def test_locate_prints_path(self):
        """[AM-01]"""
        folder = self.root / "deck"
        folder.mkdir()
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = am.main(["locate", "--path", str(folder)])
        self.assertEqual(code, 0)
        self.assertEqual(buf.getvalue().strip(), str(folder / ".agent-mail"))


if __name__ == "__main__":
    unittest.main()
