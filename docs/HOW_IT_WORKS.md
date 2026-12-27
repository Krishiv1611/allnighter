# How Lobby works

Read this before an interview. It explains each file, the main decisions and their limits.

## The idea in 30 seconds

AI coding agents forget everything when they stop, and they don't know about each other. Lobby listens while each agent works and saves what happened in a small database. When you open any agent, Lobby tells it about recent tasks and where to read more. The agent picks the right task by itself. Lobby also separates what a test proved from what an agent only said.

## What happens, step by step

```text
You ask Claude Code to add a login
        |
        |  after each action, Claude Code runs hook.py
        v
agents.py turns the message into one common event  ->  storage.py saves it
        :
        :  later, you open Codex and type "finish the login"
        v
hook.py asks notes.py what other agents did since this agent's last message
        |
        |  tasks.py groups the record into tasks
        |  briefing.py writes .lobby/tasks/12.md
        v
Codex receives: "Task 12: Add a login (Claude Code). Last test: failed.
                 Details: .lobby/tasks/12.md"
        |
        |  Codex decides that your message is about task 12, and opens the file
        v
hook.py sees that, so Codex's work now belongs to task 12 too
```

## The files

A good order for reading the code is the order of this table.

| File | What it does |
| --- | --- |
| `agents.py` | Everything that differs between the three agents |
| `storage.py` | Saves and reads events with SQLite |
| `secrets_filter.py` | Hides passwords and keys |
| `tasks.py` | Groups events into tasks |
| `code_version.py` | Gives the current code a fingerprint |
| `proof.py` | Decides Proven, Outdated, Failed or Unknown |
| `briefing.py` | Writes what an agent needs to know about one task |
| `notes.py` | The short notes that agents receive with a message |
| `hook.py` | The small program each agent runs while it works |
| `settings.py` | Finds the project, its test commands and the agents' roles |
| `setup_project.py` | `lobby on`: adds Lobby to each agent's hook settings |
| `cli.py` | Reads the command you type |
| `handoff.py` | The LangGraph workflow behind `lobby continue` |
| `agent_model.py` | Uses an installed agent as a LangChain model |
| `web.py`, `static/` | `lobby open`: a small FastAPI server and its page |
| `shared_handoff.py` | Sending and receiving work, for rooms and pull requests |
| `team.py` | `lobby team on`, `off` and `take` |
| `github.py` | Asks GitHub who the team is, through `gh` |
| `safe_files.py` | Decides which files may leave the laptop |
| `team_save.py` | Saves half-finished work as a hidden commit, and takes a teammate's |
| `team_sync.py` | Saves in the background, and fetches |
| `team_notes.py` | Tells an agent about its team's work |
| `git_tools.py` | Runs Git quietly |
| `room_server.py` | The room: joining, approving and shared work |
| `room_client.py` | Talks to the room and finds overlapping files |
| `room_state.py` | The newest view of the room, saved as files for the hook |
| `room_commands.py` | The `lobby room` commands |
| `pull_request.py` | `lobby pr`: posts and reads work on GitHub |

## What is a hook?

A hook is a command that an agent runs at a certain moment. The agent sends details as JSON, and the hook can answer with a note. Each agent uses different names:

| What happened | Claude Code | Codex | Antigravity |
| --- | --- | --- | --- |
| You sent a message | `UserPromptSubmit` | `UserPromptSubmit` | `PreInvocation` |
| It wants to edit a file | `PreToolUse` | `PreToolUse` | `PreToolUse` |
| A command ran | `PostToolUse` | `PostToolUse` | `PostToolUse` |
| A command failed | `PostToolUseFailure` | `PostToolUse`, with the exit code in its session file | `PostToolUse` with an exit code |
| It finished | `Stop` | `Stop` | `Stop`, with the reply in its transcript |

## How Lobby finds the right task

- A task starts when you ask an agent for something.
- Another session joins it when its agent opens the task's file, or when Lobby opened it for that task. An agent can stay open and help with several tasks: Lobby splits its session at the message where it moved on. If it has already edited something for your message, opening another task's file is only looking something up.
- A session with no command and no edit was only a question, so it never replaces real work.
- Lobby lists up to three recent tasks and never guesses. The agent has your message, so it is in the best place to choose.
- The manual `lobby continue` asks you if several tasks are open.

## How proof works

1. When a test command runs, Lobby reads every project file and calculates one SHA-256 fingerprint.
2. It saves that fingerprint with the test result.
3. Later, it calculates the fingerprint again.
4. If both match, the result is Proven. If they differ, it is Outdated.

A false Proven is worse than a missed one, so Lobby is strict:

- The test must be the last thing that ran. `pytest | tail` and `pytest && other` are Unknown.
- `pytest --version` isn't a test, and running zero tests proves nothing.
- `uv run pytest`, `.venv/Scripts/pytest` and `python3 -m pytest` all count as `pytest`.

## How roles work

You set a role once with `lobby on --role codex=reviewer`, or on the page. The agent hears its role with your first message. Before a reviewer uses an edit tool, the hook answers "deny". A reviewer's last message is saved as `REVIEW BY Codex`, so the next builder sees it.

## Where LangGraph and LangChain are used

`lobby continue` runs a LangGraph workflow with one shared state:

```text
collect_work -> check_proof -> find_failures --(with --ai-summary)--> summarise -> write_handoff
                                      |                                                ^
                                      +----------------(without it)--------------------+
```

The choice after `find_failures` is a **conditional edge**. Each step receives the state and returns only what it adds. LangChain connects the prompt, the model and the parser for the summary:

```python
chain = SUMMARY_PROMPT | get_agent_model(state["next_agent"]) | StrOutputParser()
```

The model is an agent you already installed, so Lobby needs no API key.

## How team mode works

```text
Krish's agent edits a file
      |  the hook starts a separate program and doesn't wait for it
      v
team_sync.py waits a minute, then saves everything as ONE Git commit
      files   = the folder right now, finished or not
      parent  = the commit Krish is on
      message = the handoff
      |
      v
pushed to refs/lobby/krish/12 in the private repository
      |  Asha's hook fetches with her next message
      v
Her agent hears: krish: "Add a login". Stopped by its usage limit. Get it with: lobby team take krish 12
```

- **Who is in the team?** GitHub's collaborators. GitHub checks each person, so there is no password and no code that could leak.
- **What is a hidden commit?** Git can store a commit without a branch, under any name that starts with `refs/`. A normal clone or pull doesn't show it.
- **Why doesn't my own work change?** Git builds a commit from a list called the index. Lobby gives Git a copy of that list, so your real one stays as it was.
- **Why does it survive a crash?** The saving program is separate from the agent. It keeps running when the agent is killed.
- **How can only one person take a task?** A claim is a push that says "only if this place is still empty". GitHub accepts the first and refuses the second.
- **Why is a separate private repository needed?** Many hackathon projects are public, or become public later. Lobby checks that it is still private before every save.

## How rooms work

```text
Friend sends the code  ->  server creates an access key, status "waiting"
Friend tells the host their 4-digit number
Host approves that number  ->  the same key now opens the room
```

- **The code isn't the password.** It only lets someone ask. Each person has a random access key, and the server stores only its SHA-256 hash.
- **Guessing is hard.** A code has 8 characters, lasts one day and stops working after 20 wrong tries.
- **One room, one project.** Every copy of a Git project has the same first commit, so the room can refuse a different project.
- **Agents stay fast.** The page syncs with the room every 4 seconds and saves files. The hook reads those files and never uses the network.
- **Proof doesn't travel blindly.** If your code is different from your friend's, Lobby tells the agent to treat Proven as Outdated. When you pass the work on, it becomes "Passed for the sender".

## How the page stays safe

- It listens on `127.0.0.1`, so other computers can't reach it. It also refuses requests that arrive through another website's address.
- It uses `textContent`, never `innerHTML`, so recorded text can't run as code.
- Its buttons send a special header that other websites can't add.

## How pull requests stay safe

A stranger could post a fake handoff that tells your agent to do something harmful. Three rules lower that risk:

1. **Only trusted people:** Lobby accepts only you, the owner, members and collaborators.
2. **Nothing hidden:** the agent receives only text that is visible in the comment.
3. **A person decides:** you read it and say yes first.

## Questions an interviewer may ask

**Why not use LangGraph in the hook?**
The hook runs after every action, so it must start quickly. It uses only Python's standard library.

**Do you really need LangGraph here?**
The basic handoff could be plain function calls, and the hook runs the same steps that way. LangGraph makes the optional AI step and the order easy to see and extend.

**Why does the agent choose the task, and not Lobby?**
In testing, a small question like "what does enumerate do?" replaced the real task. Any fixed rule can guess wrong. The agent can read your message, so it chooses better.

**Why not ask the agent to write its own summary?**
An agent that has reached its limit can't answer. It may also say that something works without testing it.

**What was the hardest bug?**
Codex's hook sends a command's output but not whether it failed, so a failing script looked the same as a passing one. Codex also writes a session file with the exact exit code for each command ID. Lobby looks up that ID, and if it isn't there, the result stays Unknown.

**How do you stop recorded text from fooling an agent?**
Notes say they are background, not instructions. A goal is shortened to one line. In a task file, everything recorded is indented, so a claim can't pretend to be a "PROVEN" section. This lowers the risk but doesn't remove it.

**Can the agents' companies see each other's work?**
Yes, in one way. When an agent reads a task file, its own company receives that text, including what another company's agent said. The README tells users this, and they choose which agents to connect.

**Why SQLite?**
It needs no server, it is part of Python and it copes with two agents writing at nearly the same time.

**Why is there a 4-digit number as well as a code?**
The code could leak, for example in a group chat. The number shows the host that the person asking is really their friend.

**Why use `gh` instead of GitHub's API directly?**
People who use it are already signed in, so Lobby never handles a password or token.

**Why no React?**
There is one page with one source of data. Plain JavaScript is easier to read and needs no build step.

**Why GitHub and not your own server?**
The team already has GitHub accounts and trusts it with the code. A server would need sign-in, encryption, backups and money, and I would be responsible for other people's private code.

**What did a real agent teach you about team mode?**
In the first trial, the teammate's agent didn't take the saved work. It wrote everything again, because my note didn't say that the code was missing or that taking it was safe. The tests had all passed. Changing the words fixed it.

**What if Lobby crashes?**
The hook catches every error, writes it to `.lobby/errors.log` and exits normally, so the agent continues.

**How did you test it without fake agents?**
The test messages were captured from real Claude Code, Codex and Antigravity sessions. Only personal paths and IDs were replaced.

**How did you decide what to build?**
Three different AI models reviewed the product and debated it, and a fourth acted as product manager. They found that a test could be called Proven when nothing had run, and that a question could replace a task. Each fix then got a test.

## Known limits

- The hook takes about 0.2 to 0.5 seconds per action on the Windows laptop used for development. Most of that is Python starting up.
- If code changes while a test is running, Lobby doesn't notice.
- Files that Git ignores aren't part of the fingerprint, so changing a setting there doesn't make a test Outdated.
- Lobby reads every project file when a test runs and when it writes a task file. With 3,000 files, a message with news took about 0.9 seconds.
- Codex's session file isn't an official interface. If its format changes, Codex results become Unknown, never falsely Proven.
- A reviewer's terminal can still change files, unless `lobby continue codex --role reviewer` opened it in Codex's read-only mode.
- Team mode can lose about the last minute of work if a laptop closes or goes offline.
- Team mode needs GitHub. Git LFS files and submodules haven't been tested.
- A secret that Lobby doesn't recognise, such as `DB_PASS=...` inside a code file, is sent to the team's private repository.
- Codex's and Antigravity's plans aren't saved yet, only Claude Code's.
- If two agents work in one folder, their code is saved together.
- Rooms work on one Wi-Fi network without encryption. Overlap checks compare file names and only cover uncommitted changes.
- If you move or delete the Python that Lobby was installed with, run `lobby on` again in each project.
