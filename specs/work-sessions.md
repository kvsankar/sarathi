# Specification: work-sessions

The skill `work-sessions` lets work that several agent sessions do together stop and go on, on any
machine and with any agent. It also removes the worktrees and copies that sessions make.

## Terms

| Term | Meaning |
|---|---|
| **Owner** | One person, with one name in all their environments. The owner decides about their work. |
| **Place** | One environment with its own files: a user account on a machine, a WSL distribution, a container. |
| **Agent** | A program that runs sessions, such as Claude Code, Codex, Antigravity or GitHub Copilot, under any account. |
| **Stream** | One line of work of one owner, with one coordinator and one state. |
| **Session** | One conversation of an agent, with a name, a task and worktrees. |
| **Coordinator** | The session that leads a stream. |
| **Run** | The time in which one coordinator leads. Each take-over gives the next number. |
| **State** | The saved record of a stream, in a Git repository. |

An owner can use many places, and many agents and agent accounts in each place, also at the same time.

## Identity

- **WS-1** The owner name comes from the Git setting `work.owner`. Nothing is derived from an agent, an
  agent account, a user account or an e-mail address.
- **WS-2** Without an owner name, `start` says so when the repository holds saved work of anyone. It
  never reports "nothing is paused" in this case. Every command that writes refuses. An owner without
  saved work sees whose work is there, because the name can be mistyped.
- **WS-3** A place gets a random identifier at its first use, in a file outside the files that people
  copy between machines (dotfiles). It has a label, which the user can change. One home that is used on two
  machines, or was copied to another one, is a place for each machine. Each place is found again. If macOS or
  Windows does not tell which machine it is, the program stops.
- **WS-4** The agent and its account are only a description of the coordinator. No rule depends on them.
- **WS-5** The state holds no host name, user name, absolute path or e-mail address that the program
  adds itself. A repository with a local address appears with its name and a code.

## State

- **WS-10** A state is a chain of commits at `refs/work/<owner>/<project>/<stream>` in the state
  repository. A save needs no checkout, no pull request and no change to a branch.
- **WS-11** The state repository comes from the first of these that is set:
  1. the Git setting `work.state` (an address)
  2. `state_repository` in the project's settings (an address, or the name of a repository beside `origin`)
  3. `origin`, or another remote if it is the only one or the one of the current branch

  A branch without a settings file uses the settings of the main checkout, or of the server's main branch.
  The Git settings of the checkout for logins, addresses and ssh also hold for the state.
- **WS-12** The first state of a stream needs a confirmation that all people who can read the
  repository can read the state.
- **WS-13** Of two take-overs at the same time, one succeeds and the other is refused.
- **WS-14** A session of an older run cannot write. `check` tells it to stop. The name of a run has the
  stream, a number and a random part. So a run of another stream, or of a stream that was deleted, does not fit.
- **WS-15** Saves of several sessions of one run at the same time all arrive.
- **WS-16** A state is `running`, `waiting`, `paused` or `finished`. Work is `finished` only when all
  sessions are done, and it gets no new session before the next take-over. A new session may take over `waiting` work by
  itself. It takes over other work only with words of the owner. Changes to `waiting`,
  and out of `paused`, need words of the owner too.
- **WS-17** One owner can have several streams. They do not affect each other. Two projects that use one
  state repository do not affect each other. A stream can have been begun
  for a project with another address, such as a fork. The program then refuses until the owner says that it
  is the same project. One owner's commands
  never change a state of another owner.
- **WS-18** The program refuses a state in a newer format, and settings that ask for a newer program.
- **WS-19** If the state cannot be read, or the folder does not say where it is, the program says so. It
  never says then that nothing is saved. The same holds for work of the owner under another project name.
  If `start` finds nothing, it reads the settings on the server, because the checkout can be older. It also
  names the other repositories where this place knows saved work.
  `start` reads also where the account may not write.

## Worktrees

- **WS-20** The state gives for each worktree: place, repository, branch and folder name. A folder
  counts as present only when the place is the same and the folder is the recorded one. The same name in
  another place is a different folder.
- **WS-21** One worktree belongs to one session. A second active session of any stream of the same
  place cannot get it.
- **WS-22** A review copy is a detached worktree with an owner session, a purpose and an end date. It is
  recorded only at its place. The program says so if files without a commit are missing in it.
- **WS-23** A project can name large data files. A new worktree or copy shares them in a way that takes no
  extra space, if the file system can do it. If not, nothing is copied, and the program names the folder to
  read them from.
- **WS-24** A worktree gets the server's branch, also when the clone does not follow it. A local branch that is
  behind is brought up to date. If both have work, the program refuses. It also refuses to begin a branch again on
  which the session has worked, when the server does not have it. The program says where a branch came from.
- **WS-25** A failure leaves no folder, no branch and no record, and a branch that it moved goes back,
  unless another session has committed on it since. It never
  touches those of another session. No advice of the program can touch them either.
- **WS-26** `show` compares a folder with the server's branch. It says if the server has commits that the folder does
  not have, or if both have some. It also says if the work of a session went on later in another folder.
- **WS-27** A worktree can be of another repository than the one that names the state. All commands work in it.
- **WS-28** `new --safety-copy <ref>` makes the worktree from a safety copy. Files that had no commit have none again,
  and no branch ever points to the unfinished commit of the copy. If the server's branch has other commits, the program
  says so. It gives the push that replaces them only if the work did not just go on there. A local branch with commits
  that the copy does not have is never moved.

## Clean-Up

- **WS-30** `clean` looks only at folders that this program recorded at this place.
- **WS-31** A worktree may go when its session is `done`. A copy may go when it is finished or its end
  date has passed. The record of a folder that is gone stays as long as Git knows the worktree.
- **WS-32** A folder goes only if everything in it is proven to be somewhere else. Git settings and marks in
  the index that hide files do not count. Each of these keeps the folder, with the reason in the report:
  - a changed, staged or new file, unless a safety copy that this clone has pushed has exactly these files
  - an ignored file, unless its own name is of a kind that can be made again. The name of the folder around it
    also counts if a tool put a file there that makes Git ignore the whole folder
  - a file with parts that a filter does not give to Git, such as the results in a notebook
  - a file with mixed line ends that Git would make equal
  - a repository inside such an ignored folder, also a bare one
  - shared data that differs from the main checkout, also below an ignored folder such as `build`
  - a current commit that is on no branch, no remote and in no safety copy
  - a step of Git that is not finished, such as a rebase or a merge
  - a submodule with such work, with commits that its server does not have now, or with a worktree of its own
  - the history of a submodule that is not in use
  - a mount, or a junction of Windows
  - a link from another folder, also one that only leads through this one, or a program that works in it. If the system does not tell, it stays
  - a lock, a main checkout, a folder that is not the recorded one, an error of Git, or a state that cannot be read
- **WS-33** `clean` only lists. `clean --apply` removes. With the user's Git setting `work.autoclean`,
  `take-over` and `save` also remove. A project cannot switch this on.
- **WS-34** No branch is ever deleted.
- **WS-35** After a rebase, for example, only the history of a worktree knows the older commits. When the
  worktree goes, these commits get a name at `refs/removed/` in the main repository. The same holds for its submodules.
  If this fails, the folder stays. For a folder that is gone, `clean` gives these commits their names too, before it
  says how to make Git forget the worktree. If submodules have history there, it gives no such advice.

## Safety Copy

- **WS-40** `safety-copy` saves all changed and new files as a commit at
  `refs/archive/<owner>/<date>/<name>`, without a change to the branch, the index or the files. It also
  saves files that a mark in the index hides from Git's status, and what is staged outside a sparse checkout. It refuses a repository inside the
  repository, if it is not a submodule.
- **WS-41** Without `--push` it only lists what would be published, with all names, and the address that gets it.
  The list has each commit that this server does not have now, with its whole message and its files, whatever the
  Git settings hide. Other servers and old memories of this one do not
  count.
- **WS-45** `--push` needs the name of that list, and refuses if anything in it has changed since. Nothing else is
  published, such as branches of submodules.
- **WS-46** A file or folder that is left out is not published,
  also when it is staged. The program refuses if it cannot leave it out, or if no file has exactly this name.
- **WS-42** It never replaces a safety copy.
- **WS-43** It refuses when a submodule holds work that is only on this machine, and names the submodule. This
  holds also for one that is not in use, or that left the index. A new commit of a submodule is in the copy.
- **WS-44** Files that a sparse checkout leaves out are not deleted files. A folder that cannot be read is an error.

## Environments

- **WS-50** It runs on macOS, Linux, WSL and Windows with Git 2.31 or later and Python 3.9 or later,
  without other packages.
- **WS-51** It never waits for a password or another answer on the terminal. A server that does not answer is an
  error after a fixed time.
- **WS-53** A program that is stopped stops its own commands and undoes what is half done.
- **WS-52** It needs no hook and no function of one agent, and no function of one Git server.
