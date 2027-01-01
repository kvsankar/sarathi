# Specification: agent-mail

The skill `agent-mail` lets agent sessions on one machine send messages to each other. The sessions can be of different
agents, and under different user accounts.

## The Model

**A mailbox is a folder. A message is one Markdown file in the inbox of its receiver. Nothing else runs: no server, no
database, no service.**

| Word | Meaning |
|---|---|
| agent | one session, with a short name such as `planner` or `builder` |
| mailbox | a folder that some sessions share, usually `.agent-mail/` |
| inbox | `<mailbox>/<agent>/inbox/`: the messages that wait for this agent |
| done | `<mailbox>/<agent>/done/`: the messages that it has handled |
| account | a user account of the system. Sessions of one account have the same rights on files |

The user can read every message, and keeps all decisions.

The layout, the file names and the header are in
[protocol.md](../skills/agent-mail/references/protocol.md). They do not change, because existing mailboxes use them.

## Mailbox

- **AM-01** `locate` prints the mailbox for a folder: `.agent-mail/` in the main checkout of the Git repository, also from a
  worktree. Without Git it is in the folder itself. With `--scope owner` it is in the folder above.
- **AM-02** `init` makes the inbox and the done folder of an agent, and lists the agent in `README.md`. To run it again
  changes nothing.
- **AM-03** Inside a Git repository or a worktree, `init` adds the mailbox to `.git/info/exclude`, once, so that Git
  does not see it. It changes no file of the project. If it may not change `exclude`, it says so and names the line to add. The mailbox is ready then.
- **AM-04** When several sessions run `init` at the same time, each one is in `README.md` afterwards (macOS and Linux).
- **AM-05** `check` lists everything in the mailbox that is not a message, an unfinished message (`.tmp`), an agent's folder or
  `README.md`. A symbolic link, and a file with a second hard link, is not a message. It leaves out `.DS_Store`, which macOS makes.
- **AM-06** `init` refuses a folder that has a `README.md` but no inbox: it is a project, and not a mailbox.

## Messages

- **AM-10** `send` writes one message with the header fields of the protocol, and prints its file name.
- **AM-11** A receiver never sees a half-written message. If `send` fails, no part of the message stays.
- **AM-12** No message replaces another one, also when two sessions send at the same time, or when an earlier message with
  the same name is already in `done/`.
- **AM-13** `send` refuses an unknown kind, a receiver without an inbox, a header value with a line break, an empty body,
  and a `builder-task` without a write scope.
- **AM-14** `reply` sends to the sender of a message, and sets `reply-to`. The topic, `pr` and `head` come from
  the message, if they are not given. The message can be in the inbox or in `done/`.
- **AM-15** `list` prints the names of the waiting messages, oldest first, also within one second. It leaves out unfinished files and links.
  A message that another session moves at this moment is no error.
- **AM-16** `done` moves messages from the inbox to `done/`. It takes file names only, and no paths. It replaces nothing
  there.
- **AM-17** `watch` ends when a message waits, and prints its name. Without mail it ends after 30 minutes, or after
  `--timeout` seconds.

## Two Accounts

- **AM-20** `share --account <name>` gives each named account, and the account that runs it, the right to read, write
  and delete in the mailbox. The rights also hold for everything that either account makes there later, with any umask.
  They give nothing to any other account.
- **AM-21** To run `share` again adds no second entry.
- **AM-22** `share` changes only the mailbox and what is in it. It refuses a folder that is not a mailbox, a mailbox
  with something in it that `check` lists, and a name that is no account of the system. Then it changes nothing.
  It looks at each file again directly before the change. An account that already has rights, and replaces a file
  by a link in the last milliseconds, is not stopped.
- **AM-23** An account can change the rights of its own files only. `share` leaves those of other accounts as they are, and names
  the accounts. If nothing in the mailbox is its own, it is an error.
- **AM-24** `share` works on macOS, and on Linux with `setfacl`. On other systems it is an error that says so.
- **AM-25** After `share`, a session of each account can run every command on the mailbox, also on files that the
  other account made.

## Errors

- **AM-30** An error is one line on stderr, and the exit status is 2. There is no traceback.
- **AM-31** If the system refuses access to the mailbox, the line says what to do: the account that owns
  the mailbox runs `share`, or the user adds the folder to those that the agent's sandbox may write.

## Environments

- **AM-40** It runs on macOS, Linux, WSL and Windows with Python 3.9 or later, without other packages.
- **AM-41** It needs no function of one agent. What a single agent needs to wake up is in
  [harnesses.md](../skills/agent-mail/references/harnesses.md), with its source: a test or the agent's documentation.

## Reasons

- **The mailbox is beside the work,** in the narrowest folder that all its sessions can write. So most sessions need no
  extra right, and no list of all mailboxes is needed.
- **`.git/info/exclude` and not `.gitignore`:** the mailbox is a private arrangement. It does not change the project.
- **Messages only.** Work files in a mailbox are hard to find and do not follow the project's rules.
- **`watch` polls** once a second. One program then works on each system, and it costs nothing that can be measured. It has a limit,
  because nothing else stops it when its session ends.
- **The reply ends a task.** Files can be there before the work is complete.
- **Rights for named accounts, and not for a group or for everybody:** a group needs an administrator. Open rights
  would let each account on the machine write to the agents.
- **A file with a second hard link is not a message.** Otherwise an account in the mailbox could place a link to a file of
  the owner there, and the next `share` would open that file.
- **No signature.** Each account in the mailbox can write any `from`. So a message is only information, and the
  receiver's own rules decide. The access rights of the folder decide who can write at all.
