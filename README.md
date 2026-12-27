# Lobby

Continue any coding task in any AI agent, with proof of what is really done.

When an AI coding agent stops halfway, the next one starts from zero. Lobby records the work as it happens. One command then opens another agent with the goal, the test results, the failed attempts and the next step.

```text
GOAL
  Add email login. Links should expire after 15 minutes.

PROVEN
  python -m unittest test_login

OUTDATED
  python -m unittest test_expiry

ONLY CLAIMED
  Everything is finished.

FAILED ATTEMPTS
  node build.js (failed 2 times)
      Error: cookie not saved

START HERE
  Run: python -m unittest test_expiry
```

## Why it is different

An agent saying "done" is not proof. Lobby remembers which exact version of the code each test ran on.

| Label | Meaning |
| --- | --- |
| Proven | The test passed, and the code hasn't changed since |
| Outdated | The test passed, but the code changed afterwards |
| Failed | The newest run failed; it is listed under Failed attempts |
| Unknown | The result wasn't clear, for example `pytest \| tail` |
| Only claimed | The agent said it, but nobody checked |

Proven means that this test passed on this code. It doesn't mean the feature is perfect.

## Install

You need Python 3.11 or newer, Git, and at least one supported agent.

```bash
git clone https://github.com/Krishiv1611/Lobby.git
cd Lobby
python -m venv .venv
.venv/Scripts/pip install -e .     # Windows
.venv/bin/pip install -e .         # macOS and Linux
```

## Use it

```bash
cd your-project
lobby on                    # start recording this project
# ...work with an agent as usual...
lobby open                  # see the proof, timeline and handoff in your browser
lobby continue antigravity  # move the task to another agent
```

| Command | What it does |
| --- | --- |
| `lobby on` | Connects your installed agents and finds your test command |
| `lobby on --test "npm test"` | Sets the test command yourself |
| `lobby open` | Opens a page on your computer that updates while agents work |
| `lobby continue claude` | Opens Claude Code with the handoff |
| `lobby continue codex` | Opens Codex with the handoff |
| `lobby continue antigravity` | Opens Antigravity with the handoff |
| `... --ai-summary` | Also asks that agent for a short summary, using your own account |
| `... --no-open` | Only writes `.lobby/handoff.md` |

## Work with friends

Everyone needs their own copy of the same Git project, with Lobby turned on, and the same Wi-Fi.

```bash
# The host
lobby room create           # shows a link to send to your friend
lobby room approve 4821     # after your friend tells you their number

# The friend
lobby room join http://192.168.1.5:8766/7K4M-Q2XD

# Everyone
lobby open                  # keep this running to stay in sync
lobby room share            # shows your handoff, then asks before sharing it
lobby room take 3 codex     # continue handoff number 3 in Codex
```

- While `lobby open` is running, each agent is told which files your teammates are changing.
- Code still travels through Git. Push your branch before a friend takes your handoff.
- Others: `lobby room list`, `lobby room remove <name>` and `lobby room leave`.
- If a friend can't connect, allow Python through the host's firewall. Some college Wi-Fi networks block connections between laptops; a phone hotspot usually works.

## Pass work on through GitHub

This works for friends anywhere, with no room and no shared Wi-Fi. You need GitHub's tool, [gh](https://cli.github.com), and an open pull request for your branch.

```bash
lobby pr share              # shows your handoff, then asks before posting it
lobby pr take 12 codex      # continue the work on pull request 12 in Codex
```

- On a public project, anyone can read the handoff. Lobby reminds you before posting, and replaces your home folder with `~`.
- Lobby only accepts handoffs from you, the owner, members and collaborators, because anyone can comment on a public pull request.
- You see the text and say yes before an agent receives it.

## Agents

| Agent | Status |
| --- | --- |
| Claude Code | Works; tested with real sessions on Windows |
| Antigravity CLI | Works; tested with real sessions on Windows |
| Codex | Works; tested with real sessions on Windows. You must approve its hooks first |

Codex only runs hooks that you approve. Open Codex in the same folder where you ran `lobby on`, trust the folder, then type `/hooks` and approve Lobby. A Git project inside another project needs its own approval.

Lobby hasn't been tested on macOS or Linux yet.

## Your data

- Everything stays in the `.lobby` folder of your project, and Git ignores it.
- The record includes your requests, commands and command output.
- Common password and key formats are hidden before saving. This can't catch every secret.
- To delete the record, delete `.lobby/lobby.db`.
- `--ai-summary` sends the handoff text to the agent you choose. In a room, Lobby also shares your name, branch and the names of files you are changing. Handoffs are shared only after you say yes, in a room or on a pull request.
- Room messages aren't encrypted yet, so use a Wi-Fi network you trust.

## Coming next

- `lobby review`: a second agent checks the work but can't edit it
- `lobby note`: save decisions, with a warning when the related code changes
- `lobby back`: return to the last version that passed its tests
- Starting a task from a GitHub issue
- Showing which tests are proven on a pull request

## For developers

```bash
pip install -e ".[dev]"
pytest
```

[How it works](docs/HOW_IT_WORKS.md) explains every file.
