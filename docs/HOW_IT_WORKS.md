# How Lobby works

Read this before an interview. It explains each file, the main decisions and their limits.

## The idea in 30 seconds

AI coding agents forget everything when they stop. Lobby listens while an agent works and saves what happened in a small database. When you switch agents, Lobby turns that record into a short handoff. It separates what a test proved from what the agent only said.

## What happens, step by step

```text
You work with Claude Code
        |
        |  after each action, Claude Code runs hook.py
        v
hook.py  ->  agents.py turns the message into one common event
        |
        v
storage.py saves the event in .lobby/lobby.db
        |
        |  you run: lobby continue antigravity
        v
handoff.py (LangGraph) reads the events and writes .lobby/handoff.md
        |
        v
Antigravity opens and reads the handoff
```

## The files

| File | What it does |
| --- | --- |
| `cli.py` | Reads the command you type |
| `setup_project.py` | `lobby on`: adds Lobby to each agent's hook settings |
| `hook.py` | The small program each agent runs while it works |
| `agents.py` | Turns three different message formats into one event |
| `secrets_filter.py` | Hides passwords and keys |
| `storage.py` | Saves and reads events with SQLite |
| `code_version.py` | Gives the current code a fingerprint |
| `proof.py` | Decides Proven, Outdated, Failed or Unknown |
| `handoff.py` | The LangGraph workflow that builds the handoff |
| `agent_model.py` | Uses an installed agent as a LangChain model |
| `web.py` | `lobby open`: a small FastAPI server for the page |
| `room_server.py` | The room: joining, approving and shared handoffs |
| `room_client.py` | Talks to the room and finds overlapping files |
| `room_state.py` | The newest view of the room, saved as a file for the hook |
| `room_commands.py` | The `lobby room` commands |
| `pull_request.py` | `lobby pr`: posts and reads handoffs on GitHub |
| `shared_handoff.py` | What rooms and pull requests have in common |
| `static/` | The page: plain HTML, CSS and JavaScript |

A good order for reading the code is `agents.py`, `hook.py`, `proof.py`, then `handoff.py`.

## What is a hook?

A hook is a command that an agent runs at a certain moment, such as after each tool. The agent sends details as JSON through standard input. All three agents support hooks, but each uses different names:

| What happened | Claude Code | Codex | Antigravity |
| --- | --- | --- | --- |
| You sent a request | `UserPromptSubmit` | `UserPromptSubmit` | `PreInvocation` |
| A command ran | `PostToolUse` | `PostToolUse` | `PostToolUse` |
| A command failed | `PostToolUseFailure` | `PostToolUse`, with the exit code in its session file | `PostToolUse` with an exit code |
| The agent finished | `Stop` | `Stop` | `Stop`, with the reply in its transcript |

## How proof works

1. When a test command runs, Lobby reads every project file and calculates one SHA-256 fingerprint.
2. It saves that fingerprint with the test result.
3. During a handoff, it calculates the fingerprint again.
4. If both match, the result is Proven. If they differ, it is Outdated.

`pytest | tail` is Unknown, because the terminal reports whether `tail` worked, not whether the tests passed.

## Where LangGraph and LangChain are used

LangGraph runs the handoff as a series of steps with one shared state:

```text
collect_work -> check_proof -> find_failures --(with --ai-summary)--> summarise -> write_handoff
                                      |                                                ^
                                      +----------------(without it)--------------------+
```

The choice after `find_failures` is a **conditional edge**. Each step receives the state and returns only what it adds.

LangChain is used for the summary. This line connects a prompt, a model and a parser:

```python
chain = SUMMARY_PROMPT | get_agent_model(state["next_agent"]) | StrOutputParser()
```

The model is the agent you already installed, so Lobby needs no API key.

## How the page works

`lobby open` starts a FastAPI server on your computer. It has two addresses: `/` sends the page, and `/api/project` sends the record as JSON. The page asks for that JSON every 4 seconds and redraws only when something changed.

- **Private:** it listens on `127.0.0.1`, so other computers can't reach it. It also refuses requests that arrive through another website's address.
- **Safe text:** the page uses `textContent`, never `innerHTML`, so recorded text can't run as code.

## How rooms work

```text
Friend sends the code  ->  server creates an access key, status "waiting"
Friend tells the host their 4-digit number
Host approves that number  ->  the same key now opens the room
```

- **The code isn't the password.** It only lets someone ask. Each person has a random access key, and the server stores only its SHA-256 hash.
- **Guessing is hard.** A code has 8 characters, lasts one day and stops working after 20 wrong tries.
- **Agents stay fast.** `lobby open` syncs with the room every 4 seconds and saves the result in a file. The hook reads that file and never uses the network.
- **Proof travels safely.** A handoff includes the sender's code fingerprint. If the receiver's code is different, Lobby tells the agent not to trust the Proven label yet.

## How pull request handoffs work

`lobby pr share` posts the handoff as a normal comment by running GitHub's own tool, `gh`. `lobby pr take` reads the comments, finds the newest handoff and saves it for the next agent.

The main danger is a stranger posting a fake handoff that tells your agent to do something harmful. Three rules lower that risk:

1. **Only trusted people:** GitHub says how each author is connected to the project. Lobby accepts only you, the owner, members and collaborators.
2. **Nothing hidden:** the agent receives only text that is visible in the comment.
3. **A person decides:** you read the handoff and say yes first.

## Questions an interviewer may ask

**Why not use LangGraph in the hook?**
The hook runs after every action, so it must start quickly. Saving one row doesn't need a workflow library.

**Do you really need LangGraph here?**
The basic handoff could be plain function calls. LangGraph makes the steps and the optional AI step easy to see. It becomes more useful for `lobby review`, where agents review, fix and test in a loop.

**Why is there a 4-digit number as well as a code?**
The code could leak, for example in a group chat. The number shows the host that the person asking is really their friend.

**What changed after testing with a real agent?**
At first, Lobby warned only when two people had already changed the same file. In a real trial that was too late, so agents now hear what teammates are changing before they start.

**Why use `gh` instead of GitHub's API directly?**
People who use it are already signed in, so Lobby never handles a password or token. The cost is one extra tool to install.

**Why no React?**
There is one page with one source of data. Plain JavaScript is easier to read and needs no build step.

**Why SQLite?**
It needs no server, it is part of Python and it copes with two agents writing at nearly the same time.

**Why not ask the agent to write its own summary?**
An agent that has reached its limit can't answer. It may also say that something works without testing it.

**How do you know which work belongs to one task?**
A session that starts with Lobby's own continue prompt is part of earlier work. Lobby goes back through those sessions until it finds the one where you typed the original request.

**What was the hardest bug?**
Codex's hook sends a command's output but not whether it failed, so a failing script looked the same as a passing one. Guessing from words like "OK" would be unsafe. Codex also writes a session file with the exact exit code for each command ID. Lobby looks up that ID, and if it isn't there, the result stays Unknown.

**What if Lobby crashes?**
The hook catches every error, writes it to `.lobby/errors.log` and exits normally, so the agent continues.

**How did you test it without fake agents?**
The test messages were captured from real Claude Code, Codex and Antigravity sessions. Only personal paths and IDs were replaced. The hook tests also start it as a separate program, as an agent does.

## Known limits

- The hook takes about 0.3 to 0.5 seconds per action on the Windows laptop used for development. Most of that is Python starting up. The goal was 0.1 seconds.
- Lobby reads every project file when a test runs, so very large projects will be slower.
- Codex's session file isn't an official interface. If its format changes, Codex results become Unknown, never falsely Proven.
- Rooms work on one Wi-Fi network and use plain HTTP, so messages aren't encrypted. An online version would need HTTPS.
- Overlap checks compare file names, not lines, and only cover changes that aren't committed yet.
- If two agents work on different tasks in the same folder at the same time, Lobby continues the one that started last.
