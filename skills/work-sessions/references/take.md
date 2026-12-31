# After You Take A Branch

`take` says where the folder is, and how it compares with the server.

## The Folder Was Here Already

Its earlier session has ended, and you are its successor. First look:

```bash
git fetch origin
git status --short -uall
git log --oneline -3
```

- **The folder is the newest:** go on in it. Files that are newer than the note are work of the last turn: keep them,
  and read them first.
- **The server has commits that are not here:** this folder is older. Files without a commit in it can be old copies of
  work that is finished. Do not build on them. If there are none, `git merge --ff-only origin/<branch>` brings the folder
  up to date. If there are some, compare them with the server's branch, and ask the user before you drop any.
- **The project has submodules:** after the merge, run `git submodule update --init --recursive`. Without it, a submodule that
  stayed at its old commit looks like a change of yours. If one has work of its own, update only the others, by name.
- **Both have commits of their own:** somebody has rebased or changed the branch.
  `git range-diff origin/<branch>...HEAD` shows which commits are the same work. Ask the user before you drop any.
- **The note has files that this folder does not have like that:** `take` names them, and the command that shows one. The file
  here can be newer. `take` has not changed your files.
- **A step of Git is not finished,** such as a rebase: go on with it (`git status` says how), before you do anything else.

If a program of the old session still runs there, do not stop it. Ask the user.

## The Folder Is New

- It has the branch from the server. Files that were saved with the note are there again, without a commit. Read what
  `take` says about the server's branch. If it names files that were changed there too, compare each one before you go on:
  `git show <commit>:<path>` shows the saved version.
- Files that were never saved are only in the other place. Tell the user if the note or `start` names some.
- If `take` refuses because the server does not have the branch, the work is only in the other place. Tell the user.
- If the note says that a submodule has a note of its own, get a clone of the submodule's repository. Take the branch there, commit
  and push. Then move the submodule here to that commit.
- Set up the worktree as the project says (submodules, packages).

## Then

- Bring the branch up to date as the project says. Files that had no commit count as not tested and not reviewed.
- After a rebase, push only with a lease on the commit that you compared:
  `git push --force-with-lease=refs/heads/<branch>:<full commit> origin HEAD:refs/heads/<branch>`. If the server has other
  work on this branch, stop and ask.
- **The branch of another person,** which the user told you to take: the note is now saved in your user's name. Keep what the
  other person wrote, and add to it.
