# Pause

1. **Stop.** End your own programs, timers and helpers. First write down what they have found. Start nothing, merge
   nothing, and open no pull request. The coordinator tells every session to do the same.
2. **Look at what you will publish.** What is on a server cannot be taken back with certainty. In each checkout, look
   at `git status --short -uall`. Then run `git fetch --prune origin` and `git log -p HEAD --not --remotes=origin`.

   Look for secrets, private data, and data that you may not share. If you find any in a commit, do not push. Tell the
   user.
3. **Save the work:**

   | Your work | Do this |
   |---|---|
   | finished and tested | commit it, and push its branch |
   | not finished, no open pull request | commit it, say so in the message, and push its branch |
   | not finished, with an open pull request | make a safety copy: a push could start checks, or look ready |
   | the user wants no commit on the branch | make a safety copy |
   | a hook refuses the commit, or the server refuses the push | make a safety copy. Never go around a hook, and never force |

   A **safety copy** is a commit on the server that no branch shows. It is not private: everybody who can read the
   repository can get it. It goes to `origin`, also when `work.state` names another repository.

   Run `work safety-copy <name>`. It lists every file and commit that would be published, and the server that gets them.
   Look at the list. If the repository is public, show the list to the user, and go on only after a yes. Then repeat the
   same command with the `--push` that it prints.

   `--leave-out <path>` leaves a file out. Your branch and your files do
   not change.

   Submodules need their own safety copy first. Write the name of the copy, and the repository that it prints, in the
   notes. If a hook or the server refuses the safety copy too, ask the user.
4. **Save the notes:** `work save <name> <file> --run <run>`.
5. **The coordinator sets the state** when all sessions have saved: `work set --state paused --run <run>`, with
   `--words "<words>"` if the user typed them in your session. When only the agent, the account or the machine
   changes, use `waiting`, which needs the words: the next session then goes on by itself.
6. **Check** with `work show` that each session has a new time under "Saved". Tell the user what is only at this place.

## The Notes

Write for a reader who knows the project, but not your conversation. Give them to `work save <name> - --run <run>` as
input, or write them to a temporary file.

1. **Goal,** and what the user decided about it, in the user's words, with the date.
2. **State of each piece of work:** repository, branch, full commit, pull request, name of the safety copy. Say what is
   tested, what is reviewed, and what is not.
3. **What was running,** its result so far, and the exact command to go on.
4. **Next steps** in their order, and what each one waits for.
5. **Open findings and questions.**
6. **What is not in Git:** name, size, and how to make it again.

The notes of the coordinator also have the permissions that the user gave, with their limits, and the order in which
the sessions start. Write no secret, account name, machine name or absolute path. Everybody who can read the state
repository can read the notes.
