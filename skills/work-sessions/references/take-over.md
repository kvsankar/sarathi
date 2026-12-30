# Get The Work

`work show` says for each worktree where it is. A session can have several folders with the same branch, in several
places. `show` says if the work went on later in another one.

## The Folder Is Here

Its earlier session has ended, and you are its successor. First look:

```bash
git fetch origin
git status --short -uall
git log --oneline -3
```

Compare the branch, the commit and the files with the notes and with the server.

- **The folder is the newest:** go on in it. Newer files are work of the last turn: keep them, and read them first.
- **The server has commits that are not here, or the work went on later somewhere else:** this folder is older. Files
  without a commit in it can be old copies of work that is finished. Do not build on them. If there are none,
  `git merge --ff-only origin/<branch>` brings the folder up to date. If there are some, compare them with the server's
  branch, and ask the user before you drop any.
- **Both have commits of their own:** somebody has rebased or changed the branch. `git range-diff origin/<branch>...HEAD` shows
  which commits are the same work. If the server has all of it, make a new worktree from the server's
  branch, and leave the old one to `clean`:
  `work new <session> --branch <branch>-2 --base origin/<branch> --run <run>`. If not, ask the user.
- **Then** take the folder for this run: `work adopt <session> <path> --run <run>`.

If a program of the old session still runs there, do not stop it. Ask the user.

## The Folder Is In Another Place, Or Gone

The work comes from the server. A folder with the same name at your place is something else. Files that were never
saved are only in the other place. Tell the user if the notes name such files.

1. **With a safety copy:** the notes give its full name. If they do not, `git ls-remote origin "refs/archive/<owner>/*"` lists
   them.

   ```bash
   work new <session> --branch <branch> --safety-copy refs/archive/<owner>/<date>/<name> --run <run>
   ```

   The worktree then has the files as they were: finished commits on the branch, and the rest without a commit. Read what
   the command says about the server's branch.
2. **Without a safety copy:** `work new <session> --branch <branch> --run <run>` gets the branch from the server. If it refuses
   because the server does not have the branch, the work is only in the other place. Tell the user.
3. Set up the worktree as the project says (submodules, packages).

## Then

- Bring the branch up to date as the project says. A safety copy counts as not tested and not reviewed.
- After a rebase, push only with a lease on the commit that the notes give:
  `git push --force-with-lease=refs/heads/<branch>:<full commit> origin HEAD:refs/heads/<branch>`. If the server has other
  work on this branch, stop and ask.
