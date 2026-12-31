"""Stop and go on with work of agent sessions, on any machine and with any agent.

SKILL.md in the folder above says when to use each command. Exit codes: 0 done, 1 Git or the
connection failed, 2 wrong command, 3 refused. Needs Git 2.31 and Python 3.9 or later, and nothing else.

Without this program, the note of a branch can be read with:
    git fetch origin refs/work/<branch> && git show FETCH_HEAD:note.md
"""

import argparse
import atexit
import contextlib
import ctypes
import filecmp
import functools
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

VERSION = "2.0.0"
FORMAT = 2
STATES = ("working", "handed-over", "paused", "done")
SETTINGS = ".agents/work-sessions.json"
MARKER = "work-sessions"
REMAKE = ["node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", "dist", "build",
          "target", "coverage", ".vite", ".turbo", ".next", ".gradle", ".DS_Store", "*.tsbuildinfo", "*.pyc"]
WORDS_HELP = "the user's own words, typed in this session"


class Refused(Exception):
    """The rules do not allow this step."""


# --- Git and names

def environment():
    """Git settings that a hook gives would point to another repository, and a question would block an agent."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_COMMON_DIR")}
    env.update(GIT_TERMINAL_PROMPT="0", LC_ALL="C", GCM_INTERACTIVE="never", GIT_OPTIONAL_LOCKS="0",
               GIT_NO_REPLACE_OBJECTS="1")  # what is published and deleted are the real commits
    return env


ENV = environment()
LIMITS = {"ls-remote": 45, "fetch": 1800, "push": 1800}  # seconds for a server


def output(*args, at=None, text=None, env=None, ok=(0,)):
    """Bytes in and out: in text mode Python on Windows would write a carriage return into the names of files."""
    given = None if text is None else text.encode("utf-8", "surrogateescape")
    limit = next((LIMITS[one] for one in args if one in LIMITS), None)
    with subprocess.Popen(["git", "-c", "log.showSignature=false", *map(str, args)], cwd=at, env=env or ENV, stdin=subprocess.DEVNULL if given is None else subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True) as program:  # Ctrl-C reaches only this program
        try:
            out, err = program.communicate(given, limit)
        except BaseException as error:
            if limit is not None:  # end also the helpers of Git, such as ssh
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(program.pid)], capture_output=True)
                else:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(program.pid, signal.SIGKILL)
                program.communicate()
            if not isinstance(error, subprocess.TimeoutExpired):
                raise
            raise subprocess.CalledProcessError(1, program.args, b"", f"the server does not answer within {limit} seconds".encode()) from None
    done = subprocess.CompletedProcess(program.args, program.returncode, out, err)
    if b"could not open directory" in done.stderr:
        raise Refused(f"Git cannot read a folder: {done.stderr.decode('utf-8', 'replace').strip()}")
    if done.returncode not in ok:
        raise subprocess.CalledProcessError(done.returncode, done.args, done.stdout, done.stderr)
    return done.stdout.decode("utf-8", "surrogateescape").strip("\r\n")


def listen():
    """When somebody stops this program, stop its push too, and undo what is half done."""
    signals = [getattr(signal, name) for name in ("SIGTERM", "SIGHUP", "SIGINT") if hasattr(signal, name)]

    def stop(number, _):
        LIMITS.update(dict.fromkeys(LIMITS, 30))  # from here on there is only the way back, and no second signal stops it
        for each in signals:
            signal.signal(each, lambda *_: None)
        sys.exit(128 + number)
    for each in signals:
        signal.signal(each, stop)


def reach(at, env=None):
    """The environment for a command that talks to a server: ssh must not ask either."""
    env = dict(env or ENV)
    if not any(name in env for name in ("GIT_SSH_COMMAND", "GIT_SSH")) and not setting("core.sshCommand", at=at):
        env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes"
    return env


def setting(name, *where, at=None):
    return output("config", *where, "--get", name, at=at, ok=(0, 1, 128))


def repository_name(url):
    """The last one or two parts of an address, without a host, a drive or an account."""
    url = re.sub(r"^\w[\w+.-]+://[^/]*/|^[^/\\:]*:(?=[/\\])|^[^/\\:]+:", "", url.rstrip("/\\"))
    return "/".join([part for part in re.split(r"[/:\\]", re.sub(r"\.git$", "", url)) if part][-2:])


def without_secret(url):
    return re.sub(r"^(https?://)[^/@]*@", r"\1", re.sub(r"^(\w+://[^/:@]*):[^/@]*@", r"\1@", url))


def remote_of(at):
    """The name of the remote that the project comes from."""
    names = output("remote", at=at, ok=(0, 128)).split()
    if "origin" in names or len(names) < 2:
        return "origin" if "origin" in names else "".join(names)
    branch = output("branch", "--show-current", at=at, ok=(0, 128))
    given = setting(f"branch.{branch}.remote", at=at) if branch else ""
    return given if given in names else ""


def address(at, *how, remote=None):
    remote = remote_of(at) if remote is None else remote
    url = output("remote", "get-url", *how, remote, at=at) if remote else ""
    return str((main_checkout(at) / url).resolve()) if re.match(r"\.{1,2}[/\\]", url) else url


def version(text):
    return tuple((*map(int, re.findall(r"\d+", text)), 0, 0)[:3])


def now():
    return datetime.now(timezone.utc)


def stamp():
    return now().isoformat(timespec="seconds")


# --- This place

def home():
    given = os.environ.get("WORK_SESSIONS_HOME")
    if given:
        return Path(given)
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "work-sessions"
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "work-sessions"


def patiently(action):
    """On Windows, a file cannot be replaced while another program reads it."""
    for _ in range(50 if os.name == "nt" else 0):
        try:
            return action()
        except PermissionError:
            time.sleep(0.05)
    return action()


def load(name, default):
    try:
        return json.loads(patiently(lambda: (home() / name).read_text(encoding="utf-8")))
    except (FileNotFoundError, NotADirectoryError):
        return default


def store(name, data):
    handle, path = tempfile.mkstemp(dir=home(), prefix=name)
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)
    patiently(lambda: os.replace(path, home() / name))


@contextlib.contextmanager
def alone():
    """One program at a time changes the files of this place. The system takes the lock away when a program ends."""
    try:
        home().mkdir(parents=True, exist_ok=True)
        file = open(home() / "lock", "a+b")  # noqa: SIM115
    except OSError as error:
        raise RuntimeError(f"{home()} cannot be written ({error.strerror}). Ask the user for permission to write there, "
                           "or set WORK_SESSIONS_HOME to a folder that stays.") from None
    with file:
        if os.name == "nt":
            import msvcrt
            for wait in range(600):
                try:
                    file.seek(0)
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if wait == 599:
                        raise RuntimeError("another program of work-sessions does not end") from None
                    time.sleep(0.1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX)
        yield


def machine():
    """A sign of this machine and home. One home can be on several machines, or be copied to another one."""
    name = os.environ.get("WORK_SESSIONS_PLACE", "")
    with contextlib.suppress(OSError):
        if name:
            pass
        elif platform.system() == "Linux":
            name = Path("/etc/machine-id").read_text(encoding="ascii")
        elif platform.system() == "Darwin":
            listed = subprocess.run(["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], capture_output=True, stdin=subprocess.DEVNULL)
            name = "".join(re.findall(r'"IOPlatformUUID" = "(.*)"', listed.stdout.decode("utf-8", "replace")))
        elif os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                name = winreg.QueryValueEx(key, "MachineGuid")[0]
    if not name.strip() and platform.system() in ("Darwin", "Windows"):
        raise RuntimeError("This system does not tell which machine it is, for example because of a sandbox. Ask the user for permission "
                           "to run this command outside it. Or give the machine a name that stays, in WORK_SESSIONS_PLACE.")
    return hashlib.sha256(f"{name.strip()} {os.path.realpath(home())}".encode()).hexdigest()[:16]


def this_place(name=None):
    sign = machine()
    place = load("places.json", {}).get(sign)
    if name or not place:
        with alone():
            places = load("places.json", {})
            place = places.get(sign) or {"id": secrets.token_hex(6)}
            system = "wsl" if "microsoft" in platform.release().lower() else (platform.system() or "place").lower()
            place["label"] = name or place.get("label") or f"{system}-{place['id'][:4]}"
            store("places.json", {**places, sign: place})
    return place


def known_place():
    """The identifier of this place, or an empty text. It writes nothing."""
    try:
        return load("places.json", {}).get(machine(), {}).get("id", "")
    except (RuntimeError, OSError):
        return ""


def my_folders():
    """The recorded folders of this place. A folder that Git has moved is found by its marker."""
    here, found = this_place()["id"], {}
    for key, one in load("folders.json", {}).items():
        if one["place"] != here:
            continue
        if not Path(one["path"]).exists() and Path(one["main"]).is_dir():
            with contextlib.suppress(subprocess.CalledProcessError):
                for path in worktrees(one["main"]):
                    if path.is_dir() and marked(path) == key:
                        one = {**one, "path": str(path)}
                        change_folders(lambda folders, key=key, one=one: folders.update({key: one}))
                        break
        found[key] = one
    return found


def change_folders(change):
    with alone():
        folders = load("folders.json", {})
        result = change(folders)
        store("folders.json", folders)
    return result


# --- The project

def plain(name):
    short = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return short or (f"p-{hashlib.sha256(name.encode()).hexdigest()[:8]}" if name else "")


class Project:
    """The settings of the project around a folder, if there is one."""

    def __init__(self, at):
        self.top, self.settings = None, {}
        try:
            self.top = Path(output("rev-parse", "--show-toplevel", at=at))
        except subprocess.CalledProcessError as error:
            if "not a git repository" not in reason(error):
                raise
        text = self.settings_text(at)
        if text:
            try:
                self.settings = json.loads(text)
                lists = [self.settings.get(name, []) for name in ("data", "remake")]
                if not all(isinstance(one, list) and all(isinstance(name, str) for name in one) for one in lists):
                    raise ValueError("data and remake are lists of texts")
            except (ValueError, AttributeError) as error:
                raise Refused(f"{SETTINGS}: {error}") from None
        least = str(self.settings.get("least_version", "0"))
        if version(least) > version(VERSION):
            raise Refused(f"This project needs work-sessions {least} or later; this is {VERSION}. "
                          "Show the user the install command in AGENTS.md of the project.")

    def settings_text(self, at):
        """The settings of this folder. An old branch can be without them: then those of the main checkout or the main branch."""
        for folder in [self.top, main_checkout(self.top)] if self.top else [at, *at.parents]:
            if (folder / SETTINGS).is_file():
                return (folder / SETTINGS).read_text(encoding="utf-8-sig")
        remote = remote_of(self.top) if self.top else ""
        return output("show", f"refs/remotes/{remote}/HEAD:{SETTINGS}", at=self.top, ok=(0, 128)).lstrip("\ufeff") if remote else ""

    def data(self):
        return [name.strip("/") for name in self.settings.get("data", [])]

    def remakeable(self):
        return [*REMAKE, *self.settings.get("remake", [])]


def worktrees(at):
    """The real path of each worktree with what Git says about it. The first one is the main checkout."""
    blocks = output("worktree", "list", "--porcelain", at=at).split("\n\n")
    return {Path(os.path.realpath(block.splitlines()[0].split(" ", 1)[1])): block for block in blocks if block.strip()}


def main_checkout(at):
    return next(iter(worktrees(at)))


# --- Who

def person(at):
    """The address that a commit made here gets, and the one that .mailmap gives for it. Nothing that Git makes up from the machine."""
    try:
        full = re.sub(r" \d+ [+-]\d+$", "", output("-c", "user.useConfigOnly=true", "var", "GIT_AUTHOR_IDENT", at=at))
    except subprocess.CalledProcessError:
        return ""
    return re.search(r"<([^<>]*)>$", output("check-mailmap", full, at=at))[1].lower()


def need_person(at):
    who = person(at)
    if not who:
        raise Refused("Git has no name and address for commits here, so nobody can see whose note this is. Ask the user for the ones that they "
                      "use in this repository, then: git config user.name <name>, and git config user.email <address>")
    return who


# --- Notes

def in_the_way(one, branch):
    return one.startswith(f"{branch}/") or branch.startswith(f"{one}/")


class Notes:
    """The notes on the server of a checkout: one chain of commits for each branch, at refs/work/<branch>."""

    def __init__(self, at, remote=None):
        self.at, self.remote, self.env, self.known = at, remote_of(at) if remote is None else remote, None, {}
        self.alone = not output("remote", at=at)
        if not self.alone and not self.remote:
            raise RuntimeError("This checkout has several remotes and no origin, so it does not say where the notes are. Go to a branch that follows "
                               "one of them, or ask the user which one it is.")
        self.url = str(common_folder(at)) if self.alone else address(at, "--push", remote=self.remote)
        listed = [line.split("\t") for line in output("ls-remote", "--symref", self.url, "HEAD", "refs/work/*", "refs/heads/*", at=at, env=reach(at)).splitlines()]
        self.main = next((what[len("ref: refs/heads/"):] for what, _ in listed if what.startswith("ref: refs/heads/")), "")
        self.refs, self.heads = ({ref[len(top):]: commit for commit, ref in listed if ref.startswith(top)} for top in ("refs/work/", "refs/heads/"))

    def fetch(self, wanted):
        """Get notes without a change to any ref. Where this account may not write, the objects go to a temporary folder."""
        missing = [branch for branch in wanted if self.refs[branch] not in commits(self.at, [self.refs[branch]])]
        if not missing:
            return
        text = "".join(f"refs/work/{branch}\n" for branch in missing)
        how = ("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-auto-maintenance", "--no-recurse-submodules", "--stdin", self.url)
        try:
            output(*how, at=self.at, env=reach(self.at), text=text)
        except subprocess.CalledProcessError:
            objects = output("rev-parse", "--path-format=absolute", "--git-path", "objects", at=self.at)
            if os.access(objects, os.W_OK):
                raise
            temporary = tempfile.TemporaryDirectory(prefix="work-sessions-")
            atexit.register(temporary.cleanup)
            self.env = {**ENV, "GIT_OBJECT_DIRECTORY": temporary.name, "GIT_ALTERNATE_OBJECT_DIRECTORIES": objects}
            output(*how, at=self.at, env=reach(self.at, self.env), text=text)

    def git(self, *args):
        return output(*args, at=self.at, env=self.env)

    def read(self, branch, local=False):
        """The newest note of a branch, or None. With local, the one that this clone has taken or written last."""
        commit = self.seen(branch) if local else self.refs.get(branch)
        if not commit:
            return None
        if commit not in self.known:
            if not local:
                self.fetch([branch])
            try:
                data = json.loads(self.git("show", f"{commit}:state.json"))
                if int(data["format"]) > FORMAT:
                    raise Refused(f"The note of {branch} has a newer format. Update work-sessions; this is {VERSION}.")
                who, name, saved = self.git("log", "-1", "--format=%aE%x00%aN%x00%cI", commit).split("\0")
                note = {"files": "", "left": [0, 0], "words": "", "agent": "", **data, "commit": commit, "who": who.lower(), "name": name, "saved": saved,
                        "place": {"id": str(data["place"]["id"]), "label": str(data["place"]["label"])}, "text": self.git("show", f"{commit}:note.md")}
                if (note["state"] not in STATES or not all(isinstance(note[key], str) for key in ("since", "words", "agent", "files"))
                        or not re.fullmatch(r"([0-9a-f]{40,64})?", note["files"])
                        or note["left"] is not None and [type(number) for number in note["left"]] != [int, int]):
                    raise ValueError
                self.known[commit] = note
            except (ValueError, KeyError, TypeError, subprocess.CalledProcessError):
                raise RuntimeError(f"The note of {branch} is damaged and cannot be read. Tell the user.") from None
        return self.known[commit]

    def seen(self, branch):
        """The note that this clone has taken or written last."""
        return output("rev-parse", "--verify", "--quiet", f"refs/work/{branch}", at=self.at, ok=(0, 1))

    def need_room(self, branch):
        """Git cannot have a ref below the name of another one, such as fix and fix/login. Say it before anything is made."""
        there = next((one for one in sorted(self.refs) if in_the_way(one, branch)), None)
        if there:
            raise Refused(f"Git cannot have a note for {branch} beside the one for {there}. Use another name for the branch. Or, if {there} is done, ask the user "
                          f"about: forget {there}")

    def keep(self, branch, new):
        """Older notes of this clone that the new one does not lead to stay in it under another name, because files can be only there."""
        for name in output("for-each-ref", "--format=%(refname)", "refs/work", at=self.at).split():
            commit = output("rev-parse", name, at=self.at)
            one = name[len("refs/work/"):]
            if in_the_way(one, branch) or one == branch and beyond(self.at, {commit}, {new}):
                kept = f"refs/removed/work/{commit}"
                output("update-ref", kept, commit, at=self.at)
                output("update-ref", "-d", name, commit, at=self.at)
                print(f"The server does not have the older note for {one} that this clone knows. It stays in this clone: git show {kept}:note.md")

    def write(self, branch, data, text, files=""):
        """One more commit on the note that was read. Git refuses it when another one came first. The commit with saved files is its second parent."""
        old = self.refs.get(branch)
        kept = {key: data[key] for key in ("state", "since", "words", "agent", "place", "files", "left")}

        def commit(parents, **more):
            blobs = {"state.json": json.dumps({"format": FORMAT, "branch": branch, **kept, **more}, indent=2, ensure_ascii=False) + "\n", "note.md": text}
            tree = "".join(f"100644 blob {output('hash-object', '-w', '--stdin', text=blobs[name], at=self.at)}\t{name}\n" for name in sorted(blobs))
            return output("commit-tree", output("mktree", text=tree, at=self.at), *(part for one in parents for part in ("-p", one)),
                          "-m", f"{kept['state']}: {branch}", at=self.at)
        first = [old] if old else [commit([], files="")] if files else []  # so the second parent is always the files
        new = commit([*first, *([files] if files else [])])
        ref = f"refs/work/{branch}"
        try:  # a hook of the repository must see the files, but not each note
            output("push", "--quiet", *([] if files else ["--no-verify"]), "--no-follow-tags", "--no-recurse-submodules", f"--force-with-lease={ref}:{old or ''}",
                   self.url, f"{new}:{ref}", at=self.at, env=reach(self.at))
            self.keep(branch, new)
            output("update-ref", ref, new, at=self.at)
        except subprocess.CalledProcessError:
            there = "".join(output("ls-remote", self.url, ref, at=self.at, env=reach(self.at)).split()[:1])
            if there != new:  # equal: the push arrived, only its answer was lost
                if there != (old or ""):
                    raise Refused(f"Another session saved a note for {branch} at this moment. Look at it: show {branch}. Then tell the user.") from None
                raise
            self.keep(branch, new)
            output("update-ref", ref, new, at=self.at)
        except BaseException:  # somebody stops this program: the server can have the new note already
            with contextlib.suppress(subprocess.CalledProcessError):
                output("push", "--quiet", "--no-verify", "--no-recurse-submodules", f"--force-with-lease={ref}:{new}", self.url, f"{old or ''}:{ref}",
                       at=self.at, env=reach(self.at))
            raise
        self.refs[branch] = new


def saved_files(at, on_server_=None):
    """The commits with files that the notes of this clone hold. For a submodule, only those that its server has now too."""
    found = []
    for commit in output("for-each-ref", "--format=%(objectname)", "refs/work", at=at).split():
        if on_server_ is None or commit in on_server_:
            found += [line.split()[1] for line in output("log", "--first-parent", "--format=%P", commit, at=at).splitlines() if len(line.split()) == 2]
    return commits(at, found)


def confirm_first(notes, who, confirmed):
    """The first note of a person here needs a yes, because others can read it, and because the address can be a wrong one."""
    if confirmed:
        return
    for branch in notes.refs:
        with contextlib.suppress(Refused, RuntimeError):
            if notes.read(branch)["who"] == who:
                return
    known = output("log", "--all", "--max-count=1", "--format=%H", "--fixed-strings", "--regexp-ignore-case", f"--author=<{who}>", at=notes.at)
    raise Refused(f"No branch of {repository_name(notes.url)} has a note of {who} now, so this can be their first one. Everybody who can read this repository can read notes and saved files. "
                  + ("" if known else f"And no commit in this repository has the address {who}. ")
                  + "Ask the user if this is right, then add --confirm-first.")


def of(note):
    return f"{note['name']} <{note['who']}>"


def headline(branch, note):
    words = f"\n    \"{note['words']}\"" if note["words"] else ""
    agent = f", {note['agent']}" if note["agent"] else ""
    return f"{branch}: {note['state']} since {note['since'][:16]}Z, saved by {of(note)}\n    in {note['place']['label']}{agent}, {note['saved'][:16]}{words}"


def folder_of(main, branch):
    """The worktree of this clone that has the branch, also in the middle of a rebase."""
    trees = worktrees(main)
    for path, text in trees.items():
        if f"branch refs/heads/{branch}" in text.splitlines():
            return path
    for path, text in trees.items():
        with contextlib.suppress(OSError, subprocess.CalledProcessError):
            if "detached" in text.splitlines() and branch_here(path) == branch:
                return path
    return None


def looks(path, branch, notes):
    """How a folder compares with the server's branch."""
    if not path.exists():
        return f"{path}, which is gone"
    try:
        count = len(output("status", "--porcelain", "-uall", at=path).splitlines())
    except (subprocess.CalledProcessError, Refused):
        return f"{path}, here, but Git fails in it: find out why before you work there"
    more, there = "", "" if notes.alone else notes.heads.get(branch)
    if there and not is_in(path, there):
        both = beyond(path, commits(path, ["HEAD"]), commits(path, [there]) or tips(path, "refs/remotes"))
        more = (". But this folder and the server both have commits of their own on this branch, as after a rebase: compare before you go on"
                if both else ". But the server has commits that are not here on this branch: fetch, and compare before you go on")
    step = unfinished(path)
    return f"{path}, here, {count} file(s) without a commit{f', and a step of Git that is not finished ({step})' if step else ''}{more}"


def is_in(path, commit):
    done = subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=path, env=ENV, capture_output=True, stdin=subprocess.DEVNULL)
    return done.returncode == 0


def amount(left):
    """What was only in a folder: the numbers of files and commits, or nothing at all when Git could not tell."""
    if left is None:
        return "an unknown number of files and commits"
    return " and ".join(f"{number} {what}{'' if number == 1 else 's'}" for number, what in zip(left, ("file", "commit")) if number)


def no_branch(branch):
    return f"The server has no branch {branch}: it was never pushed, or it has landed and is deleted. Compare the work with the main branch first"


def where(notes, branch, note):
    """Where the work of a branch is, seen from here."""
    path, here = folder_of(notes.at, branch), known_place()
    if path:
        text = looks(path, branch, notes)
    else:
        text = "no folder here"
    if amount(note["left"]) and note["place"]["id"] != here:
        text += f". When the note was saved, this was only there: {amount(note['left'])}"
    if note["files"]:
        text += ". The note has files without a commit"
    if not notes.alone and branch not in notes.heads:
        text += f". {no_branch(branch)}"
    return text


NEXT = {
    "handed-over": "Take it now, unless the user's message gives another task.",
    "paused": "Do not go on by yourself. Take it when the user says that the work goes on, for example \"continue\".",
    "working": "A session has it, or stopped without a word. Leave it alone, unless it is yours or the user says that you go on with it.",
    "done": "Nothing is left to do. Take it only when the user gives more work for it.",
}


def start(at):
    """What a new session must know before it answers. Changes nothing, and says when it cannot know."""
    try:
        notes = Notes(at)
        notes.fetch(notes.refs)
    except subprocess.CalledProcessError as error:
        raise RuntimeError(f"The notes cannot be read. Do not go on with work of an earlier session. Tell the user.\n{reason(error)}") from None
    who, mine, theirs, failed = person(at), [], [], False
    print(f"You work as {who}." if who else "Git has no address for commits here (user.email), so this cannot tell which work is the user's. Ask them for it.")
    if notes.alone:
        print("This repository has no server, so its notes are only on this machine.")
    for branch in sorted(notes.refs):
        try:
            note = notes.read(branch)
            (mine if note["who"] == who else theirs).append((branch, note))
        except (Refused, RuntimeError) as error:
            print(f"\n{error}")
            failed = True
    if not notes.refs:
        print("No branch has a note.")
    for branch in output("for-each-ref", "--format=%(refname:lstrip=2)", "refs/work", at=at).split():
        if branch not in notes.refs:
            with contextlib.suppress(Refused, RuntimeError):
                note = notes.read(branch, local=True)
                if note["state"] != "done":
                    print(f"\nThis clone has a note that the server does not have. Somebody deleted it there, or this is another server. Ask the user:\n  "
                          f"{headline(branch, note)}\n    git show refs/work/{branch}:note.md")
    for title, group in (("Your work", mine), ("Work of others", theirs)):
        going_on = [(branch, note) for branch, note in group if note["state"] != "done"]
        if going_on:
            print(f"\n{title}:")
        for branch, note in going_on:
            print(f"  {headline(branch, note)}")
            if group is mine:
                print(f"    {where(notes, branch, note)}\n    {NEXT[note['state']]}")
    if any(note["state"] == "done" for _, note in mine):
        print(f"\n{sum(note['state'] == 'done' for _, note in mine)} note(s) of yours say done. See: clean")
    if who:
        list_without_note(notes, who)
    if failed:
        raise RuntimeError("something could not be read, see above")


def main_branch(at, remote):
    """The branch that others start from, as this clone knows it."""
    usual = output("symbolic-ref", "--quiet", "--short", f"refs/remotes/{remote}/HEAD", at=at, ok=(0, 1, 128)) if remote else ""
    names_ = [f"refs/remotes/{remote}/{name}" for name in ("main", "master") if remote] + ["refs/heads/main", "refs/heads/master"]
    return usual or next((name for name in names_ if output("rev-parse", "--verify", "--quiet", name, at=at, ok=(0, 1))), "")


def author_of(at, commit, base):
    """Whose a branch is without a note: address, name and day of the last commit made on it. Not a merge, and nothing that came in with one."""
    how = ("log", "-1", "--first-parent", "--format=%aE%x00%aN%x00%cs", commit)
    address_, name, day = (output(*how, "--no-merges", *([f"^{base}"] if base else []), at=at) or output(*how, at=at)).split("\0")
    return address_.lower(), name, day


def list_without_note(notes, who):
    """The person's branches with commits of their own and no note: the last commit that is no merge says whose a branch is."""
    base = main_branch(notes.at, notes.remote)
    if not base:
        print("\nThis clone does not know the server's main branch, so it cannot tell which other branches are the user's.")
        return
    found = {}
    where_ = ["refs/heads", *([f"refs/remotes/{notes.remote}"] if notes.remote else [])]
    for line in output("for-each-ref", "--sort=-committerdate", f"--no-merged={base}", "--format=%(objectname) %(refname)", *where_, at=notes.at).splitlines():
        commit, ref = line.split(" ", 1)
        name = ref.split("/", 2 if ref.startswith("refs/heads/") else 3)[-1]
        if name not in notes.refs:
            found.setdefault(name, commit)
    mine = []
    for name, commit in found.items():
        author, _, day = author_of(notes.at, commit, base)
        if author == who:
            mine.append(f"  {name}, {day}")
    if mine:
        print("\nYour branches without a note, as this clone knows them. Nobody saved how far they are:\n" + "\n".join(mine[:8]))
        if len(mine) > 8:
            print(f"  and {len(mine) - 8} older ones")


def show(at, branch):
    notes = Notes(at)
    branch = branch or current_branch(at)
    note = notes.read(branch)
    if not note:
        raise Refused(f"{branch} has no note.")
    print(f"{headline(branch, note)}\n    {where(notes, branch, note)}\n    {NEXT[note['state']]}\n\n{note['text'] or '(no text yet)'}")


def branch_here(at):
    """The branch of a folder, also in the middle of a rebase, or an empty text."""
    branch = output("branch", "--show-current", at=at)
    for step in () if branch else ("rebase-merge", "rebase-apply"):
        with contextlib.suppress(OSError):
            branch = (git_folder(at) / step / "head-name").read_text(encoding="utf-8").strip()
    return branch[len("refs/heads/"):] if branch.startswith("refs/heads/") else branch


def current_branch(at):
    branch = branch_here(at)
    if not branch:
        raise Refused(f"{at} is on no branch. Make a branch for the work first.")
    return branch


def check(at):
    notes, branch = Notes(at), current_branch(at)
    note = notes.read(branch)
    if not note:
        raise Refused(f"{branch} has no note.")
    if note["commit"] != notes.seen(branch):
        raise Refused(f"Stop. {of(note)} saved a note for {branch} in {note['place']['label']}, which this clone has not taken. Do not write, push or merge. Tell the user.")
    if note["state"] != "working":
        raise Refused(f"{branch} is {note['state']}. Start nothing, and merge nothing. You may still save your work.")
    print(f"{branch}: this clone has the newest note, and the work goes on.")


def given_text(name):
    try:
        text = sys.stdin.buffer.read().decode("utf-8-sig") if name == "-" else Path(name).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"{name}: {error}") from None
    if not text.strip():
        raise Refused(f"{name} is empty")
    return text.rstrip() + "\n"


def save(args):
    at = Path(output("rev-parse", "--show-toplevel", at=args.repo))
    Project(at)  # refuses a program that is too old
    need_commit(at)
    who, notes = need_person(at), Notes(at)
    branch = args.branch or current_branch(at)
    folder = at if branch_here(at) == branch else folder_of(at, branch)
    folder = folder if folder and folder.exists() else None
    note, seen = notes.read(branch), notes.seen(branch)
    landed = note and args.state == "done" and args.words and not folder  # nothing is lost: the text and the files stay
    if note and note["commit"] != seen and not landed:
        hint = " On the main branch, it is better to make a branch of your own." if folder == main_checkout(at) else ""
        raise Refused(f"{of(note)} saved a note for {branch} on {note['saved'][:16]}, and this clone has not taken it. "
                      f"Look at it: show {branch}. To go on from it: take {branch}.{hint}")
    if note and note["who"] != who and not args.words:
        raise Refused(f"The note of {branch} is of {of(note)}. If the user says that they go on with this work, take the branch first, with their words: take {branch}")
    state = args.state or (note["state"] if note else "working")
    if state == "handed-over" and not args.words and (not note or note["state"] != state):
        raise Refused("With handed-over, the next session goes on by itself. Only the user decides that: give the user's words with --words.")
    if state == "working" and note and note["state"] in ("paused", "done") and not args.words:
        raise Refused(f"{branch} is {note['state']}. Only the user says that the work goes on. Give the user's words with --words.")
    here = output("for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}", at=at)
    if not note:
        base = main_branch(at, notes.remote)
        if not here:
            raise Refused(f"This clone has no branch {branch}.")
        address_, name, _ = author_of(at, here, base)
        own = beyond(at, {here}, commits(at, [base])) if base else branch != notes.main
        if own and address_ != who and not args.words:
            raise Refused(f"{branch} has no note, and its last commit is by {name} <{address_}>. If the user says that they go on with it, give their words with --words.")
    text = given_text(args.file) if args.file else note["text"] if note else ""
    old = files = note["files"] if note else ""
    left = note["left"] if note else [0, 0]
    if args.files:
        if not folder:
            raise Refused(f"No folder here has the branch {branch}.")
        old = files = with_files(folder, branch, notes, args)
        if not files:
            return
    if folder or here and not (note and note["commit"] != seen):
        files, left = only_in(folder, branch, notes, old)
        files = old if args.files else files
    if not note and not args.file and state != "done":
        raise Refused(f"The first note of {branch} needs a text: what the goal is, what is done, and what is next.")
    if not note:
        notes.need_room(branch)
    confirm_first(notes, who, args.confirm_first)
    same = note and note["state"] == state
    place = this_place() if folder or here else note["place"]  # where the rest of the work is
    data = {"state": state, "since": note["since"] if same else stamp(), "words": args.words or (note["words"] if same else ""),
            "agent": args.who or (note["agent"] if note else ""), "place": place, "files": files, "left": left}
    with recorded(folder):
        notes.write(branch, data, text, files if args.files else "")
    print(f"saved: {branch} is {state}" + (", in this repository, so only on this machine" if notes.alone else f", in {repository_name(notes.url)}"))
    step = unfinished(folder) if folder else ""
    if step and state != "done":
        print(f"A step of Git is not finished in this folder ({step}). Say so in the note, or finish it first.")
    if amount(left):
        print(f"This is only in {'this folder' if folder else 'this clone' if here else note['place']['label']}: {amount(left)}. "
              + ("If all of the work has landed, nothing is lost." if state == "done" else "Commit and push, or use --files."))
    missing = differing(folder, old) if folder and old and not files and state != "done" else ""
    if missing:
        print(f"The note does not name the saved files any more. They stay in its history, and are not here like that: {missing}")
    clean_by_itself()


def between(folder, one, other):
    """The names of the files that differ."""
    return {*names(output("diff", "--name-only", "--no-renames", "--ignore-submodules=none", "-z", one, other, at=folder))}


def differing(folder, saved):
    """What was saved with a note and is not like that in this folder, and how to see it."""
    try:
        base = output("merge-base", "HEAD", saved, at=folder, ok=(0, 1)) or f"{saved}~1"
        found = sorted(between(folder, base, saved) & between(folder, saved, whole_tree(folder)))
    except (Refused, OSError, subprocess.CalledProcessError):
        return f"it is not known what. Look: git show --stat {saved}"
    return listed(found, saved)


def listed(found, saved):
    more = f" and {len(found) - 10} more" if len(found) > 10 else ""
    return f"{', '.join(found[:10])}{more}. To see one as it was saved: git show {saved}:<path>" if found else ""


def only_in(folder, branch, notes, saved):
    """What nobody else can get: files without a commit, and commits that no branch of the server has. Also the commit with saved files, as
    long as something here is newer than the server's branches, or a saved file has no commit yet. An older version is better than nothing."""
    try:
        at, tips_, loose, count, kept = folder or notes.at, [f"refs/heads/{branch}", *(["HEAD"] if folder else [])], set(), 0, "" if folder else saved
        if not notes.alone:
            on_server(at, notes.remote, notes.url)  # gets what is new there
            landed, tips_ = commits(at, notes.heads.values()), commits(at, tips_)
            count = int(output("rev-list", "--count", "--stdin", at=at, text=without(tips_, landed | ({saved} if saved else set()))))
            if saved and beyond(at, tips_, landed):
                kept = saved
        if folder:
            hidden = any(line[0] != "H" and os.path.lexists(folder / line[2:]) for line in names(output("ls-files", "-v", "-z", at=folder)))
            if hidden or output("status", "--porcelain", "-uall", "--ignore-submodules=none", at=folder):
                tree = whole_tree(folder)
                loose = between(folder, "HEAD", tree)
                if saved and loose & between(folder, f"{saved}~1", saved) - between(folder, f"{saved}~1", "HEAD"):
                    kept = saved
                if kept:
                    loose = loose & between(folder, saved, tree) | {*filtered(folder, tree)}
            count += 0 if notes.alone else in_submodules(folder)
        return kept, [len(loose), count]
    except (Refused, OSError, subprocess.CalledProcessError):
        return saved, None


def in_submodules(at):
    """How many commits of submodules have not been pushed or saved, as far as this clone knows."""
    total = 0
    for name, used in submodules(at):
        if used:
            inner = Path(at) / name
            count = int(output("rev-list", "--count", "HEAD", "--not", "--remotes", "--tags", "--glob=refs/work/*", at=inner))
            total += (0 if count and given(inner) else count) + in_submodules(inner)
    return total


def take(args):
    main = own_checkout(args.repo)
    need_commit(main)
    project = Project(main)  # refuses before anything is made
    who, notes, branch = need_person(main), Notes(main), args.branch
    if not valid(branch):
        raise Refused(f"{branch!r} cannot be the name of a branch.")
    note = notes.read(branch)
    if args.new and note:
        raise Refused(f"{branch} has a note of {of(note)}. " + (f"It is done. To use this name again, ask the user about: forget {branch}" if note["state"] == "done"
                                                             else "Take it without --new, or use another name."))
    if note and not args.words:
        mine = note["who"] == who
        if not mine:
            raise Refused(f"{branch} is the work of {of(note)}. Never go on with it by yourself. If the user says that you do, give their words with --words.")
        if note["state"] != "handed-over":
            raise Refused(f"{branch} is {note['state']}, in {note['place']['label']}. Only the user says that you go on with it. Then give their words with --words.")
    folder = None if args.new else folder_of(main, branch)
    if folder and not folder.exists():
        raise Refused(is_gone(main, folder))
    if not note and not args.new and not args.words:
        raise Refused(f"{branch} has no note. {last_author(notes, branch)}If the user says that you go on with it, give their words with --words. To begin it, use --new.")
    if not note:
        notes.need_room(branch)
    confirm_first(notes, who, args.confirm_first)
    place = this_place()
    text = note["text"] if note else ""
    if note and amount(note["left"]) and not (folder and note["place"]["id"] == place["id"]):
        text += f"\nWhen this branch was taken on {stamp()[:10]}, this was only in {note['place']['label']}: {amount(note['left'])}.\n"

    def write():
        data = {"state": "working", "since": stamp(), "words": args.words, "agent": args.who or "", "place": place,
                "files": note["files"] if note else "", "left": only_in(folder, branch, notes, note["files"] if note else "")[1] if folder else [0, 0]}
        notes.write(branch, data, text)
    if folder:
        source = looks(folder, branch, notes)
        missing = differing(folder, note["files"]) if note and note["files"] else ""
        if missing:
            source += f".\nThe note has files that this folder does not have like that. They can be older or newer: {missing}"
        with recorded(folder):
            write()
    else:
        source, folder = new_worktree(main, notes, branch, note, args, write)
    print(f"{branch}: {source}\nThe folder is {folder}")
    if note:
        print(f"\nThe note of {of(note)}, {note['saved'][:16]}:\n{text or '(no text yet)'}")
    if folder != main:
        share_data(project, main, folder)
    clean_by_itself()


def valid(branch):
    try:
        return output("check-ref-format", "--branch", branch) == branch
    except subprocess.CalledProcessError:
        return False


def last_author(notes, branch):
    for ref in (f"refs/heads/{branch}", f"refs/remotes/{notes.remote}/{branch}"):
        if output("rev-parse", "--verify", "--quiet", ref, at=notes.at, ok=(0, 1)):
            address_, name, day = author_of(notes.at, ref, main_branch(notes.at, notes.remote))
            return f"Its last commit is by {name} <{address_}>, {day}. "
    return ""


def forget(at, branch, commit, words):
    """Delete the note of finished work on the server. This clone keeps what it knows of it."""
    notes = Notes(at)
    note = notes.read(branch)
    if not note:
        raise Refused(f"{branch} has no note.")
    if note["who"] != need_person(at) and not words:
        raise Refused(f"The note of {branch} is of {of(note)}. Delete it only when the user says so, and give their words with --words.")
    if note["state"] != "done":
        raise Refused(f"{branch} is {note['state']}, and not done.")
    held = [line for line in notes.git("log", "--first-parent", "--format=%P", note["commit"]).splitlines() if len(line.split()) == 2]
    if not commit:
        print(f"{headline(branch, note)}\n    " + (f"It holds files without a commit, from {len(held)} save(s). They go too." if held else "It holds no files.")
              + f"\nNothing is deleted. After the user's yes: forget {branch} --commit {note['commit']}")
        return
    if commit != note["commit"]:
        raise Refused(f"The newest note of {branch} is another one: {note['commit']}. Look at it first.")
    output("push", "--quiet", "--no-verify", "--no-recurse-submodules", f"--force-with-lease=refs/work/{branch}:{commit}", notes.url, f":refs/work/{branch}", at=at, env=reach(at))
    print(f"deleted: the note of {branch}")


# --- Worktrees

def git_folder(at):
    return Path(output("rev-parse", "--absolute-git-dir", at=at))


def marked(path):
    with contextlib.suppress(OSError):
        return (git_folder(path) / MARKER).read_text(encoding="utf-8").strip()
    return ""


def common_folder(at):
    """The Git folder that all worktrees of a clone share."""
    return Path(output("rev-parse", "--path-format=absolute", "--git-common-dir", at=at))


def reserve(path, kind="worktree", **more):
    """Record a folder of this place, and mark it. A folder that is recorded keeps its record, but a copy can become a worktree."""
    path, place = Path(os.path.realpath(path)), this_place()["id"]
    main = str(main_checkout(path))
    my_folders()  # brings the paths up to date

    def change(folders):
        seen = {key: one for key, one in folders.items() if Path(one["path"]) == path and one["place"] == place}
        same = next((key for key, one in seen.items() if one["kind"] == kind and marked(path) == key), None)
        if same:
            return same, seen
        key = secrets.token_hex(4)
        (git_folder(path) / MARKER).write_text(key, encoding="utf-8")
        for old in seen:
            folders.pop(old)
        folders[key] = {"kind": kind, "path": str(path), "place": place, "main": main, "made": stamp(), **more}
        return key, seen
    return change_folders(change)


def record(folder):
    """Let clean look at this folder later. Main checkouts and submodules are never its business."""
    try:
        return reserve(folder) if folder and git_folder(folder) != common_folder(folder) else None
    except subprocess.CalledProcessError:
        return None  # a broken folder does not stop a note


@contextlib.contextmanager
def recorded(folder):
    """A record that goes away again when a later step fails."""
    found = record(folder)
    try:
        yield
    except BaseException:
        if found and found[0] not in found[1]:
            key, seen = found

            def change(folders):
                folders.pop(key, None)
                folders.update(seen)
            change_folders(change)
            with contextlib.suppress(OSError, subprocess.CalledProcessError):
                (git_folder(folder) / MARKER).write_text(next(iter(seen), ""), encoding="utf-8")
        raise


def clone(there, here):
    """Copy a file or folder in a way that takes no extra space, or say no."""
    if platform.system() == "Darwin":  # cp -c copies in full, without a word, where the disk cannot do it
        return ctypes.CDLL(None).clonefile(os.fsencode(there), os.fsencode(here), 0) == 0
    if platform.system() == "Linux":
        return subprocess.run(["cp", "-R", "--reflink=always", str(there), str(here)], capture_output=True).returncode == 0
    return False


def share_data(project, source, target):
    """Give a new folder the large data files of the project without using their space again."""
    for name in project.data():
        there, here = Path(source) / name, Path(target) / name
        if not there.exists() or here.exists():
            continue
        here.parent.mkdir(parents=True, exist_ok=True)
        if clone(there, here):
            print(f"{name}: shared, without extra space")
            continue
        if here.is_dir():
            shutil.rmtree(here, ignore_errors=True)
        elif here.exists():
            here.unlink()
        print(f"{name}: not copied. Read it in {there}")


def own_checkout(repo):
    if output("rev-parse", "--show-superproject-working-tree", at=repo):
        raise Refused(f"{repo} is a submodule, and gets no worktree of its own. Take the branch in a clone of its repository. Its server is {without_secret(address(repo))}")
    return main_checkout(repo)


def bring(main, notes, branch):
    """Get a branch of the server, also when this clone does not follow it. Bring a local one up to date, or refuse when both have
    work. Say what it is, and if it is new here."""
    remote = notes.remote
    here, there = f"refs/heads/{branch}", f"refs/remotes/{remote}/{branch}"
    local = output("for-each-ref", here, at=main)
    pushed = notes.heads.get(branch, "")
    fetched = "".join(output("ls-remote", remote, here, at=main, env=reach(main)).split()[:1]) if remote else ""
    if not pushed and not fetched:
        return "a branch of this clone" if local else "", False
    source = notes.url if pushed else remote
    if pushed and fetched and pushed != fetched:  # pushes go to another address, and one of the two can be older
        for where_ in (notes.url, remote):
            output("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", where_, here, at=main, env=reach(main))
        if not beyond(main, [pushed], {fetched}):
            source = remote
        elif beyond(main, [fetched], {pushed}):
            raise Refused(f"{remote} has two addresses, for fetch and for push, and {branch} has work of its own in each. Look at both, and ask the user.")
    output("fetch", "--quiet", "--no-recurse-submodules", source, f"+{here}:{there}", at=main, env=reach(main))
    if not local:
        output("branch", "--no-track", branch, there, at=main)
        try:
            output("config", f"branch.{branch}.remote", remote, at=main)
            output("config", f"branch.{branch}.merge", here, at=main)
        except BaseException:
            output("update-ref", "-d", here, output("rev-parse", there, at=main), at=main)
            raise
        return "the branch from the server", True
    ahead, behind = output("rev-list", "--left-right", "--count", f"{here}...{there}", at=main).split()
    if behind != "0" and ahead != "0":
        raise Refused(f"{branch} has commits here ({ahead}) and on the server ({behind}): both have work. Look at both, and ask the user.")
    if behind != "0":
        output("fetch", "--quiet", "--no-recurse-submodules", ".", f"{there}:{here}", at=main)
    return "a branch of this clone, " + (f"with {ahead} commit(s) that the server does not have" if ahead != "0" else "up to date with the server"), False


def is_gone(main, path):
    """What to do about a folder that is gone while Git still knows its worktree. Commits that only its history knows get a name first."""
    text = f"{path} is gone, but Git still knows this worktree."
    for one in (git_folder(main) / "worktrees").glob("*"):
        with contextlib.suppress(OSError):
            if Path(os.path.realpath(one / (one / "gitdir").read_text(encoding="utf-8").strip())).parent != path:
                continue
            if (one / "modules").is_dir():
                return f"{text} The history of its submodules is in {one / 'modules'}. Look there for commits that no server has, and ask the user."
            count = name_forgotten_commits(main, main, f"{plain(path.name)}-{plain(one.name)}-gone", head=f"worktrees/{one.name}/HEAD")
            text += f" {count} commit(s) that no branch has are now at refs/removed/." if count else ""
            return f"{text} If it was deleted, and not only moved or its disk away, run in {main}: git worktree remove \"{path}\""
    return f"{text} Tell the user."


@contextlib.contextmanager
def made(main, folder, *how):
    """A new worktree that goes away again when a later step fails."""
    if Path(os.path.realpath(folder)) in worktrees(main) and not folder.exists():
        raise Refused(is_gone(main, Path(os.path.realpath(folder))))
    folder.parent.mkdir(parents=True, exist_ok=True)
    try:
        folder.mkdir()  # from here on it is ours: another session cannot make the same one
    except FileExistsError:
        raise Refused(f"{folder} exists already. Look at it. To use it, switch it to the branch; or give another --folder.") from None
    try:
        output("worktree", "add", "--quiet", *how, at=main)
        yield
    except BaseException:
        if Path(os.path.realpath(folder)) in worktrees(main):
            output("worktree", "remove", "--force", folder, at=main)
        with contextlib.suppress(OSError):
            folder.rmdir()
        raise


def changes(at, one, other):
    """Each path that differs, with what the second one has there, as update-index wants it."""
    parts = names(output("diff-tree", "-r", "-z", "--raw", "--no-renames", "--no-abbrev", one, other, at=at))
    return {name: f"{what.split()[1]} {what.split()[3]}" for what, name in zip(parts[::2], parts[1::2])}


def from_files(main, notes, branch, saved):
    """Look at files that were saved with a note: what to say, the commit of the local branch, where the branch starts, and its files.
    The local branch may move only if nothing of it gets lost. Changes no branch."""
    base = output("rev-parse", f"{saved}~1", at=main)
    local = output("for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}", at=main)
    there = "" if notes.alone else "".join(output("ls-remote", notes.url, f"refs/heads/{branch}", at=main, env=reach(main)).split()[:1])
    if there:
        output("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", notes.url, there, at=main, env=reach(main))
    went_on = there and there != base and not beyond(main, [base], {there})
    if local and beyond(main, [local], {base, *([there] if went_on else [])}):
        raise Refused(f"{branch} exists here with commits that the saved files do not have. Look at them. To keep both, give this one another name first: "
                      f"git branch -m {branch} {branch}-2")
    source = "as the note has it. Files that had no commit have none again, and are staged"
    if not there and not notes.alone:
        source += f". {no_branch(branch)}"
    if went_on:
        ours, theirs = changes(main, base, saved), changes(main, base, there)
        source = "from the server's branch, which went on after the files were saved. Files that had no commit have none again, and are staged"
        # also a file here where the branch has a folder, or the other way round
        kept = {name for name in ours if name in theirs or below(name, theirs) or any(below(one, [name]) for one in theirs)}
        both = listed(sorted(name for name in kept if theirs.get(name) != ours[name]), saved)
        if both:
            source += (f".\nThese were changed there too, so the folder has the server's version. The saved one can be older or newer: compare them, and bring "
                       f"what is missing: {both}")
        with tempfile.TemporaryDirectory() as folder:
            env = {**ENV, "GIT_INDEX_FILE": str(Path(folder) / "index")}
            output("read-tree", there, at=main, env=env)
            output("update-index", "-z", "--index-info", at=main, env=env, text="".join(f"{what}\t{name}\0" for name, what in ours.items() if name not in kept))
            return source, local, there, output("write-tree", at=main, env=env)
    if there and beyond(main, [there], {base}):
        source += (f".\nThe server's branch is at {there}, and the saved files do not have that commit. "
                   f"This is so after a rebase or an amend, but also when somebody else worked on it. Compare: git range-diff {there}...{branch}\n"
                   f"Only if this folder has all of that work, push with --force-with-lease=refs/heads/{branch}:{there}")
    return source, local, base, saved


def new_worktree(main, notes, branch, note, args, write):
    """Make the worktree for a branch, and write its note. When a step fails, nothing of this is left."""
    remote, here = notes.remote, f"refs/heads/{branch}"
    if args.new and (output("for-each-ref", here, at=main) or branch in notes.heads or remote and output("ls-remote", remote, here, at=main, env=reach(main))):
        raise Refused(f"The branch {branch} exists already. Take it without --new, or use another name.")
    folder = Path(args.folder).resolve() if args.folder else main.parent / f"{main.name}-{branch.split('/')[-1]}"
    if folder.exists():
        raise Refused(f"{folder} exists already. Look at it. To use it, switch it to the branch; or give another --folder.")
    if remote:
        output("fetch", "--quiet", "--no-recurse-submodules", remote, at=main, env=reach(main))
    saved, local, created, moved = note["files"] if note else "", "", False, False
    if saved:
        source, local, base, files = from_files(main, notes, branch, saved)
    else:
        source, created = bring(main, notes, branch)
    try:
        if saved:  # the branch never gets the unfinished commit itself
            if not local:
                output("branch", "--no-track", branch, base, at=main)
                created = True
            else:
                moved = True  # before the step itself: a stop can come at any time, and the way back looks first
                try:
                    output("update-ref", f"refs/heads/{branch}", base, local, at=main)  # only if nobody has moved it since
                except subprocess.CalledProcessError:
                    moved = False
                    raise
        if not source:
            if not args.new:
                raise Refused(f"The server does not have {branch}, and this clone does not have it. " + (
                    "To begin it, use --new." if not note else f"Its work is done. To use this name again, ask the user about: forget {branch}"
                    if note["state"] == "done" else f"Its work was never pushed, or it has landed and the branch is deleted. Tell the user. If it is only in {note['place']['label']}, "
                    f"save its files there, or push it. If it has landed: save --state done --branch {branch}, with their words."))
            base = args.base or main_branch(main, remote)
            if not base and notes.main:  # a clone of one branch
                output("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", notes.url, f"refs/heads/{notes.main}", at=main, env=reach(main))
                base = notes.heads[notes.main]
            base = base or "HEAD"
            output("branch", "--no-track", branch, base, at=main)
            created = True
            source = f"a new branch from {base}"
        if created and remote and remote != "origin":  # so that the folder knows its server too
            output("config", f"branch.{branch}.remote", remote, at=main)
        with made(main, folder, folder, branch), recorded(folder):
            if saved:
                output("-c", "submodule.recurse=false", "read-tree", "--reset", "-u", files, at=folder)
            write()
    except BaseException:
        if created:
            output("branch", "-D", branch, at=main)
        elif moved:  # back, unless another session has committed on it
            output("update-ref", f"refs/heads/{branch}", local, base, at=main, ok=(0, 128))
        raise
    return source, folder


def copy(args):
    if args.days < 0:
        raise Refused("--days needs a number of days from today")
    main = own_checkout(args.repo)
    project = Project(main)  # refuses before anything is made
    commit = output("rev-parse", "--verify", f"{args.at}^{{commit}}", at=args.repo)
    folder = home() / "copies" / f"{main.name}-{secrets.token_hex(3)}"
    ends = (now() + timedelta(days=args.days)).isoformat(timespec="seconds")
    with made(main, folder, "--detach", folder, commit):
        key, _ = reserve(folder, "copy", purpose=args.purpose, ends=ends)
    print(f"{folder}\nA copy at {commit[:12]} for: {args.purpose}. When it is not needed any more: finish {key}")
    if output("status", "--porcelain", "-uall", at=args.repo):
        print("There are files without a commit, and the copy does not have them.")
    share_data(project, main, folder)


def finish(key):
    def change(folders):
        if key not in folders or folders[key]["kind"] != "copy":
            raise Refused(f"There is no copy {key} at this place. A worktree may go when its branch is done: save --state done")
        folders[key]["ends"] = stamp()
    change_folders(change)
    print("finished. clean --apply removes it, if nothing in it exists only there.")


# --- Clean-up

# A folder may go only when each file in it is proven to be somewhere else. Git's own status is not enough for this: settings
# and marks in the index can hide files from it. So the files are compared with a new index that has no marks.

TRUE_STATUS = ["-c", "core.quotePath=false", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false", "-c", "core.ignoreStat=false",
               "-c", "core.sparseCheckout=false", "-c", "core.safecrlf=false"]


def need_commit(at):
    if not output("rev-parse", "--verify", "--quiet", "HEAD", at=at, ok=(0, 1, 128)):
        raise Refused(f"There is no commit in {at} yet. Make a first one.")


@contextlib.contextmanager
def new_index(at):
    need_commit(at)
    away = [line[2:] for line in names(output("ls-files", "-v", "-z", at=at)) if line[0] in "Ss" and not os.path.lexists(Path(at) / line[2:])]
    with tempfile.TemporaryDirectory() as folder:
        env = {**ENV, "GIT_INDEX_FILE": str(Path(folder) / "index")}
        output(*TRUE_STATUS, "read-tree", "HEAD", at=at, env=env)
        if away:  # a sparse checkout leaves files out of the folder: they are not deleted
            left_out = set(away)
            mine = [line for line in names(output("ls-files", "--stage", "-z", at=at)) if line.split("\t", 1)[1] in left_out]  # they can be staged
            output("update-index", "-z", "--index-info", at=at, env=env, text="".join(f"{line}\0" for line in mine))
            output("update-index", "--skip-worktree", "-z", "--stdin", at=at, env=env, text="".join(f"{name}\0" for name in away))
        yield env


def names(text):
    return [name for name in text.split("\0") if name]


def below(name, folders):
    return any(name == folder or name.startswith(f"{folder}/") for folder in folders)


def whole_tree(at, leave_out=()):
    """The name of a Git tree with all files that are not ignored, or that somebody added in spite of it."""
    added = names(output("diff", "--cached", "--name-only", "--diff-filter=A", "--no-renames", "-z", "HEAD", at=at))
    with new_index(at) as env:
        left = [f":(top,exclude,literal){name}" for name in leave_out]
        for name in added:
            if not below(name, leave_out) and os.path.lexists(Path(at) / name):
                output("add", "--force", "--", f":(top,literal){name}", at=at, env=env)
        output(*TRUE_STATUS, "add", "--all", "--", ":/", *left, at=at, env=env)
        listed = [line.split("\t", 1) for line in names(output("ls-files", "--stage", "-z", at=at, env=env)) if line.startswith("160000 ")]
        inner = {name: what.split()[1] for what, name in listed if not below(name, leave_out)}
        used, staged = {name for name, is_used in submodules(at) if is_used}, set()
        for line in names(output("ls-files", "--stage", "-z", at=at)):  # not in use, so only the index knows if it has a new commit
            what, name = line.split("\t", 1)
            if what.startswith("160000") and name not in used and not below(name, leave_out) and not os.path.lexists(Path(at) / name / ".git"):
                output("update-index", "--add", "--cacheinfo", f"160000,{what.split()[1]},{name}", at=at, env=env)
                staged.add(name)
        for name, commit in inner.items():
            if name in staged:
                continue
            if name not in used and os.path.lexists(Path(at) / name / ".git"):
                raise Refused(f"There is a repository in {name} that is not a submodule in use. Save it on its own, or use --leave-out {name}")
            now_ = output("rev-parse", "HEAD", at=Path(at) / name) if name in used else commit
            if now_ != commit:  # a setting can make Git ignore this change
                output("update-index", "--cacheinfo", f"160000,{now_},{name}", at=at, env=env)
        changes = names(output("diff-index", "--cached", "--no-renames", "--ignore-submodules=none", "-z", "HEAD", at=at, env=env))
        for line, name in zip(changes[::2], changes[1::2]):
            if line.split()[1] == "160000" and line.split()[0] != ":160000" and name not in {*used, *staged}:
                raise Refused(f"There is a repository in {name}, and Git would not save its files. Save it on its own, or use --leave-out {name}")
        return output("write-tree", at=at, env=env)


def filtered(at, tree, leave_out=()):
    """Files with parts that Git does not keep: a filter can take the results out of a notebook, and Git can make line ends equal."""
    which = ("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    with new_index(at) as env:  # new files too, and files that somebody took out of the index
        listed = {*names(output(*which, at=at)), *names(output(*which, at=at, env=env))}
        ends = names(output(*which, "--eol", at=at)) + names(output(*which, "--eol", at=at, env=env))
    mixed = {line.split("\t", 1)[1] for line in ends if re.match(r"\S*\s+w/(mixed\s|-text\s+attr/text(?!=auto))", line)}
    stored = {line.split("\t", 1)[1]: line.split()[2] for line in names(output("ls-tree", "-r", "-z", tree, at=at))}
    marks = names(output("check-attr", "-z", "--stdin", "filter", at=at, text="".join(f"{name}\0" for name in sorted(listed)))) if listed else []
    for name, value in zip(marks[::3], marks[2::3]):
        path = Path(at) / name
        if value in ("unspecified", "unset") and name not in mixed or not path.is_file() or path.is_symlink() or below(name, leave_out):
            continue
        if name not in stored:
            yield name
            continue
        if output("hash-object", "--no-filters", path, at=at) == stored[name]:
            continue
        made = subprocess.run(["git", "cat-file", "--filters", f"--path={name}", stored[name]], cwd=at, env=ENV, capture_output=True,
                              stdin=subprocess.DEVNULL)
        if made.returncode or made.stdout != path.read_bytes():
            yield name


def commits(at, wanted):
    """Those of the names that lead to a commit which this clone has."""
    text = "".join(f"{name}^{{commit}}\n" for name in wanted)
    env = {**ENV, "GIT_NO_LAZY_FETCH": "1"}  # a partial clone must not ask the server for each one
    lines = output("cat-file", "--batch-check=%(objecttype) %(objectname)", at=at, text=text, env=env).splitlines() if text else []
    return {line.split()[1] for line in lines if line.startswith("commit ")}


def tips(at, *where):
    return commits(at, output("for-each-ref", "--format=%(objectname)", *where, at=at).split())


def on_server(at, remote, url):
    """The commits that a server has now. What this clone remembers of it can be old. If a branch went on there, get its new commits."""
    refs = [line.split("\t") for line in output("ls-remote", url, at=at, env=reach(at)).splitlines()]
    have = commits(at, [commit for commit, _ in refs])
    follows = set(output("for-each-ref", "--format=%(refname)", f"refs/remotes/{remote}", at=at).split())
    moved = [ref for commit, ref in refs if commit not in have and ref.replace("refs/heads/", f"refs/remotes/{remote}/", 1) in follows]
    if moved:
        output("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", url, *moved, at=at, env=reach(at))
        have = commits(at, [commit for commit, _ in refs])
    return have


def on_servers(at):
    """The commits that any server of this repository has now. One that does not answer counts as having none."""
    found = set()
    for remote in output("remote", at=at).split():
        for url in {output("remote", "get-url", *how, remote, at=at) for how in ((), ("--push",))}:
            with contextlib.suppress(subprocess.CalledProcessError):
                found |= on_server(at, remote, url)
    return found | given(at)


def given(at):
    """The commit of a shallow clone, if a server gives it. Such a clone does not know that the server's branches have it."""
    if output("rev-parse", "--is-shallow-repository", at=at) != "true":
        return set()
    commit = output("rev-parse", "HEAD", at=at)
    return {commit} if any(gives(output("remote", "get-url", one, at=at), commit) for one in output("remote", at=at).split()) else set()


@functools.lru_cache(maxsize=None)
def gives(url, commit):
    """Asked from an empty repository, because Git does not ask for what it has."""
    with tempfile.TemporaryDirectory() as empty:
        try:
            output("init", "--quiet", "--bare", empty)
            output("fetch", "--quiet", "--depth=1", "--filter=tree:0", "--no-tags", url, commit, at=empty, env=reach(empty))
        except subprocess.CalledProcessError:
            return False
    return True


def history(at, head="HEAD"):
    """The commits where HEAD of this folder, or of another worktree, is and has been."""
    return [*commits(at, [head]), *output("log", "--walk-reflogs", "--format=%H", head, at=at, ok=(0, 128)).split()]


def without(wanted, known):
    """Input for rev-list and log: the commits that are in these, but not in the known ones."""
    return "".join(f"{one}\n" for one in [*wanted, *(f"^{one}" for one in sorted(known))])


def beyond(at, wanted, known):
    """The newest commit that is in these, but not in the known ones."""
    return output("rev-list", "--topo-order", "--max-count=1", "--stdin", at=at, text=without(wanted, known)) if wanted else ""


def submodules(at):
    """Each direct submodule with its path, and whether it is in use."""
    try:
        lines = output("submodule", "status", at=at).splitlines()
    except subprocess.CalledProcessError as error:
        raise Refused(f"Git cannot list the submodules of {at}: {reason(error)}. Correct .gitmodules first.") from None
    for line in lines:
        yield re.sub(r" \([^()]*\)$", "", line[1:].split(" ", 1)[1]), not line.startswith("-")


def stores_in(modules):
    """The names of the submodules whose history is in this folder."""
    found = []
    for top, folders, files in os.walk(modules):
        if "HEAD" in files and "objects" in folders:
            folders[:] = []
            found.append(Path(top).relative_to(modules).as_posix())
    return found


def can_be_made_again(name, kinds, at=None):
    """The ignored entry itself must have the name. A file in a tracked folder build is not a result of a build. Some tools put
    a file into their folder that makes Git ignore all of it."""
    name = name.rstrip("/")
    if any(Path(name.split("/")[-1]).match(kind) or name == kind.strip("/") for kind in kinds):
        return True
    for folder in [Path(at) / one for one in Path(name).parents if one.name] if at else []:
        with contextlib.suppress(OSError):
            lines = [line.strip() for line in (folder / ".gitignore").read_text(encoding="utf-8").splitlines()]
            if [line for line in lines if line and line[0] != "#"] == ["*"] and can_be_made_again(folder.name, kinds):
                return not output("ls-files", "--", f":(literal){folder.relative_to(at)}", at=at)
    return False


def foreign(folder):
    """A mount, or a junction of Windows, in this folder: files of another place, which a deletion could reach."""
    with contextlib.suppress(OSError):
        for line in Path("/proc/self/mountinfo").read_text(encoding="utf-8", errors="surrogateescape").splitlines():
            mount = re.sub(r"\\(\d{3})", lambda code: chr(int(code[1], 8)), line.split()[4])
            if inside(mount, os.path.realpath(folder)):
                return mount
    for top, inner, _ in os.walk(folder):
        for name in list(inner):
            path = os.path.join(top, name)
            if os.path.ismount(path) or is_link(path) and not os.path.islink(path):
                return path
    return ""


def same_files(one, other):
    """Is each file of one also in other, with the same content?"""
    if other.exists() and os.path.samefile(one, other):
        return False  # one file with two names is no second copy
    if is_link(one) or not one.is_dir():
        return not is_link(one) and other.is_file() and filecmp.cmp(one, other, shallow=False)
    return other.is_dir() and all(same_files(inner, other / inner.name) for inner in one.iterdir())


def only_these(folder, name, shared):
    """Does this folder hold some of the shared data, and nothing else?"""
    def closed(error):
        raise error
    if not folder.is_dir() or is_link(folder) or not any(below(one, [name]) for one in shared):
        return False
    found = [Path(name, Path(top, file).relative_to(folder)).as_posix() for top, folders, files in os.walk(folder, onerror=closed)
             for file in [*files, *(one for one in folders if is_link(os.path.join(top, one)))]]
    return bool(found) and all(below(one, shared) for one in found)


def unfinished(at):
    """The sign of a rebase, a merge or a similar step in this folder that is not finished."""
    signs = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "sequencer", "BISECT_LOG", "refs/worktree")
    try:
        own = git_folder(at)
    except subprocess.CalledProcessError:
        return ""  # what else is wrong there, others say
    return next((sign for sign in signs if (own / sign).exists()), "")


def only_here(at, project, main, inner="", removal=True):
    """Why the removal of this folder would lose something, or an empty text."""
    at, where = Path(at), f"the submodule {inner} has " if inner else ""
    own, step = git_folder(at), unfinished(at)
    if step:
        return f"{where}a step of Git that is not finished ({step})"
    known = on_servers(at) if inner else saved_files(at)
    known |= saved_files(at, known) if inner else set()
    used_stores = set()
    if inner and removal and (own / "worktrees").is_dir() and any((own / "worktrees").iterdir()):
        return f"{where}another worktree that needs it"
    for name, used in submodules(at):
        if used:
            used_stores.add(git_folder(at / name))
            found = only_here(at / name, project, main, f"{inner}/{name}".lstrip("/"), removal)
            if found:
                return found
        elif (at / name).is_dir() and any((at / name).iterdir()):
            return f"{where}files in the folder of the submodule {name}, which is not in use"
    for name in stores_in(own / "modules") if removal else ():
        if own / "modules" / name not in used_stores:
            return f"{where}the history of a submodule that is not in use: {name}"
    with new_index(at) as env:
        seen = names(output(*TRUE_STATUS, "status", "--porcelain", "-z", "--no-renames", "-uall", "--ignored=matching",
                            "--ignore-submodules=none", at=at, env=env))
    marks = names(output("status", "--porcelain", "-z", "--no-renames", "--ignore-submodules=none", at=at))
    in_index = ("diff", "--cached", "--name-only", "--no-renames", "--ignore-submodules=none", "--diff-filter=d", "-z")
    staged = names(output(*in_index, "HEAD", at=at))
    changed = [line[3:] for line in [*seen, *marks] if not line.startswith("!! ")] or staged
    try:
        tree = whole_tree(at)
    except Refused as error:
        return f"{where}files that no commit can have: {error}"
    if changed:
        trees = output("log", "--no-walk", "--format=%T", "--stdin", at=at, text=without(known, ())).split() if known else []
        if tree not in trees or {*staged} & {*names(output(*in_index, tree, at=at))}:  # a staged version can differ from the file
            return f"{where}a file without a commit: {changed[0]}"
    if not removal:
        seen = []
    else:
        cut_off = next(filtered(at, tree), "")
        if cut_off:
            return f"{where}a file with parts that Git does not keep: {cut_off}"
    ignored = [line[3:].rstrip("/") for line in seen if line.startswith("!! ")]
    shared = {*project.data()}
    if ignored and output("rev-parse", "--is-bare-repository", at=main) != "true":
        shared |= {*Project(main).data()}
    for name in ignored:
        full = f"{inner}/{name}".lstrip("/")
        for data in [full] if below(full, shared) else [one for one in shared if below(one, [full])]:
            here = at / data[len(inner):].lstrip("/")
            if os.path.lexists(here) and not same_files(here, main / data):
                return f"data that differs from the main checkout: {data}"
        if below(full, shared) or only_these(at / name, full, shared):
            continue
        if not can_be_made_again(name, project.remakeable(), at):
            return f"{where}an ignored file that may exist only there: {name}"
        if (at / name).is_dir() and any(".git" in [*folders, *files] or "HEAD" in files and {"objects", "refs"} <= {*folders}
                                        for _, folders, files in os.walk(at / name)):
            return f"{where}a repository in {name}"
    if inner:  # its branches, tags and stashes are deleted with the worktree
        if beyond(at, {*commits(at, ["HEAD"]), *tips(at, "refs/heads", "refs/stash", "refs/tags")}, known):
            shallow = output("rev-parse", "--is-shallow-repository", at=at) == "true"
            return (f"{where}a commit that its server does not have, or that server does not answer"
                    + (", or this shallow clone cannot tell: git fetch --unshallow" if shallow else ""))
    elif not output("for-each-ref", "--count=1", "--contains", "HEAD", "refs/heads", "refs/remotes", "refs/work", at=at):
        return "a commit that is on no branch"
    return ""


def name_forgotten_commits(at, main, group, inner=False, head="HEAD"):
    """Commits that only the history of this folder knows, for example after a rebase, get a name in the main repository. What a
    submodule remembers of its server goes with it, so there only the server itself counts."""
    known, count = on_servers(at) if inner else tips(at), 0
    while lost := beyond(at, history(at, head), known):
        count += 1
        name = f"refs/removed/{group}/{count if head == 'HEAD' else lost}"
        if inner:
            output("push", "--quiet", "--no-verify", "--no-follow-tags", "--no-recurse-submodules", git_folder(main), f"{lost}:{name}", at=at)
        else:
            output("update-ref", name, lost, at=at)
        if output("rev-parse", "--verify", "--quiet", name, at=main, ok=(0, 1, 128)) != lost:
            raise RuntimeError(f"the commit {lost[:12]} could not be carried over")
        known.add(lost)
    for name, used in submodules(at) if head == "HEAD" else ():
        if used:
            count += name_forgotten_commits(Path(at) / name, main, f"{group}/{plain(name)}", inner=True)
    return count


def working_folders():
    """The current folders of running programs, or None when this system does not tell them."""
    if platform.system() == "Linux":
        found = []
        for link in Path("/proc").glob("[0-9]*/cwd"):
            with contextlib.suppress(OSError):
                found.append(os.readlink(link))
        return found
    if shutil.which("lsof"):
        listed = subprocess.run(["lsof", "-w", "-a", "-d", "cwd", "-Fn"], capture_output=True, stdin=subprocess.DEVNULL).stdout
        return [line[1:] for line in listed.decode("utf-8", "replace").splitlines() if line.startswith("n")] or None
    return None


def in_use(path):
    """Does a program work in this folder? On Windows, a folder in use cannot get another name."""
    if os.name == "nt":
        other = path.with_name(f"{path.name}.{secrets.token_hex(3)}")
        try:
            os.rename(path, other)
        except OSError:
            return True
        for wait in range(50):
            try:
                os.rename(other, path)
                return False
            except OSError:
                time.sleep(0.1 if wait < 49 else 0)
        raise RuntimeError(f"{path} has the name {other} now, and Windows does not let it go back. Give it its old name")
    busy = working_folders()
    return busy is None or any(inside(os.path.realpath(one), path) for one in busy)


def inside(path, folder):
    return Path(folder) == Path(path) or Path(folder) in Path(path).parents


def is_link(path):
    if os.name != "nt":
        return os.path.islink(path)
    try:  # a junction of Windows is no link for islink
        return bool(os.readlink(path))
    except (OSError, ValueError):
        return False


@functools.lru_cache(maxsize=None)
def links(folder):
    """Where the links in this folder lead to. One walk serves the whole clean-up."""
    def closed(error):
        raise RuntimeError(f"{error.filename} cannot be read, and can have a link into it")
    found = []
    for top, names, files in os.walk(folder, onerror=closed):
        linked = [name for name in [*names, *files] if is_link(os.path.join(top, name))]
        for name in linked:
            path = os.path.join(top, name)
            for _ in range(40):  # a link can lead to another one
                target = os.path.normpath(os.path.join(os.path.dirname(path), os.readlink(path).replace("\\\\?\\", "")))
                found.append((os.path.join(top, name), target))
                if target.startswith(("/home/", "/net/")) and platform.system() == "Darwin":  # there, macOS asks a server and can hang
                    break
                found.append((os.path.join(top, name), os.path.realpath(target)))
                path = os.path.join(os.path.realpath(os.path.dirname(target)), os.path.basename(target))
                if not is_link(path):
                    break
        names[:] = [name for name in names if name != ".git" and name not in linked]
    return found


def links_into(folder, others):
    """The first of the other folders that has a link into this one."""
    return next((other.name for other in others for path, target in links(other) if inside(target, folder) and not inside(path, folder)), "")


def reason(error):
    return (error.stderr or b"").decode("utf-8", "replace").strip()


def goes_on(entry, path, known):
    """Why the work in this folder is not over, or an empty text."""
    if entry["kind"] == "copy":
        return f"in use until {entry['ends'][:10]}: {entry['purpose']}" if datetime.fromisoformat(entry["ends"]) > now() else ""
    branch = output("branch", "--show-current", at=path)
    if not branch:
        return "it is on no branch"
    try:
        server = entry["main"], remote_of(path)  # the main checkout, because this folder can go before the next one is looked at
        if server not in known:
            known[server] = None
            known[server] = Notes(*server)
        notes = known[server]
        note = notes.read(branch) if notes else None
        if notes and not note and notes.seen(branch):  # deleted on the server: what this clone saw last still counts
            note = notes.read(branch, local=True)
            if note["state"] != "done":
                return f"the server has no note of {branch} any more, and the last one said {note['state']}"
    except (subprocess.CalledProcessError, Refused, RuntimeError, ValueError, KeyError, OSError):
        return f"the note of {branch} cannot be read"
    if not notes:
        return f"the note of {branch} cannot be read"
    if not note:
        return f"no note says that {branch} is done"
    return "" if note["state"] == "done" else f"{branch} is {note['state']}"


def stays(key, entry, known, apply):
    """Why a folder stays, or an empty text. Any doubt keeps it."""
    path = Path(entry["path"])
    try:
        trees = worktrees(path)
        main = next(iter(trees))
        if path == main:
            return "it is a main checkout"
        if path not in trees or marked(path) != key:
            return "it is not the recorded folder"
        if re.search(r"^locked", trees[path], re.M):
            return "it is locked"
        why = goes_on(entry, path, known)
        if why:
            return why
        mount = foreign(path)
        if mount:
            return f"it has a mount or a junction: {mount}"
        lost = only_here(path, Project(path), main)
        others = {*trees, *(Path(one["path"]) for one in my_folders().values())} - {path}
        link = "" if lost else links_into(path, sorted(one for one in others if one.is_dir()))
        if lost or link:
            return lost or f"{link} links into it"
        return "a program works in it" if (apply or os.name != "nt") and in_use(path) else ""
    except (subprocess.CalledProcessError, Refused, RuntimeError, OSError, ValueError, KeyError) as error:
        return f"Git fails in it: {reason(error) if isinstance(error, subprocess.CalledProcessError) else error}"


def remove(key, path):
    main = main_checkout(path)
    force = []
    if any(submodules(path)) or output("status", "--porcelain", "-uall", at=path):  # then Git removes only with --force, which skips its own check
        force, lost = ["--force"], only_here(path, Project(path), main)
        if lost:
            print(f"{path}: stays, {lost}")
            return
    kept = name_forgotten_commits(path, main, f"{plain(path.name)}-{key}")
    output("worktree", "remove", *force, path, at=main)
    change_folders(lambda folders: folders.pop(key, None))
    print(f"{path}: removed. No branch was deleted." + (f" {kept} older commit(s) are at refs/removed/{plain(path.name)}-{key}/" if kept else ""))


def clean(apply):
    folders, known = my_folders(), {}
    if not folders:
        print("No folder is recorded at this place.")
    for key, entry in folders.items():
        path = Path(entry["path"])
        if not path.exists():
            try:
                listed = path in worktrees(entry["main"])
            except (OSError, subprocess.CalledProcessError):
                continue  # its disk is away
            if listed:
                try:
                    print(is_gone(entry["main"], path))
                except subprocess.CalledProcessError as error:
                    print(f"{path} is gone, and Git cannot read the history of its worktree: {reason(error)}. Tell the user.")
            elif apply:
                change_folders(lambda all_, key=key: all_.pop(key, None))
            continue
        why = stays(key, entry, known, apply)
        if why or not apply:
            print(f"{path}: {f'stays, {why}' if why else 'can go'}")
            continue
        try:
            remove(key, path)
        except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
            print(f"{path}: stays, it could not be removed: {reason(error) if isinstance(error, subprocess.CalledProcessError) else error}")


def clean_by_itself():
    """Only the settings of the user count: a project must not switch on a deletion on somebody's machine."""
    if setting("work.autoclean", "--global", "--type=bool") == "true":
        try:
            clean(apply=True)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
            print(f"The clean-up stopped: {error}")


# --- Files without a commit

def with_files(top, branch, notes, args):
    """Show what would be published with the files of this folder, or give the commit that holds them. The note leads to it, and no branch."""
    leave_out = [Path(os.path.normpath(name)).as_posix() for name in args.leave_out]
    step = unfinished(top)
    if step:
        raise Refused(f"A step of Git is not finished in {top} ({step}). Finish it or take it back first. A note without --files is possible.")
    modules, used_stores = git_folder(top) / "modules", set()
    for name, used in submodules(top):
        if used:
            used_stores.add(git_folder(top / name))
            found = only_here(top / name, Project(top), top, name, removal=False)
            if found:
                raise Refused(f"{found}. First push it, or save it in {name}, on a branch of its own: save --files.")
        elif (top / name).is_dir() and any((top / name).iterdir()):
            raise Refused(f"There are files in the folder of the submodule {name}, which is not in use. Look at them first.")
    url = notes.url
    head = output("rev-parse", "HEAD", at=top)
    mine = without([head], on_server(top, notes.remote, url))

    def log(*how):
        return output("-c", "core.quotePath=false", "-c", "log.showRoot=true", "log", "--stdin", "--diff-merges=first-parent", "--no-renames",
                      "--ignore-submodules=none", *how, at=top, text=mine)

    tree = whole_tree(top, leave_out)
    changed = names(output("diff", "--name-only", "--no-renames", "--ignore-submodules=none", "-z", "HEAD", tree, at=top))
    committed = names(log("--format=", "--name-only", "-z"))
    for name in leave_out:
        if any(below(one, [name]) for one in committed):
            raise Refused(f"--leave-out {name}: it is in a commit that this server does not have, and the saved files would publish that commit. Tell the user.")
        if not any(below(one, [name]) for one in names(output("ls-files", "-z", "--cached", "--others", at=top))):
            raise Refused(f"--leave-out {name}: there is no file or folder with exactly this name. Give the path from the top of the checkout.")
        if any(below(one, [name]) for one in changed):
            raise Refused(f"--leave-out {name}: it could not be left out")
    history_ = log("--format=%h %B", "--name-status")
    listed = hashlib.sha256(f"{tree} {head} {url} {history_}".encode("utf-8", "surrogateescape")).hexdigest()[:12]
    print(f"For the server {without_secret(url)}\n")
    print("Files without a commit:\n" + (output("-c", "core.quotePath=false", "diff", "--name-status", "--no-renames", "--ignore-submodules=none", head, tree, at=top) or "none"))
    print("\nCommits that this server does not have, with their messages and files:\n" + (history_ or "none"))
    parts = list(filtered(top, tree, leave_out))
    if parts:
        print("\nGit does not keep all parts of these files, because of a filter or of line ends. The saved files do not have these parts:\n" + "\n".join(parts))
    unused = [name for name in stores_in(modules) if modules / name not in used_stores]
    if unused:
        print(f"\nThis folder also has the history of submodules that are not in use. It is not saved: {', '.join(unused)}")
    if not args.push:
        print(f"\nNothing is pushed. Look for secrets and private data in all of this. Then repeat the command with --push {listed}")
        return ""
    if args.push != listed:
        raise Refused(f"The files or commits have changed since the list. Look at the new list above, then use --push {listed}")
    return output("commit-tree", tree, "-p", head, "-m", f"files without a commit, for the note of {branch}", at=top)


# --- Commands

def arguments(given):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, text, *inputs):
        one = commands.add_parser(name, help=text)
        for what in inputs:
            one.add_argument(what, **{
                "--as": {"dest": "who", "help": "agent and session, without names of accounts or machines"},
                "--words": {"default": "", "help": WORDS_HELP},
                "--confirm-first": {"action": "store_true", "help": "the user agrees to the first note here"},
            }[what])
        return one

    command("start", "what a new session must know; changes nothing")
    command("show", "the note of a branch").add_argument("branch", nargs="?")
    one = command("take", "go on with a branch, or begin one", "--as", "--words", "--confirm-first")
    one.add_argument("branch")
    one.add_argument("--new", action="store_true", help="begin the branch")
    one.add_argument("--base", help="where a new branch starts; without it, the main branch of the server")
    one.add_argument("--folder")
    one = command("save", "save the note of the branch that you are on", "--as", "--words", "--confirm-first")
    one.add_argument("file", nargs="?", help="the text of the note, or - to read it from the input; without it, the text stays")
    one.add_argument("--state", choices=STATES)
    one.add_argument("--branch", help="another branch than the one that you are on")
    one.add_argument("--files", action="store_true", help="save also files without a commit; first it only lists them")
    one.add_argument("--leave-out", action="append", default=[], metavar="PATH")
    one.add_argument("--push", metavar="LIST", help="the name of the list that you have looked at")
    command("check", "does this clone still have the work, and does it go on?")
    one = command("copy", "make a copy for a review or a trial")
    one.add_argument("--purpose", required=True)
    one.add_argument("--at", default="HEAD")
    one.add_argument("--days", type=int, default=2)
    command("finish", "end a copy").add_argument("id")
    command("clean", "list the recorded folders that can go").add_argument("--apply", action="store_true")
    one = command("forget", "delete the note of a branch that is done", "--words")
    one.add_argument("branch")
    one.add_argument("--commit", help="the note that you have looked at")
    command("place", "the name of this place").add_argument("--name")
    for name in ("start", "show", "take", "save", "check", "copy", "forget"):
        commands.choices[name].add_argument("--repo", default=".", type=lambda path: Path(path).resolve())
    return parser.parse_args(given)


def main(given):
    args = arguments(given)
    if args.command == "place":
        place = this_place(args.name)
        print(f"{place['label']} ({place['id']})")
    elif args.command == "finish":
        finish(args.id)
    elif args.command == "clean":
        clean(args.apply)
    else:
        project = Project(args.repo)
        if not project.top:
            raise RuntimeError(f"{args.repo} is no checkout, so it does not say where notes are. There may be some: run this again in a checkout.")
        {"start": lambda: start(project.top), "show": lambda: show(project.top, args.branch), "check": lambda: check(project.top),
         "take": lambda: take(args), "save": lambda: save(args), "copy": lambda: copy(args),
         "forget": lambda: forget(project.top, args.branch, args.commit, args.words)}[args.command]()


def run(given):
    """Do one command and return its exit code."""
    try:
        main(given)
    except Refused as error:
        print(error, file=sys.stderr)
        return 3
    except subprocess.CalledProcessError as error:
        print(f"Git failed: {reason(error)}", file=sys.stderr)
        return 1
    except (RuntimeError, OSError) as error:
        print(f"Not done: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    listen()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(run(sys.argv[1:]))
