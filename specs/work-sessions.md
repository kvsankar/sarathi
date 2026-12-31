# Specification: work-sessions

The skill `work-sessions` lets work of agent sessions stop and go on, on any machine and with any agent. It also removes the
worktrees and copies that sessions make.

## The Model

**The branch is the piece of work. Its commits show who works on it. One short note for each branch says how far it is.**

| Question | Where the answer is |
|---|---|
| What is the work? | the branch name and its commits |
| Who works on it? | the person who saved the note last. Without a note: the author of the last commit that is not a merge |
| Is it paused? What is next? | the note |
| What belongs together? | the project's own work records, such as `docs/wip.md` or an issue |

There is no owner name, no name for the work, and no central state.

| State of a note | Meaning | What a new session of the same person does |
|---|---|---|
| `working` | a session has the work now | leaves it alone, unless the person says to take it |
| `handed-over` | the next session goes on | goes on without a question |
| `paused` | the person stopped it | goes on when the person says so |
| `done` | the work has landed, or is given up | nothing. The worktree may go |
| no note | nobody saved a state | shows the branch, and does not guess |

`done` is said and not guessed: after a squash merge, Git cannot tell that a branch has landed.

A **place** is one environment with its own files: a user account on a machine, a WSL distribution, a container.

## Cases

**1. One person, one account.** Ann pauses `work/eclipse`. The next day she says "resume". The agent finds one paused note
with her address, and goes on.

**2. One person, another account, agent or machine.** The new account has the same Git address for this repository. The agent
gets the branch and the note from the server, and goes on. It makes its own worktree. It never needs the old folder.

**3. Two people, two branches.**

```text
branch            last commit by   note
work/eclipse      Ann              paused, saved by Ann
work/login        Ravi             paused, saved by Ravi
```

Ann says "resume". The agent offers `work/eclipse`. It can show `work/login` as Ravi's work, and never goes on with it by
itself.

**4. Ravi builds on Ann's branch.** He starts `work/login-2` from `work/eclipse`. His branch contains commits of both, but the
last one is his. So it is Ravi's work. This is why the last commit counts, and not all commits.

**5. Ravi adds one commit to Ann's branch.** The last commit is now his, but the note is still Ann's. So it stays Ann's work,
and the agent tells her about his commit.

**6. Two people share one branch.** There is one note, because there is one piece of work. Ravi reads Ann's note, and adds to
it. If Ann is `working`, his agent tells him first.

**7. Two sessions save at the same time.** Each save builds on the note that the session read last. The server accepts the
first one and refuses the second. That session reads the new note, and tells the person.

**8. Work without a commit, such as a study.** The agent makes a branch for it. The branch has no commits of its own yet, so the
note says whose it is.

**9. Work in several repositories.** Each repository has its own branch and its own note. The project's work record says that
they belong together, in which order they go on, and who has each item. "Resume" starts at this record.

**10. A session that leads others.** Its plan is in the work record. It has no special state. To pause everything, each branch
gets its note, and the record gets the order of the next steps.

**11. Work on the main branch itself.** One person alone can save a note for `main`. If there is a note of another person,
the agent proposes a branch.

**12. A branch with no note.** It can be new, forgotten or abandoned. Git cannot tell which. The agent lists it with its last
date and author, and the person decides.

## What it does not do

- It does not control who may do what. A person with access to the repository can change any note. Git keeps the earlier one.
- It does not prove who a person is. Git addresses are not checked.
- It does not see work that was never pushed or saved.
- It does not see a changed executable bit where Git is set to ignore it (`core.fileMode`).
- It does not tell two sessions apart that use the same clone. Two sessions never work in one folder at the same time.

## Who

- **WS-1** A person is the Git e-mail address of the checkout. A `.mailmap` of the repository can make several addresses one
  person. Capital letters make no difference. Nothing is derived from an agent, an agent account or a user account.
- **WS-2** Without an address, every command that writes refuses. The address that Git makes from the machine name does not
  count.
- **WS-3** A place gets a random identifier at its first use, in a file outside the files that people
  copy between machines (dotfiles). It has a label, which the user can change. One home that is used on two
  machines, or was copied to another one, is a place for each machine. Each place is found again. If macOS or
  Windows does not tell which machine it is, the program stops.
- **WS-4** The first note of a person in a repository needs a confirmation. The question says who can read notes. It also says
  if no commit in the repository has this address. It holds also for the first note on another person's branch.
- **WS-5** A note holds no host name, user name or absolute path that the program adds itself. Its commit has the name
  and address that the person's other commits have.

## Notes

- **WS-10** A note is a chain of commits at `refs/work/<branch>` on the server of the branch. A save needs no pull request and
  no change to a branch. Git alone can read it. Git cannot have a name below another one, such as `fix` and `fix/login`. The
  program then refuses before it makes anything, and says what to do.
- **WS-11** The server is the remote `origin`, or another remote if it is the only one or the one of the current branch. A
  repository without a remote keeps the notes itself, and the program says that they are only on this machine.
- **WS-12** `start` lists the person's branches with a note, those of others, and the person's branches without a note. It
  changes nothing. It works where the account may not write.
- **WS-13** Of two sessions that write at the same time, one succeeds and the other is refused.
- **WS-14** A session can save only on top of the note that its clone has read with `take` or written with `save`. `check` says if
  that is still the newest one, and if the work is `working`. One exception: with the person's words, a clone that does not have
  the branch can set it to `done`. The text and the saved files stay.
- **WS-15** `save` without a text keeps the last text. `save` without a state keeps the state. The first one is `working`.
- **WS-16** `take` needs the person's words, except for a note of the same person that is `handed-over`. Only words of the
  person can set `handed-over`.
- **WS-17** Nobody's note is replaced without a sign. If another person saved the last note, `save` refuses until the session
  has taken the branch with words. On the main branch it proposes a branch. If a branch has no note, and somebody else made its
  last commit, the first `save` needs words too.
- **WS-18** The program refuses a note in a newer format, and settings that ask for a newer program.
- **WS-19** If notes cannot be read, the program says so. It never says then that nothing is saved. One damaged note does not
  hide the others. `start` also names notes that this clone knows and the server does not have.

## Worktrees

- **WS-20** A folder counts as here only if Git knows it as a worktree of this clone.
- **WS-21** `take` uses the worktree of this clone that has the branch, also in the middle of a rebase, or makes one.
- **WS-22** A review copy is a detached worktree with a purpose and an end date. It is recorded only at its place. The program
  says so if files without a commit are missing in it.
- **WS-23** A project can name large data files. A new worktree or copy shares them in a way that takes no
  extra space, if the file system can do it. If not, nothing is copied, and the program names the folder to
  read them from.
- **WS-24** A worktree gets the server's branch, also when the clone does not follow it. A local branch that is
  behind is brought up to date. If both have work, the program refuses. It also refuses if the server and this clone do not have the
  branch, and names the place that has it. It begins a branch only with `--new`, and only if no branch and no note has this name.
- **WS-25** A failure leaves no folder, no branch, no note and no record. The note on the server is as before. A branch that
  the program moved goes back, unless another session has committed on it since. It never touches those of another session. No
  advice of the program can touch them either.
- **WS-26** `start` and `show` compare a folder with the server's branch. They say if the server has commits that the folder does
  not have, if both have some, or if the server has no such branch.
- **WS-28** `take` brings back the files that the last note has. Files that had no commit have none again,
  and no branch ever points to the unfinished commit that holds them. If the server's branch went on after they were saved, a new
  folder starts there. It gets the saved files that this branch has not changed since, and the program names the others. If the
  server's branch has other commits in place of these, the program says so, and gives the push that replaces them. A local branch with
  commits that neither has is never moved.

## Clean-Up

- **WS-30** `clean` looks only at folders that this program recorded at this place.
- **WS-31** A worktree may go when the note of the branch that it is on now says `done`. A copy may go when it is finished or its end
  date has passed. The record of a folder that is gone stays as long as Git knows the worktree.
- **WS-32** A folder goes only if everything in it is proven to be somewhere else. Git settings and marks in
  the index that hide files do not count. Each of these keeps the folder, with the reason in the report:
  - a changed, staged or new file, unless files saved with a note, which this clone has read or written, are exactly these
  - an ignored file, unless its own name is of a kind that can be made again. The name of the folder around it
    also counts if a tool put a file there that makes Git ignore the whole folder
  - a file with parts that a filter does not give to Git, such as the results in a notebook
  - a file with mixed line ends that Git would make equal
  - a repository inside such an ignored folder, also a bare one
  - shared data that differs from the main checkout, also below an ignored folder such as `build`
  - a current commit that is on no branch, on no remote and in no note
  - a step of Git that is not finished, such as a rebase or a merge
  - a submodule with such work, with commits that its server does not have now, or with a worktree of its own
  - the history of a submodule that is not in use
  - a mount, or a junction of Windows
  - a link from another folder, also one that only leads through this one, or a program that works in it. If the system does not tell, it stays
  - a lock, a main checkout, a folder that is not the recorded one, an error of Git, or a note that cannot be read
- **WS-33** `clean` only lists. `clean --apply` removes. With the user's Git setting `work.autoclean`,
  `take` and `save` also remove. A project cannot switch this on.
- **WS-34** No branch is ever deleted.
- **WS-35** After a rebase, for example, only the history of a worktree knows the older commits. When the
  worktree goes, these commits get a name at `refs/removed/` in the main repository. The same holds for its submodules.
  If this fails, the folder stays. For a folder that is gone, `clean` gives these commits their names too, before it
  says how to make Git forget the worktree. If submodules have history there, it gives no such advice.

- **WS-36** `forget` deletes a note on the server, only when it is `done`, and only the exact commit that the user has seen. It
  says if files were saved with it.

## Files Without A Commit

- **WS-40** `save --files` saves all changed and new files as a commit that only the note leads to, without a change to the
  branch, the index or the files. It also
  saves files that a mark in the index hides from Git's status, and what is staged outside a sparse checkout. It refuses a repository
  inside the repository, if it is not a submodule.
- **WS-41** Without `--push` it only lists what would be published, with all names, and the address that gets it.
  The list has each commit that this server does not have now, with its whole message and its files, whatever the
  Git settings hide. Other servers and old memories of this one do not
  count.
- **WS-42** Later notes keep the saved files of earlier ones in their history. If the notes of a branch begin again on the
  server, the older ones stay in the clone at `refs/removed/work/`. They are not published again.
- **WS-43** It refuses when a submodule in use holds work that is only on this machine, and names the submodule. If the history of
  one that is not in use is in this folder, the list says that it is not saved. A new commit of a submodule is saved. A shallow
  submodule does not know what the server's branches have, so the program asks the server for its commit.
- **WS-48** In the middle of a rebase or a merge, a note can be saved, but no files.
- **WS-44** Files that a sparse checkout leaves out are not deleted files. A folder that cannot be read is an error.
- **WS-45** `--push` needs the name of that list, and refuses if anything in it has changed since. Nothing else is
  published, such as branches of submodules.
- **WS-46** A file or folder that is left out is not published,
  also when it is staged, and its name is in no note. The program refuses if it cannot leave it out, or if no file has exactly this name.
- **WS-47** `save` says what is only here: files that the note does not have, and commits that no branch of the server has. In a
  rebase, the commits of the branch itself count too. Files that were left out count, and commits of submodules, as far as this
  clone knows. `take` in another place writes into the note what was only in the earlier place.
- **WS-49** The note goes on to name what was saved last while a commit here is on no branch of the server. The same holds while a
  saved file has no commit, and the branch has no newer version of it. An older version is better than nothing. If something of it
  is not here when the note stops to name it, `save` says so.

## Environments

- **WS-50** It runs on macOS, Linux, WSL and Windows with Git 2.31 or later and Python 3.9 or later,
  without other packages.
- **WS-51** It never waits for a password or another answer on the terminal. A server that does not answer is an
  error after a fixed time.
- **WS-53** A program that is stopped stops its own commands and undoes what is half done.
- **WS-52** It needs no hook and no function of one agent, and no function of one Git server.
