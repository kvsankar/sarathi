# Wake A Session, And Give It The Rights

`mail` is the program, as in [SKILL.md](../SKILL.md). Each statement about waking has its source: it was **tested**, or it is
from the **documentation** of the agent.

| Agent | The end of a background command wakes the session | Folder for personal skills |
|---|---|---|
| Claude Code | yes (tested) | `~/.claude/skills/` |
| Antigravity, desktop app | yes (tested) | `~/.gemini/skills/` |
| Antigravity CLI | not tested | `~/.agents/skills/` or `~/.gemini/skills/` (both tested) |
| Gemini CLI | not tested | `~/.gemini/skills/` |
| Codex | no (tested with version 0.166) | `~/.agents/skills/` |

A session that began before the skill was installed may not list it. Then read its `SKILL.md` by path.

**This always works:** the user types "check mail". After a restart of the app it is the only way, because a `watch` does not
survive it.

## Claude Code

- Run `watch` with the Bash tool and `run_in_background: true`. Do not poll its output.
- A mailbox outside the folder of the session needs this folder as an additional directory (`/add-dir` or `--add-dir`).

## Antigravity

- Run `watch` as a background terminal command.
- Open the session with the mailbox inside one of its workspace folders.
- The CLI takes a further folder with `agy --add-dir <mailbox>` (tested).

## Codex

Tested on macOS with version 0.166, if no other version is named.

**To wait for a reply in the same turn** (tested): run `watch` in the foreground. The turn goes on until mail comes.

**To wake a session that waits:**

- **The user types "check mail".**
- **Another program queues the message** (tested with a session that was loaded in the app server of Codex; its next turn
  began within two seconds):

  ```bash
  codex queue --thread <session id> --message "check mail"
  ```

  `echo $CODEX_THREAD_ID` in the session prints its id (tested). The command must run under the same user account, and outside the sandbox
  of Codex: a session in the sandbox `workspace-write` cannot run it for itself (tested). So the user can run this in a terminal:

  ```bash
  mail watch --mailbox <mailbox> --agent <me> --timeout 86400 && codex queue --thread <session id> --message "check mail"
  ```

  It works once. After that, start it again. If no mail comes in the given seconds (here one day), the session also gets the
  words "check mail", and finds nothing.
- **A session that is not open** does not start from `codex queue` alone (tested with version 0.159). The documentation names
  `--resume` for this, which needs a running local daemon of Codex.
- **A session of `codex exec`** goes on with `codex exec resume <session id> "check mail"` (tested).
- **A scheduled task in the chat** can look for mail at an interval of some minutes, if the user wants it. The documentation
  describes this for the ChatGPT desktop app, which must be running.

**Folders that Codex may write:**

- The sandbox `workspace-write` allows the folder of the session. For a mailbox elsewhere, start it with `--add-dir <mailbox>`, or the
  user adds the folder to the configuration (tested):

  ```toml
  [sandbox_workspace_write]
  writable_roots = ["/path/to/mailbox"]
  ```

- `.git` stays closed also in these folders (documentation). So in a repository, `init` may say that it cannot change
  `.git/info/exclude`. Do what the message says.

Source: [commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli),
[sandbox](https://learn.chatgpt.com/docs/agent-approvals-security#protected-paths-in-writable-roots),
[scheduled tasks](https://learn.chatgpt.com/docs/automations).

## Other Agents

If the end of a background command wakes the session, use `watch` as above. If not, look into the inbox at the start of each turn.
