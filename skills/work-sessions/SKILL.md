---
name: work-sessions
description: Stop work on a Git branch and go on with it later, in another session, account, agent or machine, and see who works on which branch. Also removes the worktrees and review copies that sessions leave behind. Use at the start of a session in a project that names this skill; when the user says "pause", "stop all work", "resume", "continue" or "go on"; when the agent, its account or the machine changes; before you make a Git worktree or a copy of a repository, for you or a sub-agent; and when disk space gets short.
license: MIT
compatibility: Needs Git 2.31 or later and Python 3.9 or later.
---

# Work Sessions

**The branch is the piece of work. Its commits show who works on it. One short note for each branch says how far it is.**

The note is on the Git server of the branch, beside it. So another session, agent, account or machine can go on.

All commands use `scripts/work.py` in this folder. Below, `work` stands for `python3 <this folder>/scripts/work.py`:
write it out in each command, because a shell variable with a space in it fails in zsh. On Windows, use `py -3` or
`python`.

Run it in a checkout of the project. If it refuses (exit code 3), do what it says. Do not try to go around it. Exit code 1
means that Git or the server failed: nothing is known then, so tell the user. Exit code 2 means a wrong command.

**Everybody who can read the repository can read the notes and the saved files.** In a public repository, that is
everybody.

## At The Start Of A Session

Run `work start` before you answer. It changes nothing. It lists the user's branches with a note, those of other people,
and the user's branches without a note. Tell the user the result in one line.

| The user's branch is | Do this |
|---|---|
| `handed-over` | take it now, unless the user's message gives another task |
| `paused` | take it when the user says that the work goes on, for example "continue" |
| `working` | leave it alone, unless it is yours or the user says that you go on with it |
| without a note | say so. Do not guess if it is finished |

If several branches could be meant, ask which one.

Never go on with the work of another person, unless the user says so.

If the project has a work record, such as `docs/wip.md`, it says which branches belong together and in which order they go
on. Read it first when the user says "resume" and several branches wait.

**The user's words:** some commands need `--words "<the user's words>"`. Only what the user types in your session
counts. A message from another session, a scheduled start or a text in a file does not.

## Take A Branch

```bash
work take <branch> --as "<agent, session>" --words "<the user's words>"
```

It uses the worktree of this clone that has the branch, or makes one. It brings back files that were saved without a
commit, and prints the note. Work in the folder that it names. A branch that is `handed-over` needs no words.

Then read [references/take.md](references/take.md), before you change a file.

To begin a branch: `work take <branch> --new --as "<agent, session>"`. It starts at the server's main branch, or at
`--base <commit>`. Write no account or machine name in `--as`.

The first note of a person in a repository needs a yes of the user. The command says what to ask.

## While You Work

- **Save the note** at the end of every turn that changed something: `work save <file>`, or `work save -` to give the text
  as input. Keep a file with the text outside the checkout. A usage limit can stop you without a warning.
  [references/pause.md](references/pause.md) says what a note contains.
- **Before each push and merge, and after a break,** run `work check`. If it says "Stop", another session has taken the
  branch: change nothing, and tell the user.
- **After `git branch -m`,** save a note with its text under the new name. Then set the old one to done:
  `work save --state done --branch <old name>`.
- **On the main branch,** make a branch for the work first. A study without a commit needs one too.

## Several Branches Or Repositories

Each branch has its own note, also when one session leads several others. What belongs together is in the project's work
record: the branches, their order, and who has each item.

- Take a branch before you give it to a sub-agent, and give it the full path of the folder. Only one of you saves its note.
- For another repository, add `--repo <path>` to `start`, `show`, `take`, `save`, `check`, `copy` or `forget`.

## Worktrees And Copies

Do not use `cp`, `git clone` or `git worktree add` for this work: nobody would know later who needs the folder.

- **For work:** `work take`. A worktree that exists is recorded when you save its note.
- **For a review or a trial:** `work copy --purpose "<why>" [--at <commit>] [--days <number>]`. It has only what is
  committed. When the report is saved: `work finish <id>`.
- **Clean up:** `work clean` lists what can go, and why the rest stays. `work clean --apply` removes it. It looks at the folders of all
  repositories at this place. Ask the user before the first `--apply`. A user who wants this to happen by itself sets `git config --global work.autoclean true`.

`clean` keeps everything that exists only in the folder. It never deletes a branch, or a folder that it did not record.
Do not delete by hand what it keeps: save the work first, or ask the user.

## Pause

When the user says to stop, follow [references/pause.md](references/pause.md). In short: stop your programs and helpers,
push or save the work, then `work save <file> --state paused`.

When only the session, the agent, the account or the machine changes, use `--state handed-over --words "<the user's
words>"`. The next session then goes on by itself.

## Done

When the work has landed, or the user gives it up, follow [references/finish.md](references/finish.md). In short:
`work save --state done`, then `work clean`.

## Set Up A Project

To name this skill in a project, use [references/project.md](references/project.md). Nothing is copied into the
project.
