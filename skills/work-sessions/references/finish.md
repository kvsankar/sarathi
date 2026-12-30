# Finish

Do this when the work of a branch is on the main branch, or when the user gives it up. Git cannot tell this after a squash
merge, so the note says it.

1. **Set the note to done:** `work save --state done`. For a branch that is not in this folder, add `--branch <branch>`.
   For a branch that this clone never had,
   add also the user's words with `--words`. Tell the user first if files were saved with the note that are not on the main branch.
2. **Clean up:** run `work clean` in another folder, such as the main checkout. A folder in which a program works stays,
   and your own shell is a program. Other places can still have a worktree of this branch. It goes when `work clean --apply` runs
   there.
3. **The branch.** `clean` leaves it. Delete a merged branch here with `git branch -d <branch>`, which refuses if work
   could be lost. After a squash merge it refuses too: compare the branch with the main branch, and use `-D` only after the user's yes. For the branch on the server, follow the rules of the project. If it has none, ask the user.
4. **The note.** It can stay. If the user wants it deleted: `work forget <branch>` shows it, and says if files were saved with
   it. After the user's yes, repeat it with the `--commit` that it prints. Never delete the note of another person without
   the user's words.
