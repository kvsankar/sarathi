"""Stop and go on with the work of several agent sessions, on any machine and with any agent.

SKILL.md in the folder above says when to use each command. Exit codes: 0 done, 1 Git or the
connection failed, 2 wrong command, 3 refused. Needs Git 2.31 and Python 3.9 or later, and nothing else.

Without this program, a state can be read with:
    git fetch <state repository> refs/work/<owner>/<project>/<stream> && git show FETCH_HEAD:state.json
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
import random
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

VERSION = "1.0.0"
FORMAT = 1
STATES = ("running", "waiting", "paused", "finished")
STATUSES = ("active", "hold", "done")
SETTINGS = ".agents/work-sessions.json"
NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
RUN = re.compile(r"([a-z0-9][a-z0-9-]*)\.(\d+)\.([0-9a-f]+)")
TRIES = 60
MARKER = "work-sessions"
REMAKE = ["node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", "dist", "build",
          "target", "coverage", ".vite", ".turbo", ".next", ".gradle", ".DS_Store", "*.tsbuildinfo", "*.pyc"]
WORDS_HELP = "the owner's own words, typed in this session"


class Refused(Exception):
    """The rules do not allow this step."""


class Moved(Exception):
    """Another session changed the state first."""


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
    with subprocess.Popen(["git", *map(str, args)], cwd=at, env=env or ENV, stdin=subprocess.DEVNULL if given is None else subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=limit is not None) as program:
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
    def stop(number, _):
        sys.exit(128 + number)
    for name in ("SIGTERM", "SIGHUP", "SIGINT"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)


def reach(at, env=None):
    """The environment for a command that talks to a server: ssh must not ask either."""
    env = dict(env or ENV)
    if not any(name in env for name in ("GIT_SSH_COMMAND", "GIT_SSH")) and not setting("core.sshCommand", at=at):
        env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes"
    return env


def setting(name, *where, at=None):
    return output("config", *where, "--get", name, at=at, ok=(0, 1, 128))


def access(at):
    """The settings of a checkout that say how to reach its server, such as addresses, logins and ssh."""
    listed = output("config", "-z", "--get-regexp", r"^(core\.sshcommand|ssh\.|url\.|credential\.|http\.|https\.|protocol\.)", at=at, ok=(0, 1, 128))
    return [tuple([*entry.split("\n", 1), ""][:2]) for entry in listed.split("\0") if entry]


def beside(url, name):
    """The address of a repository with this name at the same host and owner."""
    return re.sub(r"[^/:\\]+$", lambda _: name, url.rstrip("/\\")) + (".git" if url.rstrip("/\\").endswith(".git") else "")


def repository_name(url):
    """The last one or two parts of an address, without a host, a drive or an account."""
    url = re.sub(r"^\w[\w+.-]+://[^/]*/|^[^/\\:]*:(?=[/\\])|^[^/\\:]+:", "", url.rstrip("/\\"))
    return "/".join([part for part in re.split(r"[/:\\]", re.sub(r"\.git$", "", url)) if part][-2:])


def label(url):
    """The name of a repository in the state. The folders of a local address can hold the name of an account."""
    if re.match(r"[/~\\]|[A-Za-z]:[/\\]|file:", url):
        return f"{repository_name(url).split('/')[-1]}~{hashlib.sha256(url.encode()).hexdigest()[:4]}".lower()
    return repository_name(url).lower()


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


def address(at, *how):
    remote = remote_of(at)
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

    def __init__(self, at, text=None):
        self.top, self.settings = None, {}
        try:
            self.top = Path(output("rev-parse", "--show-toplevel", at=at))
        except subprocess.CalledProcessError as error:
            if "not a git repository" not in reason(error):
                raise
        text = self.settings_text(at) if text is None else text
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
        given, origin = str(self.settings.get("state_repository", "")), address(self.top) if self.top else ""
        usual = given if re.search(r"[/:\\]", given) else beside(origin, given) if origin and given else "" if given else origin
        self.url = setting("work.state", at=self.top) or usual
        self.full = label(usual) if usual else self.top.name if self.top else ""
        self.name = plain(str(self.settings.get("project", "")) or (repository_name(usual).split("/")[-1] if usual else self.top.name if self.top else ""))

        self.follow_record()

    def follow_record(self):
        """A worktree of a second repository belongs to the state that its record names, unless its own settings name one."""
        self.own_url = self.url
        entry = load("folders.json", {}).get(marked(self.top)) if self.top else None
        if not entry or Path(entry["path"]) != Path(os.path.realpath(self.top)):
            return
        if entry["project"] != self.name and not {"state_repository", "project"} & set(self.settings) and not setting("work.state", at=self.top):
            self.url, self.name, self.full = entry["state"], entry["project"], ""

    def newer(self):
        """The project by the settings that are on the server now, if they name another state than this checkout does."""
        remote = remote_of(self.top) if self.top else ""
        try:
            found = output("ls-remote", remote, "HEAD", at=self.top, env=reach(self.top)).split() if remote else []
        except subprocess.CalledProcessError:
            print(f"{remote} cannot be read, so the project's settings here may be old. Tell the user.")
            return None
        if not found:
            return None
        if not commits(self.top, found[:1]):
            output("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", remote, "HEAD", at=self.top, env=reach(self.top))
        text = output("show", f"{found[0]}:{SETTINGS}", at=self.top, ok=(0, 128)).lstrip("\ufeff")
        there = Project(self.top, text) if text else self
        return there if (there.url, there.name) != (self.url, self.name) else None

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


# --- The state

class State:
    """One stream, read and written through a small store of this program, without a checkout."""

    def __init__(self, url, owner, project, stream, at=None):
        for what in (owner, project, stream):
            if not NAME.fullmatch(what):
                raise Refused(f"{what!r}: use lower-case letters, digits and hyphens")
        self.url, self.owner, self.project, self.stream, self.at = url, owner, project, stream, at
        self.ref, self.commit, self.data = f"refs/work/{owner}/{project}/{stream}", None, None
        self.store, self.env = None, None

    def key(self):
        return {"state": without_secret(self.url), "owner": self.owner, "project": self.project, "stream": self.stream}

    def server(self, *args):
        """Talk to the server with the settings of the checkout, for example another ssh key."""
        if self.env is None:
            env = reach(self.at)
            mine, theirs = access(self.at), access(self.store or tempfile.gettempdir())
            more = [entry for entry in mine if entry not in theirs or theirs.remove(entry)]
            given = int(env.get("GIT_CONFIG_COUNT") or 0)
            for number, (name, value) in enumerate(more, given):
                env.update({f"GIT_CONFIG_KEY_{number}": name, f"GIT_CONFIG_VALUE_{number}": value})
            self.env = {**env, **({"GIT_CONFIG_COUNT": str(given + len(more))} if more else {})}
        where = [f"--git-dir={self.store}"] if self.store else []
        return output(*where, *args, at=self.store or tempfile.gettempdir(), env=self.env)

    def git(self, *args, text=None, env=None):
        return output(f"--git-dir={self.store}", *args, at=self.store, text=text, env=env)

    def open(self, long):
        """The store has the same kind of commit names as the server."""
        name = hashlib.sha256(without_secret(self.url).encode()).hexdigest()[:16] + ("-sha256" if long else "")
        folder = home() / "store" / name
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=folder):
                pass
        except OSError:  # reading must also work where this account may not write
            temporary = tempfile.TemporaryDirectory(prefix="work-sessions-")
            atexit.register(temporary.cleanup)
            folder = Path(temporary.name)
        if not (folder / "HEAD").exists():
            output("init", "--quiet", "--bare", f"--object-format={'sha256' if long else 'sha1'}", folder)
        self.store, self.env = folder, None

    def load(self):
        listed = self.server("ls-remote", self.url).splitlines()
        found = {line.split("\t")[1]: line.split("\t")[0] for line in listed}
        some = next(iter(found.values()), "") or output("rev-parse", "--verify", "--quiet", "HEAD", at=self.at, ok=(0, 1, 128))
        if self.store is None:
            self.open(len(some) == 64)
        self.commit, self.data = found.get(self.ref), None
        if self.commit:
            self.server("fetch", "--quiet", "--no-write-fetch-head", "--no-auto-maintenance", self.url, self.ref)
            try:
                data = json.loads(self.git("show", f"{self.commit}:state.json"))
                if int(str(data["format"]).split("/")[-1]) > FORMAT:
                    raise Refused(f"The state {self.stream} has a newer format. Update work-sessions; this is {VERSION}.")
                self.data = {**data, "run": int(data["run"]), "token": str(data["token"]), "sessions": list(data["sessions"])}
            except (ValueError, KeyError, TypeError, subprocess.CalledProcessError):
                raise RuntimeError(f"The state {self.stream} is damaged and cannot be read. Do not take over. Tell the user.") from None
        return self

    def files(self):
        listed = self.git("ls-tree", "-r", self.commit).splitlines() if self.commit else []
        return {line.split("\t", 1)[1]: line.split()[2] for line in listed}

    def push(self, data, message, texts=None):
        """Write one commit on the state that was read. Git refuses it when the state has moved."""
        blobs = self.files()
        for path, text in {**(texts or {}), "state.json": json.dumps(data, indent=2, ensure_ascii=False) + "\n"}.items():
            blobs[path] = self.git("hash-object", "-w", "--stdin", text=text)
        notes = "".join(f"100644 blob {blob}\t{path.split('/', 1)[1]}\n"
                        for path, blob in sorted(blobs.items()) if path.startswith("sessions/"))
        tree = f"040000 tree {self.git('mktree', text=notes)}\tsessions\n" if notes else ""
        tree += f"100644 blob {blobs['state.json']}\tstate.json\n"
        who = {f"GIT_{role}_{part}": value for role in ("AUTHOR", "COMMITTER")
               for part, value in (("NAME", self.owner), ("EMAIL", f"{self.owner}@work-sessions.invalid"))}
        parent = ["-p", self.commit] if self.commit else []
        commit = self.git("commit-tree", self.git("mktree", text=tree), *parent, "-m", message, env={**ENV, **who, "TZ": "UTC"})
        try:
            self.server("push", "--quiet", "--no-follow-tags", "--no-recurse-submodules", f"--force-with-lease={self.ref}:{self.commit or ''}", self.url, f"{commit}:{self.ref}")
        except subprocess.CalledProcessError:
            found = self.server("ls-remote", self.url, self.ref)
            there = found.split()[0] if found else None
            if there != commit:  # equal: the push arrived, only its answer was lost
                if there != self.commit:
                    raise Moved from None
                raise
        self.commit, self.data = commit, data
        with contextlib.suppress(OSError, RuntimeError), alone():  # only a help for start: the state itself is written
            known, url = load("known.json", []), without_secret(self.url)
            if url not in known:
                store("known.json", [*known, url])

    def need(self):
        if self.data is None:
            raise Refused(f"There is no stream {self.stream} of {self.owner} yet. To begin one, use take-over with --new.")
        return self.data

    def same_run(self, run, running=False):
        data = self.need()
        if run != run_name(self.stream, data):
            raise Refused(f"Stop. The run {run_name(self.stream, data)} leads now ({data['coordinator']}); you are {run}. "
                          "Do not write, push or merge. Tell the user.")
        if running and data["state"] != "running":
            raise Refused(f"The work is {data['state']}. Start nothing, and merge nothing. You may still save your work.")
        return data

    def change(self, run, edit, message, texts=None, running=False):
        """Repeat an edit on the newest state while other sessions of the same run write too."""
        for _ in range(TRIES):
            data = json.loads(json.dumps(self.same_run(run, running)))
            edit(data)
            try:
                return self.push(data, message, texts)
            except Moved:
                time.sleep(random.uniform(0, 0.4))
                self.load()
        raise RuntimeError("the state changed too often; nothing was written")


def run_name(stream, data):
    """Stream, number, and a random part, so that a stream that began again does not know an old run."""
    return f"{stream}.{data['run']}.{data['token']}"


def session_of(data, name):
    for one in data["sessions"]:
        if one["name"] == name:
            return one
    raise Refused(f"There is no session {name}. Add it with: session {name} --task \"<task>\"")


def take_over(state, args, project):
    fresh = state.data is None
    if fresh:
        if not args.new:
            raise Refused(f"There is no stream {state.stream} of {state.owner} for {state.project} in {repository_name(state.url)}. "
                          "Tell the user. To begin one, add --new.")
        if project.newer():
            raise Refused("This checkout is older than the settings of the project, which name another state. Bring it up to date first.")
        if not args.confirm_visible:
            raise Refused(f"Everybody who can read {repository_name(state.url)} can read the state: names, tasks and notes. "
                          "Ask the user if that is right, then add --confirm-visible.")
        old = {"format": f"work-sessions/{FORMAT}", "run": 0, "places": {}, "projects": [],
               "sessions": [{"name": "coordinator", "status": "active", "task": "leads the stream", "worktrees": []}]}
    else:
        old = state.data
        if args.new:
            raise Refused(f"The stream {state.stream} exists already.")
        if old["state"] != "waiting" and not args.words:
            raise Refused(f"The work is {old['state']} ({old['coordinator']}). Only the owner, {state.owner}, can say that you "
                          "take over. Then give the owner's words with --words.")
        if project.full and project.full not in old["projects"] and not (args.same_project and args.words):
            raise Refused(f"This stream was begun for {', '.join(old['projects'])}; this is {project.full}. Ask the user if that is the same "
                          "project, for example a fork. If it is, add --same-project and the user's words with --words.")
    place = this_place()
    data = {**old, "projects": sorted({*old["projects"], project.full} - {""}), "state": "running", "run": old["run"] + 1, "token": secrets.token_hex(3), "coordinator": args.who, "coordinator_place": place["id"],
            "words": args.words, "since": stamp(), "places": {**old["places"], place["id"]: place["label"]}}
    data["sessions"] = [{**one, "status": "active"} if one["name"] == "coordinator" else one for one in data["sessions"]]
    try:
        state.push(data, f"run {data['run']} takes over")
    except Moved:
        raise Refused("Another session took over, or saved, at this moment. Read the state again.") from None
    print(f"You are the run {run_name(state.stream, data)}, and you coordinate. Give this name to each session that you start.")


def set_state(state, args):
    def edit(data):
        if data["state"] == "paused" and args.state != "paused" and not args.words:
            raise Refused("Only the owner ends a pause. Give the owner's words with --words.")
        if args.state == "waiting" and data["state"] != "waiting" and not args.words:
            raise Refused("With \"waiting\", the next agent takes over by itself. Only the owner decides that: give the owner's words with --words.")
        left = [one["name"] for one in data["sessions"] if one["status"] != "done" and one["name"] != "coordinator"]
        if args.state == "finished" and left:
            raise Refused(f"These sessions are not done: {', '.join(left)}. Finish them first, or use paused.")
        if args.state != data["state"]:
            data.update(state=args.state, since=stamp(), words=args.words)
    state.change(args.run, edit, f"state {args.state}")
    print(f"The stream {state.stream} is {args.state}.")


def set_session(state, args):
    if not NAME.fullmatch(args.name):
        raise Refused(f"{args.name!r}: use lower-case letters, digits and hyphens")

    def edit(data):
        ends = args.status == "done" and not args.task and args.name in [one["name"] for one in data["sessions"]]
        if data["state"] == "finished" and not ends:
            raise Refused("This work is finished. For more work on it, take over first, with the owner's words.")
        if args.name not in [one["name"] for one in data["sessions"]]:
            if not args.task:
                raise Refused(f"The new session {args.name} needs --task.")
            data["sessions"].append({"name": args.name, "status": "active", "task": args.task, "worktrees": []})
        one = session_of(data, args.name)
        one.update({key: value for key, value in (("task", args.task), ("status", args.status)) if value})
    state.change(args.run, edit, f"session {args.name}")
    print(f"written: {args.name}")


def save(state, args):
    try:
        text = sys.stdin.buffer.read().decode("utf-8-sig") if args.file == "-" else Path(args.file).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"{args.file}: {error}") from None
    if not text.strip():
        raise Refused(f"{args.file} is empty")

    def edit(data):
        session_of(data, args.name)["saved"] = stamp()
    state.change(args.run, edit, f"save {args.name}", {f"sessions/{args.name}.md": text.rstrip() + "\n"})
    print(f"saved: {args.name}")


# --- Showing

def where_is(tree, session, place, folders, places):
    later = max((t for t in session["worktrees"] if (t["repository"], t["branch"]) == (tree["repository"], tree["branch"])), key=lambda t: t["since"])
    newer = "" if later["id"] == tree["id"] else f". The work went on later in {'another folder' if later['place'] == tree['place'] else places.get(later['place'], 'another place')}"
    if tree["place"] != place["id"]:
        use = "" if session["status"] == "done" else f": use its branch or safety copy{newer}"
        return f"in another place ({places.get(tree['place'], 'unknown')}){use}"
    known = folders.get(tree["id"])
    if not known or not Path(known["path"]).is_dir():
        return "the folder is gone, and the work is done" if session["status"] == "done" else f"the folder is gone: use its branch or safety copy{newer}"
    path = known["path"]
    try:
        lines = output("status", "--porcelain", "-uall", at=path).splitlines()
        branch = output("branch", "--show-current", at=path)
    except (subprocess.CalledProcessError, Refused):
        return f"{path}, here, but Git fails in it: find out why before you work there"
    moved = "" if branch == tree["branch"] else f", now on {branch or 'no branch'}"
    try:
        url = address(path)
        there = output("ls-remote", url, f"refs/heads/{tree['branch']}", at=path, env=reach(path)).split() if url else []
        if there and not is_in(path, there[0]):
            both = beyond(path, commits(path, ["HEAD"]), commits(path, there[:1]) or tips(path, "refs/remotes"))
            moved += (". But this folder and the server both have commits of their own on this branch, as after a rebase: compare before you go on"
                      if both else ". But the server has commits that are not here on this branch: fetch, and compare before you go on")
    except subprocess.CalledProcessError:
        moved += ". The server's branch cannot be read"
    return f"{path}, here, {len(lines)} file(s) without a commit{moved}{newer}"


def is_in(path, commit):
    done = subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=path, env=ENV, capture_output=True, stdin=subprocess.DEVNULL)
    return done.returncode == 0


def next_step(data):
    return {
        "waiting": "Take over now, unless the user's message gives another task.",
        "paused": "Do not go on by yourself. Take over only when the user says that the work goes on, for example \"continue\".",
        "finished": "Nothing is left to do. Take over only when the user gives more work for it.",
        "running": "Another session leads, or stopped without a word. Leave it alone, unless the user says that you go on with it.",
    }[data["state"]]


def headline(state):
    data = state.data
    place = data["places"].get(data.get("coordinator_place"), "unknown place")
    words = f"\n  The owner's words: \"{data['words']}\"" if data["words"] else ""
    return (f"{state.stream}: {data['state']}, since {data['since']}, run {run_name(state.stream, data)}\n"
            f"  Coordinator: {data['coordinator']} ({place}){words}")


def show(state, args):
    data = state.need()
    if args.name:
        if f"sessions/{args.name}.md" not in state.files():
            raise Refused(f"The session {args.name} has no saved state.")
        print(state.git("show", f"{state.commit}:sessions/{args.name}.md"))
        return
    place, folders = this_place(), my_folders()
    print(headline(state))
    for one in data["sessions"]:
        print(f"\n{one['name']} [{one['status']}]: {one['task']}\n  Saved: {one.get('saved', 'never')}")
        for tree in one["worktrees"]:
            print(f"  {tree['folder']} ({tree['repository']}, {tree['branch']}): {where_is(tree, one, place, folders, data['places'])}")


def start(project, owner):
    """What a new session must know before it answers. Changes nothing, and says when it cannot know."""
    if owner and not NAME.fullmatch(owner):
        raise Refused(f"work.owner is {owner!r}: use lower-case letters, digits and hyphens")
    urls, unknown = [project.url] if project.url else load("known.json", []), not project.url
    if unknown:
        print("This folder does not say where saved work is. There may be some: run this again in a checkout of the project. If the project has no "
              "server, ask the user for a state repository: git config work.state <address>."
              + (" This place knows of:" if urls else ""))
    failed = unknown and not urls
    for url in urls:
        name = repository_name(url)
        try:
            env = State(url, "x", "x", "x", project.top)
            refs = [line.split("\t")[1].split("/")[2:] for line in env.server("ls-remote", url, "refs/work/*").splitlines()]
        except subprocess.CalledProcessError as error:
            print(f"The saved work in {name} cannot be read. Do not take over. Tell the user.\n{reason(error)}")
            failed = True
            continue
        if any(len(ref) != 3 for ref in refs):
            print(f"{name} has saved work in a form that this version does not know. Tell the user.")
        mine = [ref for ref in refs if len(ref) == 3 and ref[0] == owner and (unknown or ref[1] == project.name)]
        newer = None if unknown or mine else project.newer()
        if newer:
            print("This checkout is older than the settings of the project. Bring it up to date before you take over.")
            return start(newer, owner)
        others = [] if unknown or mine else [repository_name(one) for one in load("known.json", []) if one != without_secret(url)]
        if not refs:
            print(f"No work is saved in {name}.")
        elif not owner:
            print(f"This account has no owner name, and {name} holds saved work of: {', '.join(sorted({ref[0] for ref in refs}))}.\n"
                  "Tell the user in one line. If one of these names is the user's: git config --global work.owner <name>")
        elif owner in {ref[0] for ref in refs} and not mine:
            print(f"{owner} has saved work in {name}, but for: {', '.join(sorted({ref[1] for ref in refs if ref[0] == owner and len(ref) > 1}))}. This project is "
                  f"{project.name}. Ask the user if it is the same project under another name. If so, set \"project\" in {SETTINGS} "
                  "to that name, and run start again. Do not begin a new stream.")
        elif not mine:
            print(f"No work of {owner}{'' if unknown else f' for {project.name}'} is saved in {name}.\n"
                  f"It has work of: {', '.join(sorted({f'{ref[0]} ({ref[1]})' for ref in refs if len(ref) > 1}))}")
        if others:
            print(f"This place also knows saved work in: {', '.join(others)}. If this project belongs to one of them, tell the user.")
        for ref in sorted(mine):
            print(f"\nWork of {owner} for {ref[1]}, in {name}:")
            state = State(url, *ref, project.top).load()
            if state.data:
                other = "" if unknown or not project.full or project.full in state.data["projects"] else (
                    f"It was begun for {', '.join(state.data['projects'])}; this is {project.full}. Ask the user if that is the same project.")
                print(f"{headline(state)}\n  {other or next_step(state.data)}")
    if failed:
        raise RuntimeError("something could not be read, see above")


# --- Worktrees

def git_folder(at):
    return Path(output("rev-parse", "--absolute-git-dir", at=at))


def marked(path):
    with contextlib.suppress(OSError):
        return (git_folder(path) / MARKER).read_text(encoding="utf-8").strip()
    return ""


def state_of(entry, path):
    """The state that a record names. The address may have changed since, or may need a login that is not stored."""
    names_ = entry["owner"], entry["project"], entry["stream"], path
    try:
        return State(entry["state"], *names_).load().data
    except subprocess.CalledProcessError:
        url = Project(path).own_url
        if not url or url == entry["state"]:
            raise
        return State(url, *names_).load().data


def reserve(state, session, path, kind="worktree", **more):
    """Record a folder for one session, if no other active session of this place has it."""
    path, place = Path(os.path.realpath(path)), this_place()["id"]
    mine = {**state.key(), "session": session, "place": place, "main": str(main_checkout(path))}
    my_folders()  # brings the paths up to date

    def claims(folders):
        return {key: one for key, one in folders.items() if Path(one["path"]) == path and one["place"] == place}

    while True:
        seen = claims(load("folders.json", {}))
        for one in seen.values():
            if one["kind"] == "copy" or all(one[k] == mine[k] for k in ("owner", "project", "stream", "session")):
                continue
            data = state_of(one, path)
            if data and any(s["name"] == one["session"] and s["status"] != "done" for s in data["sessions"]):
                raise Refused(f"{path} belongs to the session {one['session']} of the stream {one['stream']}. "
                              "Work in a worktree of your own, or let that session end first.")

        def change(folders, seen=seen):
            if claims(folders) != seen:
                return None  # another session was faster: look again
            key = secrets.token_hex(4)
            (git_folder(path) / MARKER).write_text(key, encoding="utf-8")
            for old in seen:
                folders.pop(old)
            folders[key] = {"kind": kind, "path": str(path), **mine, "made": stamp(), **more}
            return key
        key = change_folders(change)
        if key:
            return key, seen


def give_back(key, path, seen):
    def change(folders):
        folders.pop(key, None)
        folders.update(seen)
    change_folders(change)
    with contextlib.suppress(OSError, subprocess.CalledProcessError):
        (git_folder(path) / MARKER).write_text(next(iter(seen), ""), encoding="utf-8")


def record(state, args, path):
    branch = output("branch", "--show-current", at=path)
    if not branch:
        raise Refused(f"{path} is on no branch. Make a branch for the work first.")
    tree = {"folder": Path(path).name, "branch": branch,
            "repository": label(address(path)) or Path(path).name}
    session_of(state.same_run(args.run, running=True), args.session)
    place = this_place()
    key, seen = reserve(state, args.session, path)

    def edit(data):
        for one in data["sessions"]:
            one["worktrees"] = [t for t in one["worktrees"] if t["id"] not in seen]
        session_of(data, args.session)["worktrees"].append({"id": key, "place": place["id"], "since": now().isoformat(), **tree})
        data["places"][place["id"]] = place["label"]
    try:
        state.change(args.run, edit, f"worktree for {args.session}", running=True)
    except BaseException:
        give_back(key, path, seen)
        raise
    print(f"{path} belongs to the session {args.session} ({key}).")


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
        raise Refused(f"{repo} is a submodule. Use a checkout of its own repository.")
    return main_checkout(repo)


def bring(main, remote, branch):
    """Get a branch of the server, also when this clone does not follow it. Bring a local one up to date, or refuse when both have
    work. Say what it is, and if it is new here."""
    here, there = f"refs/heads/{branch}", f"refs/remotes/{remote}/{branch}"
    local = output("for-each-ref", here, at=main)
    if not remote or not output("ls-remote", remote, here, at=main, env=reach(main)):
        return "a branch of this clone" if local else "", False
    output("fetch", "--quiet", "--no-recurse-submodules", remote, f"+{here}:{there}", at=main, env=reach(main))
    if not local:
        output("branch", "--no-track", branch, there, at=main)
        output("config", f"branch.{branch}.remote", remote, at=main)
        output("config", f"branch.{branch}.merge", here, at=main)
        return "the branch from the server", True
    ahead, behind = output("rev-list", "--left-right", "--count", f"{here}...{there}", at=main).split()
    if behind != "0" and ahead != "0":
        raise Refused(f"{branch} has commits here ({ahead}) and on the server ({behind}): both have work. Look at both, and ask the user.")
    if behind != "0":
        output("fetch", "--quiet", "--no-recurse-submodules", ".", f"{there}:{here}", at=main)
    return "a branch of this clone, up to date with the server", False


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
        raise Refused(f"{folder} exists already. Look at it. To use it, use adopt; or give another --folder.") from None
    try:
        output("worktree", "add", "--quiet", *how, at=main)
        yield
    except BaseException:
        if Path(os.path.realpath(folder)) in worktrees(main):
            output("worktree", "remove", "--force", folder, at=main)
        with contextlib.suppress(OSError):
            folder.rmdir()
        raise


def from_copy(main, remote, branch, ref):
    """Look at a safety copy: what to say, its commit, and the commit of the local branch, which may move only if the copy has all of
    its commits. Changes no branch."""
    if not re.fullmatch(r"refs/archive/[^\s*?\[]+", ref) or not remote:
        raise Refused(f"--safety-copy {ref}: give the full name that the notes have, refs/archive/<owner>/<date>/<name>")
    url = address(main, "--push")
    found = output("ls-remote", url, ref, at=main, env=reach(main)).split()
    if not found:
        raise Refused(f"The server {without_secret(url)} does not have {ref}.")
    output("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", url, ref, at=main, env=reach(main))
    if not re.fullmatch(r"\S+ safety copy .*", output("log", "-1", "--format=%P %s", found[0], at=main)):
        raise Refused(f"{ref} is not a safety copy of this program.")
    local = output("for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}", at=main)
    if local and beyond(main, [local], {found[0]}):
        raise Refused(f"{branch} exists here with commits that the copy does not have. Look at them. To keep both, use --branch {branch}-2.")
    there = output("ls-remote", remote, f"refs/heads/{branch}", at=main, env=reach(main)).split()
    source = "from the safety copy. Files that had no commit have none again, and are staged"
    if there and there[0] not in output("rev-list", found[0], at=main).split():
        output("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", remote, there[0], at=main, env=reach(main))
        source += f".\nThe server's branch is at {there[0]}, and the copy does not have that commit. "
        if not beyond(main, commits(main, [f"{found[0]}~1"]), {there[0]}):
            source += "The work went on there after this copy. Bring your files on top of the server's branch, and do not replace it"
        else:
            source += (f"This is so after a rebase or an amend, but also when somebody else worked on it. Compare: git range-diff {there[0]}...{branch}\n"
                       f"Only if the copy has all of that work, push with --force-with-lease=refs/heads/{branch}:{there[0]}")
    return source, found[0], local


def new(state, args):
    session = session_of(state.same_run(args.run, running=True), args.session)
    main = own_checkout(args.repo)
    need_commit(main)
    project = Project(main)  # refuses before anything is made
    remote, branch = remote_of(main), args.branch
    folder = Path(args.folder).resolve() if args.folder else main.parent / f"{main.name}-{branch.split('/')[-1]}"
    if folder.exists():
        raise Refused(f"{folder} exists already. Look at it. To use it, use adopt; or give another --folder.")
    if remote:
        output("fetch", "--quiet", "--no-recurse-submodules", remote, at=main, env=reach(main))
    saved, local, created, moved = "", "", False, False
    if args.safety_copy:
        source, saved, local = from_copy(main, remote, branch, args.safety_copy)
    else:
        source, created = bring(main, remote, branch)
    try:
        if saved:  # the branch never gets the unfinished commit itself
            if not local:
                output("branch", "--no-track", branch, f"{saved}~1", at=main)
                created = True
            elif any(f"branch refs/heads/{branch}" in text.splitlines() for text in worktrees(main).values()):
                raise Refused(f"{branch} is in use in another worktree. See: git worktree list")
            else:
                moved = True  # before the step itself: a stop can come at any time, and the way back looks first
                output("update-ref", f"refs/heads/{branch}", f"{saved}~1", local, at=main)  # only if nobody has moved it since
        if not source:
            if not args.base and (label(address(main)), branch) in [(tree["repository"], tree["branch"]) for tree in session["worktrees"]]:
                raise Refused(f"The session {args.session} has worked on {branch}, but the server does not have this branch. The work is only in "
                              "the folder that show names, or in a safety copy. Tell the user. To begin the branch again, give --base.")
            usual = output("symbolic-ref", "--quiet", "--short", f"refs/remotes/{remote}/HEAD", at=main, ok=(0, 1, 128)) if remote else ""
            base = args.base or usual or "HEAD"
            output("branch", "--no-track", branch, base, at=main)
            created = True
            source = f"a new branch from {base}"
        with made(main, folder, folder, branch):
            if saved:
                output("-c", "submodule.recurse=false", "read-tree", "--reset", "-u", saved, at=folder)
            record(state, args, folder)
    except BaseException:
        if created:
            output("branch", "-D", branch, at=main)
        elif moved:  # back, unless another session has committed on it
            output("update-ref", f"refs/heads/{branch}", local, output("rev-parse", f"{saved}~1", at=main), at=main, ok=(0, 128))
        raise
    print(f"{branch}: {source}")
    share_data(project, main, folder)


def copy(state, args):
    if args.days < 0:
        raise Refused("--days needs a number of days from today")
    session_of(state.same_run(args.run), args.session)
    main = own_checkout(args.repo)
    project = Project(main)  # refuses before anything is made
    commit = output("rev-parse", "--verify", f"{args.at}^{{commit}}", at=args.repo)
    folder = home() / "copies" / f"{main.name}-{secrets.token_hex(3)}"
    ends = (now() + timedelta(days=args.days)).isoformat(timespec="seconds")
    with made(main, folder, "--detach", folder, commit):
        key, _ = reserve(state, args.session, folder, "copy", purpose=args.purpose, ends=ends)
    print(f"{folder}\nA copy at {commit[:12]} for: {args.purpose}. When it is not needed any more: finish {key}")
    if output("status", "--porcelain", "-uall", at=args.repo):
        print("There are files without a commit, and the copy does not have them.")
    share_data(project, main, folder)


def finish(key):
    def change(folders):
        if key not in folders or folders[key]["kind"] != "copy":
            raise Refused(f"There is no copy {key} at this place. A worktree ends with its session: session <name> --status done")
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
        used = {name for name, is_used in submodules(at) if is_used} if inner else set()
        for name, commit in inner.items():
            if name not in used and os.path.lexists(Path(at) / name / ".git"):
                raise Refused(f"There is a repository in {name} that is not a submodule in use. Save it on its own, or use --leave-out {name}")
            now_ = output("rev-parse", "HEAD", at=Path(at) / name) if name in used else commit
            if now_ != commit:  # a setting can make Git ignore this change
                output("update-index", "--cacheinfo", f"160000,{now_},{name}", at=at, env=env)
        changes = names(output("diff-index", "--cached", "--no-renames", "--ignore-submodules=none", "-z", "HEAD", at=at, env=env))
        for line, name in zip(changes[::2], changes[1::2]):
            if line.split()[1] == "160000" and line.split()[0] != ":160000" and name not in used:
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
    return found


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
    for line in output("submodule", "status", at=at).splitlines():
        yield re.sub(r" \([^()]*\)$", "", line[1:].split(" ", 1)[1]), not line.startswith("-")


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


def only_here(at, project, main, inner="", removal=True):
    """Why the removal of this folder would lose something, or an empty text."""
    at, where = Path(at), f"the submodule {inner} has " if inner else ""
    own = git_folder(at)
    for sign in ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG", "refs/worktree"):
        if (own / sign).exists():
            return f"{where}a step of Git that is not finished ({sign})"
    known = on_servers(at) if inner else tips(at, "refs/archive")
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
    for top, folders, files in os.walk(own / "modules") if removal else ():
        if "HEAD" in files and "objects" in folders:
            folders[:] = []
            if Path(top) not in used_stores:
                return f"{where}the history of a submodule that is not in use: {Path(top).relative_to(own / 'modules').as_posix()}"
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
            return f"{where}a commit that its server does not have, or that server does not answer"
    elif not output("for-each-ref", "--count=1", "--contains", "HEAD", "refs/heads", "refs/remotes", "refs/archive", at=at):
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
    found = []
    for top, names, files in os.walk(folder):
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


def stays(key, entry, states, apply):
    """Why a folder stays, or an empty text. Any doubt keeps it."""
    path = Path(entry["path"])
    try:
        if entry["kind"] == "copy":
            if datetime.fromisoformat(entry["ends"]) > now():
                return f"in use until {entry['ends'][:10]}: {entry['purpose']}"
        else:
            which = (entry["state"], entry["owner"], entry["project"], entry["stream"])
            if which not in states:
                states[which] = None
                states[which] = state_of(entry, path)
            if states[which] is None:
                return "its state cannot be read"
            session = next((s for s in states[which]["sessions"] if s["name"] == entry["session"]), None)
            if session is None or session["status"] != "done":
                return f"its session {entry['session']} is {session['status'] if session else 'not in the state'}"
    except (subprocess.CalledProcessError, Refused, RuntimeError, ValueError, KeyError, OSError):
        return "its state cannot be read"
    try:
        trees = worktrees(path)
        main = next(iter(trees))
        if path == main:
            return "it is a main checkout"
        if path not in trees or marked(path) != key:
            return "it is not the recorded folder"
        if re.search(r"^locked", trees[path], re.M):
            return "it is locked"
        mount = foreign(path)
        if mount:
            return f"it has a mount or a junction: {mount}"
        lost = only_here(path, Project(path), main)
        others = {*trees, *(Path(one["path"]) for one in my_folders().values())} - {path}
        link = "" if lost else links_into(path, sorted(one for one in others if one.is_dir()))
        if lost or link:
            return lost or f"{link} links into it"
        return "a program works in it" if (apply or os.name != "nt") and in_use(path) else ""
    except (subprocess.CalledProcessError, Refused, RuntimeError, OSError, ValueError) as error:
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
    print(f"{path}: removed. Its branch stays." + (f" {kept} older commit(s) are at refs/removed/{plain(path.name)}-{key}/" if kept else ""))


def clean(apply):
    folders, states = my_folders(), {}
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
        why = stays(key, entry, states, apply)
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


# --- Safety copy

def safety_copy(owner, args):
    top = Path(output("rev-parse", "--show-toplevel", at=args.repo))
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.name) or args.name.endswith((".", ".lock")) or ".." in args.name:
        raise Refused(f"{args.name!r}: use letters, digits, points and hyphens")
    need_commit(top)
    leave_out = [Path(os.path.normpath(name)).as_posix() for name in args.leave_out]
    for name, used in submodules(top):
        found = only_here(top / name, Project(top), top, name, removal=False) if used else ""
        if found:
            raise Refused(f"{found}. First make a safety copy in {name}, on a branch of its own.")
    ref, url = f"refs/archive/{owner}/{now().date()}/{args.name}", address(top, "--push")
    if not url:
        raise Refused("This checkout has no remote, or several and no origin.")
    head = output("rev-parse", "HEAD", at=top)
    mine = without([head], on_server(top, remote_of(top), url))

    def log(*how):
        return output("-c", "core.quotePath=false", "-c", "log.showRoot=true", "log", "--stdin", "--diff-merges=first-parent", "--no-renames",
                      "--ignore-submodules=none", *how, at=top, text=mine)

    tree = whole_tree(top, leave_out)
    changed = names(output("diff", "--name-only", "--no-renames", "--ignore-submodules=none", "-z", "HEAD", tree, at=top))
    committed = names(log("--format=", "--name-only", "-z"))
    for name in leave_out:
        if any(below(one, [name]) for one in committed):
            raise Refused(f"--leave-out {name}: it is in a commit that this server does not have, and a safety copy would publish that commit. Tell the user.")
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
        print("\nGit does not keep all parts of these files, because of a filter or of line ends. The copy does not have these parts:\n" + "\n".join(parts))
    if not args.push:
        print(f"\nNothing is pushed. Look for secrets and private data in all of this. Then repeat the command with --push {listed}")
        return
    if args.push != listed:
        raise Refused(f"The files or commits have changed since the list. Look at the new list above, then use --push {listed}")
    if output("ls-remote", url, ref, at=top, env=reach(top)):
        raise Refused(f"{ref} exists already. A safety copy is never replaced: use another name, such as {args.name}-2.")
    commit = output("commit-tree", tree, "-p", head, "-m", f"safety copy {args.name}, not finished", at=top)
    output("push", "--quiet", "--no-follow-tags", "--no-recurse-submodules", f"--force-with-lease={ref}:", url, f"{commit}:{ref}", at=top, env=reach(top))
    output("update-ref", ref, commit, at=top)  # so that clean knows what is saved
    print(f"\n{commit} {ref}\nin {repository_name(url)}")


# --- Commands

def arguments(given):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, text, stream=False, run=False):
        one = commands.add_parser(name, help=text)
        if stream:
            one.add_argument("--stream", default="main")
        if run:
            one.add_argument("--stream", help="not needed: the run names its stream")
            one.add_argument("--run", required=True, help="the name that take-over printed, such as main.3.a1b2c3")
        return one

    command("start", "what a new session must know; changes nothing")
    command("place", "the name of this place").add_argument("--name")
    command("show", "one stream, or the saved state of one session", stream=True).add_argument("name", nargs="?")
    one = command("take-over", "become the coordinator, with a new run", stream=True)
    one.add_argument("--as", dest="who", required=True, help="agent and session, without names of accounts or machines")
    one.add_argument("--words", default="", help=WORDS_HELP)
    one.add_argument("--new", action="store_true", help="begin a stream")
    one.add_argument("--same-project", action="store_true", help="the user says that the stream belongs to this project")
    one.add_argument("--confirm-visible", action="store_true", help="the user knows who can read the state")
    command("check", "may this run go on, push and merge?", run=True)
    one = command("set", "change the state of a stream", run=True)
    one.add_argument("--state", choices=STATES, required=True)
    one.add_argument("--words", default="", help=WORDS_HELP)
    one = command("session", "add or change a session", run=True)
    one.add_argument("name")
    one.add_argument("--task")
    one.add_argument("--status", choices=STATUSES)
    one = command("save", "save the state file of a session", run=True)
    one.add_argument("name")
    one.add_argument("file", help="the notes, or - to read them from the input")
    one = command("new", "make a worktree for a session", run=True)
    one.add_argument("session")
    one.add_argument("--branch", required=True)
    one.add_argument("--safety-copy", metavar="REF", help="take the work from this safety copy, refs/archive/...")
    one.add_argument("--base", help="where a new branch starts; without it, the main branch of origin")
    one.add_argument("--folder")
    one = command("adopt", "record a worktree that exists", run=True)
    one.add_argument("session")
    one.add_argument("path")
    one = command("copy", "make a copy for a review or a trial", run=True)
    one.add_argument("session")
    one.add_argument("--purpose", required=True)
    one.add_argument("--at", default="HEAD")
    one.add_argument("--days", type=int, default=2)
    command("finish", "end a copy").add_argument("id")
    command("clean", "list the recorded folders that can go").add_argument("--apply", action="store_true")
    one = command("safety-copy", "save files without a commit on the server")
    one.add_argument("name")
    one.add_argument("--leave-out", action="append", default=[], metavar="PATH")
    one.add_argument("--push", metavar="LIST", help="the name of the list that you have looked at")
    for name in ("new", "copy", "safety-copy"):
        commands.choices[name].add_argument("--repo", default=".", type=lambda path: Path(path).resolve())
    return parser.parse_args(given)


def main(given):
    args = arguments(given)
    if args.command == "place":
        place = this_place(args.name)
        print(f"{place['label']} ({place['id']})")
        return
    if args.command == "finish":
        return finish(args.id)
    if args.command == "clean":
        clean(args.apply)
        return
    where = args.path if args.command == "adopt" else getattr(args, "repo", None) or Path.cwd()
    project = Project(Path.cwd())  # it says where the state is, also for a worktree of another repository
    if args.command == "safety-copy" or not project.url:
        project = Project(Path(where).resolve())
    owner = setting("work.owner", at=project.top).lower()
    if args.command == "start":
        return start(project, owner)
    if not owner:
        raise Refused("This account has no owner name. Ask the user for the name that they use in all their environments, "
                      "then: git config --global work.owner <name>")
    if not NAME.fullmatch(owner):
        raise Refused(f"work.owner is {owner!r}: use lower-case letters, digits and hyphens")
    if args.command == "safety-copy":
        return safety_copy(owner, args)
    if not project.url:
        raise Refused("This folder does not say where the state is. Go into a checkout of the project, or set work.state.")
    run = getattr(args, "run", None)
    if run is not None and not RUN.fullmatch(run):
        raise Refused(f"--run {run}: give the name that take-over printed, such as main.3.a1b2c3")
    if run and args.stream not in (None, run.split(".")[0]):
        raise Refused(f"The run {run} is not of the stream {args.stream}.")
    state = State(project.url, owner, project.name, run.split(".")[0] if run else args.stream, project.top).load()
    if args.command == "check":
        print(f"Run {run_name(state.stream, state.same_run(args.run, running=True))} is the current one, and the work is running.")
    elif args.command == "adopt":
        record(state, args, Path(output("rev-parse", "--show-toplevel", at=args.path)))
    elif args.command == "take-over":
        take_over(state, args, project)
        clean_by_itself()
    else:
        {"show": show, "new": new, "copy": copy, "set": set_state, "session": set_session, "save": save}[args.command](state, args)
        if args.command == "save":
            clean_by_itself()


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
    except (RuntimeError, OSError, Moved) as error:
        print(f"Not done: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    listen()
    for stream_ in (sys.stdout, sys.stderr):
        stream_.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(run(sys.argv[1:]))
