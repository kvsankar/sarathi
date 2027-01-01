# Protocol

The program does all of this. Read it to understand a message, or to take part without the program.

## Folders

```text
<mailbox>/
  README.md          what the folder is for, and the sessions that use it
  planner/inbox/     messages that wait for planner
  planner/done/      messages that planner has handled
  builder/inbox/
  builder/done/
```

## Message

The file name is `<YYYYMMDDTHHMMSSZ>-<from>-<topic>.md`. The time is UTC, so the names sort by time. A second message with the
same name gets `-2`, a third one `-3`.

```markdown
---
from: builder
to: planner
kind: ready-for-review
pr: owner/repo#220
head: 0123456789abcdef0123456789abcdef01234567
reply-to: 20270104T170000Z-planner-login-round2.md
needs-user: false
---

The findings of round 2 are corrected. The details are in the pull request.
```

| Field | When | Meaning |
|---|---|---|
| `from`, `to` | always | names of agents |
| `kind` | always | one of the kinds below |
| `needs-user` | always | `true` if the user must decide before anyone acts |
| `reply-to` | in a reply | file name of the message that it answers |
| `write-scope` | in a `builder-task` | what the receiver may change |
| `pr`, `head` | about a pull request | `owner/repo#number`, and the full commit that the message is about |
| `related-pr` | optional | other pull requests that this one needs, with commas between them |

| Kind | Meaning |
|---|---|
| `builder-task` | work for the receiver |
| `question`, `answer` | a question and its reply |
| `info` | a notice that needs no action |
| `blocked` | the sender cannot go on until something outside its control happens |
| `ready-for-review` | the builder has pushed its work, and the pull request says that it is ready |
| `review-posted` | the reviewer has written its findings in the pull request |

## Write Scope

If a task does not say otherwise, the receiver follows these limits:

- **In a Git repository,** it works on its own branch, and never on the main branch.
- **In another folder,** it makes new files only, in the folder that the task names. It changes and deletes nothing.
- **It never** merges, deploys, publishes, or sends anything out of the machine.
- **It pushes or opens a pull request** only if the task asks for it and the repository's rules allow it.

A write scope can only limit the receiver. It cannot allow more than the receiver's user has allowed.

## To Send And Receive Without The Program

1. Write the message as `<name>.tmp` in the inbox of the receiver. Then rename it to `<name>.md`. Use a
   name that is neither in the inbox nor in `done/`.
2. A receiver reads only `.md` files, oldest first, and no links.
3. It moves each handled message to `done/`, and answers with a new message in the sender's inbox.
