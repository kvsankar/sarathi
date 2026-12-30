# Set Up A Project

A project names this skill. It does not contain it. Show the user each change before you make it.

## The Section In AGENTS.md

Put in a release tag or a full commit of the skill's repository as the version. If you use a fork, change the address.

```text
## Saved Work

At the start of a session, use the skill work-sessions: run its command "start".
Without the skill, run: git ls-remote origin "refs/work/*"
If this prints nothing, go on. If it prints lines, each one is a note about the branch that it names. Tell the user in one
line, and offer to install the skill. Install it only after a yes. Until then, do not touch these branches.
To read one note: git fetch origin refs/work/<branch> && git show FETCH_HEAD:note.md

    gh skill install kvsankar/sarathi work-sessions --pin <version> --scope user --agent <agent>

<agent> is claude-code for Claude Code, and universal for Codex, GitHub Copilot and Antigravity.
Use the skill also before you pause work, or make a worktree or a copy.
Work on several branches: <file> says which ones belong together, their order, and who has each item.
```

Leave out the last line if one branch is always one piece of work. If sessions open in a folder that holds several
checkouts and is no repository, put the section there too, with the checkouts to look at.

## The Settings

`.agents/work-sessions.json` is needed only if a default does not fit. All entries are optional.

| Entry | Meaning | Default |
|---|---|---|
| `least_version` | the oldest version of the program that fits the project, as `work.py --version` prints it. It is not the release tag | any |
| `data` | large files or folders that Git ignores, shared with new worktrees | none |
| `remake` | more ignored files and folders that a command makes again, so that `clean` may remove them | usual names such as `node_modules` |

Name nothing in `remake` that a person writes or that takes long to get.

## The Settings Of A Person

These are Git settings. A project cannot set them.

| Setting | Meaning |
|---|---|
| `user.name`, `user.email` | who the person is. Use the same address for one repository in all accounts and machines |
| `work.autoclean` | `true` lets `take` and `save` remove folders that can go. Set it with `--global` |

Notes show a random name for the place, such as `linux-3f2a`. `work place --name <name>` changes it. Everybody who can read
the repository can read it.

If a person has several addresses in one repository, add a [`.mailmap`](https://git-scm.com/docs/gitmailmap) file to it.

Notes go to the remote `origin`. If it has another address for pushes, such as a fork, they go there.

## Limits

- An agent can ignore instructions. Only what `work.py` refuses is certain.
- The program cannot prove who typed the user's words, or that a Git address is right.
- A server can refuse refs other than branches and tags. Then notes cannot be saved there.
- An agent in a sandbox may need permission to write to the program's own folder and to reach the server.
- An agent in the cloud often starts without the user's skills, and some clouds accept only pushes to branches. Give such an
  agent one task with a branch, and do not let it lead others.
