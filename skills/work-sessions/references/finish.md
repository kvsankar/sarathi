# Finish

Do this when the work of a session is on the main branch, and again for the coordinator at the end.

1. **Save the notes once more.** They say what is on the main branch, with the commit, and what the user decided. Take out
   steps that are done: a reader takes old next steps for open ones.
2. **Set the session to done,** then run `work clean`.
3. **Branches.** `clean` leaves them. Delete a merged branch here with `git branch -d <branch>`, which refuses if work would be
   lost. For the branch on the server, follow the rules of the project. If it has none, ask the user.
4. **Safety copies.** One may go when the main branch has all of its work. After a rebase, Git cannot tell this, so compare the
   files:

   ```bash
   git fetch origin refs/archive/<owner>/<date>/<name>
   git diff origin/<main branch>...FETCH_HEAD
   git diff FETCH_HEAD origin/<main branch>
   ```

   The first shows what the copy added. The second must not take any of it away, unless a later change replaced it. Then
   delete exactly the commit that you compared, after the user's yes. Never delete one of another person.

   ```bash
   git push --force-with-lease=refs/archive/<owner>/<date>/<name>:<full commit> origin :refs/archive/<owner>/<date>/<name>
   ```

5. **Other places** can still have worktrees of this work. `work show` names them. They go when `work clean --apply` runs there.
