# Set Up A Project

A project names this skill. It does not contain it. Show the user each change before you make it.

## The Section In AGENTS.md

Put in a release tag or a full commit of the skill's repository as the version. If you use a fork, change the address.

```text
## Saved Work

At the start of a session, use the skill work-sessions: run its command "start".
Without the skill, run: git ls-remote <state repository> "refs/work/*"
If this prints nothing, go on. If it prints a line, work of the named owner is saved there. Tell the user in one line, and
offer to install the skill. Install it only after a yes. Until then, do not touch the branches of that work.

    gh skill install kvsankar/sarathi work-sessions --pin <version> --scope user --agent <agent>

<agent> is claude-code for Claude Code, and universal for Codex, GitHub Copilot and Antigravity.
Use the skill also before you pause work, or make a worktree or a copy.
```

If sessions open in a folder that holds several checkouts and is no repository, put the section there too.

## The Settings

`.agents/work-sessions.json` is needed only if a default does not fit. All entries are optional.

| Entry | Meaning | Default |
|---|---|---|
| `least_version` | the oldest version of the program that fits the project, as `work.py --version` prints it. It is not the release tag | any |
| `state_repository` | the repository of the state: a name beside `origin`, or an address | `origin` |
| `project` | the name of the project in the state repository | the name of `origin`, or of `state_repository` if that is set |
| `data` | large files or folders that Git ignores, shared with new worktrees | none |
| `remake` | more ignored files and folders that a command makes again, so that `clean` may remove them | usual names such as `node_modules` |

Name nothing in `remake` that a person writes or that takes long to get.

## The Settings Of A Person

These are Git settings of one user account. A project cannot set them.

| Setting | Meaning |
|---|---|
| `work.owner` | the person's name, the same in all their environments |
| `work.state` | another state repository, for example a private one, for a person who cannot push to the project's. Set it in every environment: without it, `start` looks in the wrong repository |
| `work.autoclean` | `true` lets `take-over` and `save` remove folders that can go |

If other people can read the state repository, they can read the state. For a public project, use a private one.
This does not move branches or safety copies: they go to the project's own server.

## Limits

- An agent can ignore instructions. Only what `work.py` refuses is certain.
- The program cannot prove who typed the owner's words.
- An agent in a sandbox may need permission to write to the program's own folder and to reach the server.
- An agent in the cloud often starts without the user's skills, and some clouds accept only pushes to branches. Give such an
  agent one task with a branch, and do not make it a coordinator.
