#!/usr/bin/env python3
"""File-based mail between agent sessions on one machine.

Commands:
  locate  print the mailbox path for a session folder
  init    create an agent's inbox/ and done/, list it in README.md, and
          exclude the mailbox from git when it is inside a repository
  share   let other user accounts of this machine use the mailbox
  send    write a message to another agent's inbox (.tmp, then rename)
  reply   answer a message: to its sender, with reply-to set
  list    print the .md messages in an inbox, oldest first
  done    move handled messages from inbox/ to done/
  watch   wait until a message is in an inbox, print the names, and exit
  check   print files in the mailbox that are not messages

Standard library only. Errors exit with status 2 and one line on stderr.
"""

import argparse
import contextlib
import datetime as dt
import errno
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

WINDOWS = os.name == "nt"
MAILBOX_DIR = ".agent-mail"
KINDS = (
    "builder-task", "info", "question", "answer", "blocked",
    "ready-for-review", "review-posted",
)
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
TOPIC_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,59}")
README_HEAD = """# Agent Mail

Messages between agent sessions. The protocol is in the agent-mail skill.
This folder holds messages only: work goes in the project, and a message
points to it by path or branch.

## Sessions

"""
# Rights on a macOS folder, for itself and for all that is made in it later,
# and the same rights on a file.
MAC_FOLDER = ("list,add_file,search,delete,add_subdirectory,delete_child,"
              "readattr,writeattr,readextattr,writeextattr,readsecurity,"
              "file_inherit,directory_inherit")
MAC_FILE = ("read,write,delete,append,"
            "readattr,writeattr,readextattr,writeextattr,readsecurity")


class MailError(Exception):
    """A problem the caller must fix; printed without a traceback."""


def _check_name(value, what):
    if not NAME_RE.fullmatch(value or ""):
        raise MailError(
            f"{what} {value!r}: use lower-case letters, digits and hyphens")
    return value


def _one_line(value, what):
    if value and value.splitlines() != [value]:
        raise MailError(f"{what} must be one line")
    return value


def _find_git(start):
    """Return (main checkout, common git dir, checkout of start), or Nones."""
    path = Path(start).resolve()
    for folder in (path, *path.parents):
        dot_git = folder / ".git"
        if dot_git.is_dir():
            return folder, dot_git, folder
        if dot_git.is_file():
            text = dot_git.read_text(encoding="utf-8").strip()
            if not text.startswith("gitdir:"):
                raise MailError(f"cannot read {dot_git}")
            git_dir = Path(text[len("gitdir:"):].strip())
            if not git_dir.is_absolute():
                git_dir = folder / git_dir
            common = git_dir
            commondir = git_dir / "commondir"
            if commondir.is_file():
                rel = commondir.read_text(encoding="utf-8").strip()
                common = Path(os.path.normpath(git_dir / rel))
            if common.name == ".git":
                return common.parent, common, folder
            return folder, common, folder
    return None, None, None


def locate(path, scope="repo"):
    """Return the mailbox path for a session working in path.

    scope "repo": the repository root (the main checkout for a worktree),
    or the folder itself when it is not in a git repository.
    scope "owner": the parent folder of that root.
    """
    root, _, _ = _find_git(path)
    if root is None:
        root = Path(path).resolve()
    if scope == "owner":
        root = root.parent
    elif scope != "repo":
        raise MailError(f"unknown scope {scope!r}")
    return root / MAILBOX_DIR


def _add_line(path, line, head=""):
    """Add a line at the end of a file, or start the file with head."""
    text = (path.read_text(encoding="utf-8", errors="replace")
            if path.exists() else "")
    # Opened to append, so that two sessions do not overwrite each other.
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        if not text:
            handle.write(head)
        elif not text.endswith("\n"):
            handle.write("\n")
        handle.write(line + "\n")


def _exclude_from_git(mailbox):
    folder = mailbox.parent.resolve()
    _, common, top = _find_git(folder)
    if top is None:
        return
    exclude = common / "info" / "exclude"
    line = f"/{(folder / mailbox.name).relative_to(top).as_posix()}/"
    try:
        if exclude.exists() and line in exclude.read_text(
                encoding="utf-8", errors="replace").splitlines():
            return
        exclude.parent.mkdir(exist_ok=True)
        _add_line(exclude, line)
    except OSError as exc:
        raise MailError(
            f"the mailbox is ready, but {exclude} cannot be changed "
            f"({exc.strerror}). Add the line {line} to it, or run init from a "
            "session that may, so that Git ignores the messages") from exc


def init_mailbox(mailbox, agent, describe):
    """Create the agent's folders and list the agent in README.md."""
    mailbox = Path(os.path.abspath(mailbox))
    _check_name(agent, "agent name")
    _one_line(describe, "description")
    if (mailbox / "README.md").exists() and not _has_inbox(mailbox):
        raise MailError(f"{mailbox} is a folder with other files, and not a "
                        "mailbox; locate prints the mailbox of a folder")
    for sub in ("inbox", "done"):
        (mailbox / agent / sub).mkdir(parents=True, exist_ok=True)
    readme = mailbox / "README.md"
    listed = readme.read_text(encoding="utf-8") if readme.exists() else ""
    if not any(line.startswith(f"- {agent}:") for line in listed.splitlines()):
        _add_line(readme, f"- {agent}: {describe}", README_HEAD)
    _exclude_from_git(mailbox)
    return mailbox


def _run(command, paths, still):
    """Run the command for the paths that are still what they were."""
    for start in range(0, len(paths), 500):
        now = [str(path) for path in paths[start:start + 500] if still(path)]
        if not now:
            continue
        done = subprocess.run([*command, *now], capture_output=True, text=True)
        if done.returncode:
            raise MailError(f"{command[0]}: {' '.join(done.stderr.split())}")


def share(mailbox, accounts):
    """Let the accounts, and the present one, use the mailbox.

    Return the accounts that got the rights, and the accounts whose own files
    were left as they are.
    """
    if sys.platform != "darwin" and not sys.platform.startswith("linux"):
        raise MailError("share works on macOS and Linux only")
    import pwd
    mac = sys.platform == "darwin"
    if not mac and not shutil.which("setfacl"):
        raise MailError("share needs the program setfacl (package acl)")

    mailbox = Path(os.path.abspath(mailbox))
    if mailbox.is_dir() and not os.access(mailbox, os.R_OK | os.W_OK | os.X_OK):
        raise MailError(f"{mailbox} is closed for this account; "
                        f"{_account(mailbox.stat().st_uid)} must run share")
    if (mailbox.is_symlink() or not (mailbox / "README.md").is_file()
            or not _has_inbox(mailbox)):
        raise MailError(f"{mailbox} is not a mailbox; run init first")
    strays = stray_paths(mailbox)
    if strays:
        raise MailError(f"{strays[0]} in the mailbox is not a message; move "
                        "out what the command check lists, then run share")
    users = {}
    for name in accounts:
        try:
            users[name] = pwd.getpwnam(name).pw_uid
        except KeyError:
            raise MailError(f"this machine has no account {name!r}") from None
    uid = os.getuid()
    users[pwd.getpwuid(uid).pw_name] = uid

    # Only the owner of a file can change its rights.
    own, others = [], set()
    for path in (mailbox, *mailbox.rglob("*")):
        try:
            owner = path.lstat().st_uid
        except FileNotFoundError:  # a session has just moved it
            continue
        if owner == uid:
            own.append(path)
        else:
            others.add(owner)
    others = sorted(_account(owner) for owner in others)
    if not own:
        raise MailError(f"nothing in {mailbox} belongs to this account; "
                        f"{', '.join(others)} must run share")
    folders = [path for path in own if _is_folder(path)]
    files = [path for path in own if _is_message(path)]
    for name, number in users.items():
        if mac:
            # +a and +ai merge with an entry that is there, but not with each
            # other. What is in the mailbox has its entry from the folder.
            top = [path for path in folders if path == mailbox]
            below = [path for path in folders if path != mailbox]
            for how, rights, paths, still in (
                    ("+a", MAC_FOLDER, top, _is_folder),
                    ("+ai", MAC_FOLDER, below, _is_folder),
                    ("+ai", MAC_FILE, files, _is_message)):
                _run(["/bin/chmod", "-h", how, f"user:{name} allow {rights}"],
                     paths, still)
        else:
            # A default list replaces the umask, so it also closes what is
            # new for everybody else.
            _run(["setfacl", "-m", f"u:{number}:rwx,d:u:{number}:rwx,"
                  "d:g::---,d:o::---"], folders, _is_folder)
            _run(["setfacl", "-m", f"u:{number}:rw"], files, _is_message)
    return list(users), others


def _account(uid):
    import pwd
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def _is_message(path):
    """A file of its own: no link, and no second name of a file elsewhere."""
    try:
        info = path.lstat()
    except FileNotFoundError:  # a session has just moved it
        return False
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1


def _is_folder(path):
    return path.is_dir() and not path.is_symlink()


def _exists_as_folder(path):
    """Like is_dir, but a refused access is an error and not a no."""
    try:
        return stat.S_ISDIR(path.stat().st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _has_inbox(folder):
    return any(_exists_as_folder(path / "inbox") for path in folder.iterdir())


def _inbox(mailbox, agent):
    inbox = Path(mailbox) / _check_name(agent, "agent name") / "inbox"
    if not _exists_as_folder(inbox):
        raise MailError(f"no inbox for {agent!r} in {mailbox}; run init first")
    return inbox


def send(mailbox, sender, to, kind, topic, body, reply_to=None, pr=None,
         head=None, related_pr=None, write_scope=None, needs_user=False):
    """Write one message to the receiver's inbox; return its file name."""
    _check_name(sender, "sender")
    inbox = _inbox(mailbox, to)
    if kind not in KINDS:
        raise MailError(f"unknown kind {kind!r}; use one of {', '.join(KINDS)}")
    if not TOPIC_RE.fullmatch(topic or ""):
        raise MailError(
            f"topic {topic!r}: use lower-case letters, digits and hyphens")
    if kind == "builder-task" and not write_scope:
        raise MailError("a builder-task message must state its write scope")
    fields = [("from", sender), ("to", to), ("kind", kind)]
    for key, value in (("reply-to", reply_to), ("pr", pr), ("head", head),
                       ("related-pr", related_pr),
                       ("write-scope", write_scope)):
        if value:
            fields.append((key, _one_line(value, key)))
    fields.append(("needs-user", "true" if needs_user else "false"))
    header = "".join(f"{key}: {value}\n" for key, value in fields)
    text = f"---\n{header}---\n\n{body}"
    if not text.endswith("\n"):
        text += "\n"

    base = f"{_stamp()}-{sender}-{topic}"
    name, n = base, 1
    while not _deliver(inbox, name, text):
        n += 1
        name = f"{base}-{n}"
    return name + ".md"


def _stamp():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _create(path):
    """Open a new file. A name that is taken raises FileExistsError."""
    for wait in [0.01] * 200 + [None]:
        try:
            return open(path, "x", encoding="utf-8", newline="\n")
        except PermissionError:
            # Windows refuses a name for a moment after another sender
            # renamed or removed the file. Every other refusal is an error.
            if not WINDOWS or wait is None:
                raise
            time.sleep(wait)


def _deliver(inbox, name, text):
    """Write the message, or return False if the name is taken."""
    tmp, final = inbox / (name + ".tmp"), name + ".md"
    try:
        handle = _create(tmp)
    except FileExistsError:
        return False
    try:
        with handle:
            handle.write(text)
        # Nobody else can take the name while this .tmp file is there.
        if not any((folder / final).exists()
                   for folder in (inbox, inbox.parent / "done")):
            os.replace(tmp, inbox / final)
            return True
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise
    tmp.unlink()
    return False


def read_header(path):
    """Return the header fields of a message file as a dict."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---":
        raise MailError(f"{Path(path).name} has no header")
    fields = {}
    for line in lines[1:]:
        if line == "---":
            return fields
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    raise MailError(f"{Path(path).name} has no end to its header")


def reply(mailbox, agent, message, kind, body, topic=None, pr=None,
          head=None, related_pr=None, write_scope=None, needs_user=False):
    """Reply to a message in the agent's inbox or done/; return the name.

    The reply goes to the sender, with reply-to set to the message's file
    name. Topic, pr and head come from the original unless given.
    """
    inbox = _inbox(mailbox, agent)
    if Path(message).name != message:
        raise MailError(f"{message!r} is not a message file name")
    for folder in (inbox, inbox.parent / "done"):
        if (folder / message).is_file():
            original = read_header(folder / message)
            break
    else:
        raise MailError(f"{message} is not in the inbox or done/ of {agent}")
    sender = original.get("from", "")
    if topic is None:
        prefix = re.match(r"^\d{8}T\d{6}Z-" + re.escape(sender) + "-", message)
        topic = message[prefix.end():-3][:60] if prefix else "reply"
    return send(mailbox, agent, sender, kind, topic, body, reply_to=message,
                pr=pr or original.get("pr"), head=head or original.get("head"),
                related_pr=related_pr, write_scope=write_scope,
                needs_user=needs_user)


def list_inbox(mailbox, agent):
    """Return the .md message names in the agent's inbox, oldest first."""
    found = []
    for path in _inbox(mailbox, agent).iterdir():
        if path.suffix == ".md" and _is_message(path):
            with contextlib.suppress(FileNotFoundError):
                # The name has the second; the time of the file has the rest.
                found.append((path.name[:16], path.stat().st_mtime_ns,
                              path.name))
    return [name for _, _, name in sorted(found)]


def mark_done(mailbox, agent, name):
    """Move one handled message from inbox/ to done/."""
    inbox = _inbox(mailbox, agent)
    if Path(name).name != name or not name.endswith(".md"):
        raise MailError(f"{name!r} is not a message file name")
    source = inbox / name
    if not source.is_file():
        raise MailError(f"{name} is not in {inbox}")
    done = inbox.parent / "done"
    done.mkdir(exist_ok=True)
    if (done / name).exists():
        raise MailError(f"{name} is already in done/, with another content")
    os.replace(source, done / name)


def stray_paths(mailbox):
    """Return paths (relative to the mailbox) that are not messages."""
    mailbox = Path(mailbox)
    strays = []

    def entries(folder):
        # macOS puts .DS_Store in each folder that its user opens.
        return sorted(path for path in folder.iterdir()
                      if path.name != ".DS_Store" or not _is_message(path))

    for entry in entries(mailbox):
        if entry.name == "README.md" and _is_message(entry):
            continue
        if (not _is_folder(entry) or not NAME_RE.fullmatch(entry.name)
                or not (entry / "inbox").is_dir()):
            strays.append(entry.relative_to(mailbox))
            continue
        for sub in entries(entry):
            if sub.name not in ("inbox", "done") or not _is_folder(sub):
                strays.append(sub.relative_to(mailbox))
                continue
            strays += [item.relative_to(mailbox) for item in entries(sub)
                       if (item.suffix not in (".md", ".tmp")
                           or not _is_message(item)) and os.path.lexists(item)]
    return strays


def watch(mailbox, agent, timeout=1800.0, interval=1.0):
    """Wait until the inbox holds a message; return the names, or [] on
    timeout."""
    deadline = time.monotonic() + timeout
    while True:
        names = list_inbox(mailbox, agent)
        if names:
            return names
        if time.monotonic() >= deadline:
            return []
        time.sleep(interval)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise MailError(f"{message}; {self.prog} --help shows the command")


def seconds(text):
    value = float(text)
    if not 0 <= value <= 10**7:
        raise ValueError
    return value


def _parser():
    parser = _Parser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("locate", help="print the mailbox path")
    p.add_argument("--path", default=".", help="session folder (default .)")
    p.add_argument("--scope", choices=("repo", "owner"), default="repo")

    def mailbox_args(p, agent=True):
        p.add_argument("--mailbox", required=True, type=Path)
        if agent:
            p.add_argument("--agent", required=True)

    p = sub.add_parser("init", help="add an agent to a mailbox")
    mailbox_args(p)
    p.add_argument("--describe", required=True,
                   help="one line: harness and what the session works on")

    p = sub.add_parser("share", help="let other accounts use a mailbox")
    mailbox_args(p, agent=False)
    p.add_argument("--account", required=True, action="append",
                   help="name of a user account; repeat it for more")

    p = sub.add_parser("send", help="send a message; body from stdin")
    mailbox_args(p, agent=False)
    p.add_argument("--from", dest="sender", required=True)
    p.add_argument("--to", required=True)
    p.add_argument("--kind", required=True, choices=KINDS)
    p.add_argument("--topic", required=True)
    p.add_argument("--body-file", type=Path,
                   help="read the body from this file instead of stdin")
    p.add_argument("--reply-to")
    p.add_argument("--pr")
    p.add_argument("--head")
    p.add_argument("--related-pr")
    p.add_argument("--write-scope")
    p.add_argument("--needs-user", action="store_true")

    p = sub.add_parser("reply", help="reply to a message; body from stdin")
    mailbox_args(p)
    p.add_argument("--message", required=True,
                   help="file name of the message you answer")
    p.add_argument("--kind", required=True, choices=KINDS)
    p.add_argument("--topic", help="default: the original message's topic")
    p.add_argument("--body-file", type=Path)
    p.add_argument("--pr")
    p.add_argument("--head")
    p.add_argument("--related-pr")
    p.add_argument("--write-scope")
    p.add_argument("--needs-user", action="store_true")

    p = sub.add_parser("list", help="list waiting messages")
    mailbox_args(p)

    p = sub.add_parser("done", help="move handled messages to done/")
    mailbox_args(p)
    p.add_argument("names", nargs="+")

    p = sub.add_parser("watch", help="wait for a message, then exit")
    mailbox_args(p)
    p.add_argument("--timeout", type=seconds, default=1800.0,
                   help="seconds before giving up (default 1800)")
    p.add_argument("--interval", type=seconds, default=1.0)

    p = sub.add_parser("check", help="list files that are not messages")
    mailbox_args(p, agent=False)
    return parser


def _body(args):
    if args.body_file:
        body = args.body_file.read_text(encoding="utf-8")
    else:
        body = sys.stdin.read() if sys.stdin else ""
    if not body.strip():
        raise MailError("the message body is empty")
    return body


def explain(exc, mailbox):
    """Say in one line what failed, and what to do about a closed mailbox."""
    path = exc.filename or mailbox
    text = f"cannot use {path}: {exc.strerror}"
    if mailbox is None:
        return text
    folder = os.path.abspath(mailbox)
    sandbox = f"add {folder} to the folders that your agent's sandbox may write"
    if exc.errno in (errno.EPERM, errno.EROFS):
        return f"{text}. In a sandbox, {sandbox}"
    inside = Path(folder) in (Path(os.path.abspath(path)),
                              *Path(os.path.abspath(path)).parents)
    if exc.errno == errno.EACCES and inside:
        if not hasattr(os, "getuid"):
            return f"{text}. In a sandbox, {sandbox}"
        return (f"{text}. If another account owns it, that account runs: share "
                f"--mailbox {folder} --account {_account(os.getuid())}. "
                f"If not, {sandbox}")
    return text


def main(argv=None):
    args = None
    try:
        args = _parser().parse_args(argv)
        if args.command == "locate":
            print(locate(args.path, args.scope))
        elif args.command == "init":
            print(init_mailbox(args.mailbox, args.agent, args.describe))
        elif args.command == "share":
            users, others = share(args.mailbox, args.account)
            print(f"{', '.join(users)} can use {args.mailbox}")
            if others:
                print(f"left as they are: the files of {', '.join(others)}. To "
                      "give a further account rights on them, their owner runs "
                      "share too")
        elif args.command == "send":
            print(send(args.mailbox, args.sender, args.to, args.kind,
                       args.topic, _body(args), reply_to=args.reply_to,
                       pr=args.pr, head=args.head, related_pr=args.related_pr,
                       write_scope=args.write_scope,
                       needs_user=args.needs_user))
        elif args.command == "reply":
            print(reply(args.mailbox, args.agent, args.message, args.kind,
                        _body(args), topic=args.topic, pr=args.pr,
                        head=args.head, related_pr=args.related_pr,
                        write_scope=args.write_scope,
                        needs_user=args.needs_user))
        elif args.command == "list":
            for name in list_inbox(args.mailbox, args.agent):
                print(name)
        elif args.command == "done":
            for name in args.names:
                mark_done(args.mailbox, args.agent, name)
        elif args.command == "watch":
            names = watch(args.mailbox, args.agent, args.timeout, args.interval)
            if names:
                print("\n".join(names))
            else:
                print(f"no mail in {args.timeout:g} seconds; "
                      "start the watch again")
        elif args.command == "check":
            for path in stray_paths(args.mailbox):
                print(path)
    except MailError as exc:
        print(f"agent_mail: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"agent_mail: {explain(exc, getattr(args, 'mailbox', None))}",
              file=sys.stderr)
        return 2
    except UnicodeError:
        print("agent_mail: the text is not UTF-8", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    for stream, errors in ((sys.stdin, "strict"), (sys.stdout, "backslashreplace"),
                           (sys.stderr, "backslashreplace")):
        if stream:
            stream.reconfigure(encoding="utf-8", errors=errors)
    sys.exit(main())
