# Lobby

**Your AI agents share one project's context, with evidence of what really works.**

Claude Code stops halfway. You open Codex and type "finish the login". Codex already knows the goal, what was tried, which tests failed and where to start.

You connect your agents once. After that, they pass context to each other by themselves.

## Start

You need Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), and at least one of Claude Code, Codex or Antigravity.

```bash
uv tool install git+https://github.com/Krishiv1611/Lobby.git

cd your-project
lobby on
```

If your terminal can't find `lobby`, run `uv tool update-shell` and open a new terminal.

That's all. Restart any agent that is already open, then use your agents as usual.

**Codex needs one approval in each project:** open it there, trust the folder, type `/hooks` and approve Lobby.

## What your agents do now

- **They know about other work.** With your next message, an agent hears about tasks that other agents worked on, and opens the right one by itself. This also works for an agent that is already open.
- **They hear about each other.** If two agents work at the same time, each one hears with your next message which files the other edited. Edits made through a terminal aren't noticed.
- **They don't trust "done".** Lobby remembers which exact version of the code each test ran on.

| Label | Meaning |
| --- | --- |
| Proven | The test passed, and the code hasn't changed since |
| Outdated | The test passed, but the code changed afterwards |
| Failed | The newest run failed; it is listed under Failed attempts |
| Unknown | The result wasn't clear, for example `pytest \| tail` |
| Only claimed | The agent said it, but nobody checked |

Proven means that this test passed on this code. It doesn't mean the feature is perfect.

## Give each agent a role

```bash
lobby on --role codex=reviewer
```

- **Builder** (the default) writes the code and runs the tests.
- **Reviewer** runs the tests and reports problems. Lobby refuses its edit tools, and the next builder sees the review.

A reviewer can still change files through its terminal, so this stops mistakes, not attacks.

## See everything on one page

```bash
lobby open
```

It shows which agents are connected, their roles, your tasks, and what is proven. You can change roles there too.

## Work with friends (experimental)

Everyone needs the same Wi-Fi and their own copy of the same Git project, with `lobby on`.

```bash
lobby room create                                   # you: shows a link and opens the page
lobby room join http://192.168.1.5:8766/7K4M-Q2XD   # your friend
```

Your friend tells you a 4-digit number. Check it on the page and approve them. After that:

- Each agent hears which files your friends are changing.
- Press **Share this task with the room**, and your friends' agents can continue it.
- Code still travels through Git, so push your branch.

One room belongs to one project, and Lobby refuses copies of other projects. Rooms haven't been tested on two separate laptops yet. If a friend can't connect, allow Python through the host's firewall, or use a phone hotspot.

## More commands

You don't need these every day.

| Command | What it does |
| --- | --- |
| `lobby on --test "npm test"` | Sets your test command, if Lobby didn't find it |
| `lobby continue codex` | Opens an agent on a task straight away |
| `lobby continue codex --task 12 --role reviewer` | Chooses the task and the role |
| `lobby continue codex --ai-summary` | Also asks that agent for a short summary, using your own account |
| `lobby pr share` | Posts a task on your branch's GitHub pull request, after you say yes |
| `lobby pr take 12 codex` | Continues the work on pull request 12 |
| `lobby room share`, `lobby room take 1 codex` | The same for a room, from the terminal |
| `lobby room list`, `approve`, `remove`, `leave` | Manage a room from the terminal |

`lobby pr` needs GitHub's tool, [gh](https://cli.github.com). It accepts handoffs only from you, the owner, members and collaborators, because anyone can comment on a public pull request.

## What has been tested

| | Claude Code | Antigravity | Codex |
| --- | --- | --- | --- |
| Records its work | Yes | Yes | Yes |
| Finds an earlier task by itself | Yes | Yes | Yes |
| Refuses to edit as a Reviewer | Yes | Yes | Yes |
| Is blocked if it tries anyway | Yes | Yes | Not yet |
| Hears about friends' files | Yes | Yes | Not yet |

These were real sessions on Windows. macOS and Linux haven't been tested, and posting a real handoff on a pull request hasn't either.

## Your data

- The record stays in your project's `.lobby` folder, and Git ignores it. It includes your requests, commands and their output.
- Lobby itself sends nothing anywhere unless you share it. In a room, friends also see your name, branch and changed file names.
- **Your agents do send what they read to their own companies.** When Codex reads a task that Claude Code worked on, that text goes to OpenAI. Antigravity sends it to Google, and Claude Code to Anthropic. Only connect agents that you trust with the project.
- Room messages aren't encrypted, so use a Wi-Fi network you trust.
- Common password and key formats are hidden before saving. This can't catch every secret.
- To delete the record, delete `.lobby/lobby.db` and `.lobby/tasks`.
- To turn Lobby off, delete the `.lobby` folder. Then remove the entries containing `lobby/hook.py` from `.claude/settings.local.json`, `.codex/hooks.json` and `.agents/hooks.json`.

## For developers

```bash
git clone https://github.com/Krishiv1611/Lobby.git
cd Lobby
uv venv
uv pip install -e ".[dev]"
uv run pytest
```

[How it works](docs/HOW_IT_WORKS.md) explains every file.
