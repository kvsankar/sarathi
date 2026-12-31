# Pause

Do this for each branch that you work on. If you lead other sessions, tell each of them to do the same.

1. **Stop.** End your own programs, timers and helpers. First write down what they have found. Start nothing, merge
   nothing, and open no pull request. If a rebase or a merge is not finished, finish it or take it back (`git rebase --abort`). If
   you cannot, say so in the note.
2. **Look at what you will publish.** What is on a server cannot be taken back with certainty. Look at
   `git status --short -uall`. Then run `git fetch --prune origin` and `git log -p HEAD --not --remotes=origin`.

   Look for secrets, private data, and data that you may not share. If you find any in a commit, do not push. Tell the
   user.
3. **Save the work:**

   | Your work | Do this |
   |---|---|
   | finished and tested | commit it, and push its branch |
   | not finished, no open pull request | commit it, say so in the message, and push its branch |
   | not finished, with an open pull request | save the files with the note: a push could start checks, or look ready |
   | the user wants no commit on the branch | save the files with the note |
   | a hook refuses the commit, or the server refuses the push | save the files with the note. Never go around a hook, and never force |

4. **Save the note:** `work save <file> --state paused`. If the session, the agent, the account or the machine only
   changes, use `--state handed-over --words "<the user's words>"`.
5. **Read the answer.** It says which files and commits are only in this folder. Tell the user.
6. **Write in the project's work record** which branches belong together and what comes next, if there are several.

## Save Files Without A Commit

`work save <file> --state paused --files` first lists every file and commit that would be published, and the server that
gets them. Nothing is sent yet. Look at the list. If the repository is public, show the list to the user, and go on only
after a yes. Then repeat the same command with the `--push` that it prints.

- The files are in a commit that only the note leads to. Your branch and your files do not change.
- They are not private: everybody who can read the repository can get them, also after a later note.
- `--leave-out <path>` leaves a file out.
- A submodule with work of its own comes first. Best is to push its branch. If that is not possible, run `save --files` in it, on a
  branch. Then write in the outer note that the submodule has a note of its own.
- In the middle of a rebase or a merge, finish it or take it back first.
- If a hook or the server refuses this too, ask the user.

## The Note

Write for a reader who knows the project, but not your conversation. Keep it short, and point to files of the project
where they say more.

1. **Goal,** and what the user decided about it, in the user's words, with the date.
2. **State:** pull request, what is tested, what is reviewed, and what is not. Branch, commit and saved files are in the
   note by themselves.
3. **What was running,** its result so far, and the exact command to go on.
4. **Next steps** in their order, and what each one waits for.
5. **Open findings and questions,** and the permissions that the user gave, with their limits.
6. **What is not in Git:** name, size, and how to make it again.

Write no secret, account name, machine name or absolute path.
