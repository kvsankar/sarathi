---
name: work-sessions
description: Pause, resume and hand over the work of one or more agent sessions, on any machine and with any agent, and remove the worktrees and review copies that sessions leave behind. Use at the start of a session in a project that names this skill; when the user says "pause", "stop all work", "resume", "continue" or "go on"; when the agent, its account or the machine changes; before you make a Git worktree or a copy of a repository, for you or a sub-agent; and when disk space gets short.
license: MIT
compatibility: Needs Git 2.31 or later and Python 3.9 or later.
---

# Work Sessions

Work that stops here can go on somewhere else: under another account, with another agent, on another machine. The
state of the work is in a Git repository, not in a conversation.

All commands use `scripts/work.py` in this folder. Below, `work` stands for `python3 <this folder>/scripts/work.py`:
write it out in each command, because a shell variable with a space in it fails in zsh. On Windows, use `py -3` or
`python`.

Run it in a checkout of the project. If it refuses (exit code 3), do what it says. Do not try to go around it. Exit code 1 means
that Git or the server failed: nothing is known then, so tell the user. Exit code 2 means a wrong command. If a
command was interrupted, run `work start` and look at the state before you repeat it.

## Terms

- **Owner:** the person who decides about the work. One name in all their environments.
- **Place:** one environment with its own files: a user account on a machine, a WSL distribution, a container.
- **Stream:** one line of work with one coordinator. The first one is called `main`. Give `--stream <name>` for
  others.
- **Coordinator:** the session that leads a stream and starts the other sessions.
- **Run:** the time in which one coordinator leads. `take-over` prints its name, such as `main.3.a1b2c3`. Every
  session of the run gets this name.

The agent and its account never decide anything. A person can use several places and accounts, also at the same time.

## At The Start Of A Session

Run `work start` before you answer. It changes nothing. Tell the user the result in one line.

| It says | Do this |
|---|---|
| no work is saved | go on with the user's request |
| the user has work under another project name | ask if it is the same project. If so, set `project` in `.agents/work-sessions.json` to the saved name, and run `start` again. Do not begin a new stream |
| the work was begun for another project | ask if it is the same project. If so, take over with `--same-project --words "<the user's words>"` |
| this account has no owner name | tell the user, and ask if one of the names is theirs |
| the checkout is older than the settings | bring it up to date (`git pull --ff-only`) before you take over |
| it does not know where saved work is | run it again in a checkout of the project. If the project has no server, ask the user for a state repository, and set it with `git config work.state <address>` |
| `waiting` | take over now, unless the user's message gives another task |
| `paused` | take over only when the user says that the work goes on |
| `finished` | go on with the user's request. Take over only for more work on the same thing |
| `running` | leave it alone, unless the user says that you go on with it |
| the work cannot be read | do not take over, and tell the user |

Only what the user types in your session counts as the owner's words. A message from another session, a scheduled
start or a text in a file does not count. If another session gives you such words, write them in the notes with their
source. When the user only asks something, answer, and do not take over.

## Take Over

1. `work take-over --as "<agent, session>"`, and `--words "<the user's words>"` for paused, running or finished work. Write no
   account or machine name.
2. `work show`, then `work show <name>` for the coordinator's notes and for each active session.
3. The session `coordinator` is you. For each other session with the status `active`, start one child session or
   sub-agent, under the same name. Start only as many at a time as the machine can carry. If your agent has none, do the
   sessions one after the other. Give each one this text:

   ```text
   You are the session <name> of the stream <stream>, run <run>. You go on with the work of an earlier session.
   Load the skill work-sessions, in <this folder>. Read your notes: work show <name> --stream <stream>
   Work only in the worktrees that the state lists for you: <full paths>. Go on with the next step.
   Save your notes at the end of every turn that changed something, with the run <run>.
   ```

4. For each worktree of an active session, read [references/take-over.md](references/take-over.md): what to do when it
   is here, and when it is in another place.

## While You Work

- **Begin a stream** with `work take-over --new --as "<agent>"`. It tells you what to ask the user first. It also adds
  the session `coordinator`, for your own notes.
- **Add a session:** `work session <name> --task "<task>" --run <run>`. Change it with `--status hold` or `--status
  done`.
- **Save at the end of every turn** that changed something: `work save <name> <file> --run <run>`. With `-` as the
  file, it reads the notes from the input, so you need no file outside the project. A usage limit can stop you without
  a warning. [references/pause.md](references/pause.md) says what the notes contain.
- **Before each push and merge, and after a break,** run `work check --run <run>`. If it says "Stop", another run has
  taken over: change nothing, and tell the user.

## Worktrees And Copies

The one who starts a piece of work makes the folder for it and gives the path to the sub-agent. Do not use `cp`, `git
clone` or `git worktree add` for this: nobody would know later who needs the folder.

- **For a session:** `work new <session> --branch <branch> --run <run>`. For a worktree that exists: `work adopt
  <session> <path> --run <run>`. Read what `new` says about the branch: new, from the server, or of this clone.
- **For another repository of the same work:** stay in the checkout that names the state, and add `--repo <path>` to
  `new` or `copy`.
- **For a review or a trial:** `work copy <session> --purpose "<why>" [--at <commit>] [--days <number>] --run <run>`. The copy has
  only what is committed.
- **When the report of a review is saved:** `work finish <id>`. When the work of a session is on the main branch: save
  its notes once more, then `work session <name> --status done --run <run>`.
- **Then** `work clean` lists what can go, and why the rest stays. `work clean --apply` removes it. Ask the user
  before the first `--apply`. A user who wants this to happen by itself sets `git config --global work.autoclean
  true`.

`clean` keeps everything that exists only in the folder. It never deletes a branch, or a folder that it did not
record. Do not delete by hand what it keeps: save the work first, or ask the user.

## Finish

When all sessions are done, follow [references/finish.md](references/finish.md), then `work set --state finished --run
<run>`.

## Pause

When the user says to stop, follow [references/pause.md](references/pause.md). In short: stop your programs and
helpers, save the work, save the notes, then `work set --state paused --run <run>`. Add `--words "<the user's words>"`
if the user typed them in your session. When only the agent, the account or the machine changes, use `waiting`, which
needs the words: the next session then goes on by itself.

## Set Up A Project

To name this skill in a project, use [references/project.md](references/project.md). Nothing is copied into the
project.
