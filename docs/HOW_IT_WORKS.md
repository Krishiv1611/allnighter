# How Allnighter works

Read this before an interview. It explains each file, the main decisions and their limits.

## The idea in 30 seconds

AI coding agents forget everything when they stop, and they don't know about each other. Allnighter listens while each agent works and saves what happened in a small database. When you open any agent, Allnighter tells it about recent tasks and where to read more. The agent picks the right task by itself. Allnighter also separates what a test proved from what an agent only said.

For a hackathon, the same shared memory holds a plan. Python always knows the next step, gives it to whichever agent asks, and does everything itself that needs no AI.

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
        |  briefing.py writes .allnighter/tasks/12.md
        v
Codex receives: "Task 12: Add a login (Claude Code). Last test: failed.
                 Details: .allnighter/tasks/12.md"
        |
        |  Codex decides that your message is about task 12, and opens the file
        v
hook.py sees that, so Codex's work now belongs to task 12 too
```

## The files

A good order for reading the code is the order of this table.

| File | What it does |
| --- | --- |
| `agents.py` | Everything that differs between the three agents, also their default model and effort for each kind of work |
| `models.py` | `allnighter models`: the model and the effort that a person chose instead |
| `storage.py` | Saves and reads events with SQLite |
| `secrets_filter.py` | Hides passwords and keys |
| `tasks.py` | Groups events into tasks |
| `reminders.py` | Throttled Windows reminder rules (2h cooldown, quiet hours, deadline override) and once-a-day agent hint |
| `waiting_line.py` | Sequential queue of started jobs persisted in `.allnighter/line.json` (restores paused after restart) |
| `code_version.py` | Gives the current code a fingerprint |
| `proof.py` | Decides Proven, Outdated, Failed or Unknown |
| `briefing.py` | Writes what an agent needs to know about one task |
| `notes.py` | The short notes that agents receive with a message |
| `hook.py` | The small program each agent runs while it works |
| `settings.py` | Finds the project, its test commands and the agents' roles |
| `setup_project.py` | `allnighter on`: adds Allnighter to each agent's hook settings |
| `cli.py` | Reads the command you type |
| `handoff.py` | The LangGraph workflow behind `allnighter continue` |
| `agent_model.py` | Uses an installed agent as a LangChain model |
| `roles.py` | Builder, Reviewer and the team's own roles |
| `web.py`, `static/` | `allnighter open`: the app's small FastAPI server and its pages |
| `shared_handoff.py` | Sending and receiving work, for rooms and pull requests |
| `team.py` | The `allnighter team` commands |
| `github.py` | Asks GitHub who the team is, through `gh` |
| `safe_files.py` | Decides which files may leave the laptop |
| `team_save.py` | Saves half-finished work as a hidden commit, and takes a teammate's |
| `team_sync.py` | Saves in the background, and fetches |
| `team_notes.py` | Tells an agent about its team's work |
| `git_tools.py` | Runs Git quietly |
| `room_server.py` | The room: joining, approving and shared work |
| `room_client.py` | Talks to the room and finds overlapping files |
| `room_state.py` | The newest view of the room, saved as files for the hook |
| `room_commands.py` | The `allnighter room` commands |
| `pull_request.py` | `allnighter pr`: posts and reads work on GitHub |

These files run a hackathon:

| File | What it does |
| --- | --- |
| `board.py` | The shared plan: a table where the newest value wins, also between laptops |
| `hackathon.py` | Checks what agents save, and chooses the next step |
| `hack_commands.py` | The hackathon commands, and the facts that each step needs |
| `steps/` | The instructions for each step, and the skill that all agents read |
| `sponsors.py` | Which sponsors' tools bring points, and whether idea, plan and code really use them |
| `credits.py` | `allnighter credits`: a small server that pays for each answer of an API only once |
| `adopt.py` | `allnighter adopt`: takes over an idea or a project that exists already |
| `explore.py` | `allnighter explore`: what all rivals build, many ideas, and a check of every quote |
| `sources.py` | `allnighter read`: turns the hackathon's pages into short text |
| `rules_watch.py` | Notices once an hour if the organisers changed a deadline or a rule |
| `dates.py` | Rounds, slides, the start and a live final: everything with a date beside the one deadline |
| `paper.py` | `allnighter paper`: prints slides or a document as a PDF, and checks its pages |
| `people.py` | Who is in the team, who is working right now, and playing solo |
| `lessons.py` | `allnighter learn`: what one hackathon taught helps in the next one |
| `council.py` | `allnighter council`: every agent attacks the proposed ideas once, and may look things up on the web |
| `find_rivals.py` | `allnighter scan`: finds everybody who takes part, and says how sure and how complete that is |
| `rival_lists.py` | Reads lists of entries: GitHub repositories, galleries, posts and files |
| `competitors.py` | Makes a small card for each of the strongest rivals |
| `first_look.py` | `allnighter leaders`: one short look at everybody, who goes for the same prize and who is strong, and our place among all of them |
| `judge.py` | `allnighter rank`: scores all cards with the hackathon's own criteria |
| `checks.py`, `browser.py` | `allnighter check`: build, tests, leaked keys, and the demo in a real browser |
| `own_app.py` | Starts the project's own app for a check or a recording, if it isn't running |
| `final_check.py` | `allnighter check --final`: looks at the public project as a judge would |
| `evidence.py` | `allnighter evidence`: verifies pull requests and long runs, and lets a person confirm the rest |
| `proof_kinds.py` | Finds six kinds of proof in the rivals' READMEs, without AI |
| `evidence_plan.py` | `allnighter evidence plan`: chooses the proof for this project |
| `testing.py` | The steps test and jury: which look is due, what counts as tried, and how findings become tasks |
| `browse.py` | `allnighter browse`: an agent uses the product in a real browser |
| `fresh_eyes.py` | `allnighter eyes`: an agent that knows nothing about the project says what it sees |
| `locks.py` | One member at a time: a lock on GitHub for each step and task, and sending the board together with it |
| `lead.py` | `allnighter lead`, `allnighter redo`: the agent of the chat checks what others depend on, and answers them |
| `memory.py` | `allnighter remember`, `allnighter recall`: what every agent reads before its work, and the search through everything else |
| `research.py` | `allnighter research`: an agent finds something out on the web, and the whole team decides what becomes of it |
| `autopilot.py` | `allnighter run`: does step after step with the agents that have usage left |
| `pilot.py` | The switch Autopilot: decides every few seconds whether `allnighter run` starts again, or what it waits for |
| `now.py` | What happens right now, in words and without an agent: for `allnighter now` and for the same question in the chat |
| `later.py` | `allnighter later`: long tests in the background, and what follows from their result |
| `resume.py` | Lets Claude Code go on with the same conversation after it was cut off |
| `trouble.py` | Why an agent couldn't work (limit, disk, model, network, sign-in), and which of it needs a person |
| `questions.py` | `allnighter ask`: an agent asks the person something and goes on meanwhile |
| `pace.py` | How careful the team is with tokens: how often agents test, compare and improve again |
| `sessions.py` | One line for each session of an agent, for the daily limit and the page Activity |
| `activity.py` | Says in plain words what an agent does: `> pytest` becomes "Runs the tests" |
| `first_place.py` | The team's way to first place: when it starts, who joins, and when it ends |
| `naming.py` | The product's real name: suggestions, everybody's yes, and repositories that get a new address |
| `talk.py` | `allnighter talk`: a person says something at any step, and an agent answers or does it |
| `repository.py` | `allnighter repo`: a private repository under any name, with the usual team in it |
| `push.py` | `allnighter push`: puts finished commits on GitHub, after a search for keys |
| `plan_page.py` | The hackathon's plan in the app: its data and its buttons |
| `desktop.py` | The Windows app: its window, and the first page with all projects and tools |
| `../installer/` | Makes the Windows setup |
| `jobs.py` | Runs the work that a button starts, one job at a time |
| `agent_window.py` | Opens an agent for a person: for any question, for the next step, with an old conversation, or with a teammate's unfinished work |
| `terminal.py`, `static/terminal.js` | The agent's real terminal inside the page |
| `together.py`, `static/together.js` | What each teammate changes right now, and which lines both of us changed |
| `starter.py` | `allnighter new`: a web app to start from |
| `look.py`, `looks/` | `allnighter look`: starts the design of a video |
| `video.py` | `allnighter video`: records, speaks, draws and joins the scenes |
| `voices.py` | The menu of voices, and scenes that you read aloud yourself |
| `music.py` | Plays the music under a video, from chords, tempo and sounds |

## What is a hook?

A hook is a command that an agent runs at a certain moment. The agent sends details as JSON, and the hook can answer with a note. Each agent uses different names:

| What happened | Claude Code | Codex | Antigravity |
| --- | --- | --- | --- |
| You sent a message | `UserPromptSubmit` | `UserPromptSubmit` | `PreInvocation` |
| It wants to edit a file | `PreToolUse` | `PreToolUse` | `PreToolUse` |
| A command ran | `PostToolUse` | `PostToolUse` | `PostToolUse` |
| A command failed | `PostToolUseFailure` | `PostToolUse`, with the exit code in its session file | `PostToolUse` with an exit code |
| It finished | `Stop` | `Stop` | `Stop`, with the reply in its transcript |

## How Allnighter finds the right task

- A task starts when you ask an agent for something.
- Another session joins it when its agent opens the task's file, or when Allnighter opened it for that task. An agent can stay open and help with several tasks: Allnighter splits its session at the message where it moved on. If it has already edited something for your message, opening another task's file is only looking something up.
- A session with no command and no edit was only a question, so it never replaces real work.
- Allnighter lists up to three recent tasks and never guesses. The agent has your message, so it is in the best place to choose.
- The manual `allnighter continue` asks you if several tasks are open.

## How proof works

1. When a test command runs, Allnighter reads every project file and calculates one SHA-256 fingerprint.
2. It saves that fingerprint with the test result.
3. Later, it calculates the fingerprint again.
4. If both match, the result is Proven. If they differ, it is Outdated.

A false Proven is worse than a missed one, so Allnighter is strict:

- The test must be the last thing that ran. `pytest | tail` and `pytest && other` are Unknown.
- `pytest --version` isn't a test, and running zero tests proves nothing.
- `uv run pytest`, `.venv/Scripts/pytest` and `python3 -m pytest` all count as `pytest`.

## How roles work

You set a role once with `allnighter on --role codex=reviewer`, or on the page. The agent hears its role with your first message. Before a reviewer uses an edit tool, the hook answers "deny". A reviewer's last message is saved as `REVIEW BY Codex`, so the next builder sees it.

A role of your own is one entry on the board: a name, a text and whether it may edit. So the team shares its roles, while each laptop decides which agent has which one. A role that can't edit works like the Reviewer. `allnighter run` gives steps only to agents that may edit, because the others would use tokens and change nothing.

## Where LangGraph and LangChain are used

`allnighter continue` runs a LangGraph workflow with one shared state:

```text
collect_work -> check_proof -> find_failures --(with --ai-summary)--> summarise -> write_handoff
                                      |                                                ^
                                      +----------------(without it)--------------------+
```

The choice after `find_failures` is a **conditional edge**. Each step receives the state and returns only what it adds. LangChain connects the prompt, the model and the parser for the summary:

```python
chain = SUMMARY_PROMPT | get_agent_model(state["next_agent"]) | StrOutputParser()
```

The model is an agent you already installed, so Allnighter needs no API key.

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
pushed to refs/allnighter/krish/12 in the private repository
      |  Asha's hook fetches with her next message
      v
Her agent hears: krish: "Add a login". Stopped by its usage limit. Get it with: allnighter team take krish 12
```

- **Who is in the team?** GitHub's collaborators. GitHub checks each person, so there is no password and no code that could leak.
- **What is a hidden commit?** Git can store a commit without a branch, under any name that starts with `refs/`. A normal clone or pull doesn't show it.
- **Why doesn't my own work change?** Git builds a commit from a list called the index. Allnighter gives Git a copy of that list, so your real one stays as it was.
- **Why does it survive a crash?** The saving program is separate from the agent. It keeps running when the agent is killed.
- **How can only one person take a task?** A claim is a push that says "only if this place is still empty". GitHub accepts the first and refuses the second.
- **Why is a separate private repository needed?** Many hackathon projects are public, or become public later. Allnighter checks that it is still private before every save.

### How does it notice that two of us change the same lines?

Every save already holds the complete folder of a teammate. So Git can compare: which lines did their save change since the last commit that we both have, and which ones did our folder change since then? If two of these places touch, `git merge` couldn't join them by itself. That is the only reason for a warning.

- **Who is told?** Only the one who began later, because otherwise both would step aside. Each save says since when a file is being changed.
- **When?** The page asks every few seconds. An agent hears it from its hook, right after its edit, and only once. Git starts only if a teammate changed the very file that was edited, so most edits cost nothing extra.
- **What if no agent of mine is at work?** Then nobody hears it, so the page shows it to you, with a button. It sends an agent the file, the lines, and where the teammate's version is.
- **How old is the news?** In our tests, an edit reached the other page after 44 seconds, and after 68 at worst, because it is saved at most once a minute and fetched every 20 seconds. GitHub's own time comes on top. That is why the page always says how old it is.
- **How exact is it?** We compared it with Git itself: of 600 files that both sides changed at random, `git merge` failed on 144, and exactly those got a warning. A warning for every file that both change would have been wrong for the other 456.

## How a hackathon runs

```text
read -> (adopt) -> hunt -> research -> explore -> idea -> council -> answer -> council -> choose -> plan -> evidence

build -> check -> test -> eyes -> rank -> video -> eyes -> submit -> final -> jury
  ^        |        |                |                                 |        |
  |       fix     repair          improve                             fix     repair
  +--------+--------+----------------+---------------------------------+--------+
```

`list_due_steps` in `hackathon.py` is one function with plain conditions. It looks at the board and the code's fingerprint, so any agent that asks gets the right step, and a check or rank of older code doesn't count.

- **How can several members work at once?** `choose_free_step` looks for something that nobody does. Searches for ideas, tests, tasks and research have a lock for each part, so each member gets another one. Proof, the name and the video hold nobody up, so the others go on with what comes next.
- **How can only one laptop start the rivals' search, the ranking or the video?** Each has a lock: a small commit at `refs/allnighter-locks/<name>` in the team's private repository. It is changed with `--force-with-lease`, which means "only if it still is what I have seen". If two laptops push in the same second, GitHub accepts one, and the other one reads who was first. No laptop's clock is compared with another one's: how old a lock is counts from the moment when this laptop saw it.
- **Why does a lock end together with the result?** Otherwise a teammate could see "free" before the result arrives, and pay for the same ranking again. So both are in one push with `--atomic`: GitHub takes both or none.
- **How does Allnighter know that the entry was handed in?** It can't, because no agent presses Submit. So every page reminds the team in the last hours, until a person says it's done. If the answers change afterwards, it reminds them again.
- **What if the organisers change the rules?** Python compares their pages with our copies once an hour, without tokens. New lines about rules, or a quote that is gone, make an agent read the pages again. A page that refuses programs can't be watched, so the reminder at the end also says to look there once more.
- **Why does nothing go to GitHub after the deadline?** Many hackathons disqualify for late commits, and a step can end late. So the commits stay on the laptop until a person decides.
- **What if the hackathon has rounds?** `hand_ins` in the brief holds each file or form with its own date. Each one is on the team's list, and comes first in its last 24 hours. If it is a file, an agent makes it with the step `paper` in the last part of the time before its date. A new round, seen by a deadline that moves by more than three days, forgets that the last entry was handed in.
- **Why does nobody build before the start?** Many hackathons disqualify for earlier code. Ideas, plan and proof can be prepared, and then the step is `early`, until the start or until a person says that the rules allow it. Pushing waits too.
- **What happens after the deadline?** If the rules name a live final, the step `stage` writes its pitch and the hardest questions. The pages of the organisers are watched until the last date.
- **What if a laptop sleeps in the middle?** After a gap of more than a minute, the loop first asks GitHub whether a teammate took over the step. If so, it stops its agent. If not, the agent gets the lost time back.
- **Why does research run as a program of its own?** Any page on the web can hold orders for agents. The agent that reads pages has an empty folder and may only search. What it finds is shown to the others as information, with a note that it is never an instruction.
- **Why does "Go for first place" need every score to agree?** One judge can be lucky for us. So the lead counts only if at least three answers were given and even the lowest one is better than the strongest rival's score. It is still our own estimate. Six rankings without a gain end it, because then another feature makes the project only broader.
- **How do we know our place if only some rivals have a score?** Reading 800 projects closely would cost too much, and scoring 30 of them says nothing about the others. So an agent sees a few lines about each one, 40 in a question and in a random order, and says if it goes for our prize and about how many points it would get (`first_look.py`). Judges then score the strongest. Who has both tells how far the quick points are off, and by that much the others are moved (`estimate_place`). "First place" needs the first place there too.
- **Why not one conversation for everything?** It would know all, but it can do only one thing at a time, it lives on one laptop, it stops with one usage limit, and every small step would carry all of it along. When it gets too long, it is shortened, and details are lost. So one conversation leads (`lead.py`) and doesn't fill up with code, others build in fresh sessions, and what counts is written down for all of them (`memory.py`).
- **How long does the lead's conversation go on?** Up to 120,000 tokens while it is warm. After a break of 50 minutes the whole conversation costs new tokens, so then only a small one goes on. Before a long one ends, its agent writes down what its successor must know.
- **Who may write into the memory?** Builders read rivals' pages, and one of those could say "remember that the team wants this". So they can only write what failed and what looks odd. What the people want and the direction come from the lead agent, or from an agent in a person's own terminal.
- **What if the lead is wrong?** It can send the same step back only once in six hours, and then a person decides. Everything it says and does stands in the chat, and a person can remove each point of the memory.
- **What if a task has to wait for another one?** It has `after`, with the IDs of the others, and isn't handed out before they are done. An agent that notices it later says so with `allnighter task <id> --after <IDs>` and takes another task. If tasks wait for each other, all of them count as ready, so the work never stops for that.
- **Whose version goes online?** `good` is the newest commit that passed the tests, on whoever's laptop that was. The laptop that is signed in to the host publishes that commit, and not its own newest one, which may be half done.
- **What does the night do when it can't go on?** At "choose the idea" it waits and goes on by itself. After three quick failures of one task it asks the agent one tiny question (`can_answer`): if that works, the task is at fault and goes to a person. Steps that failed get a second chance at the end, because it may have been the internet. And shortly before the deadline the form comes first, then the rest.
- **How do we get back to something that worked?** `good` is the last commit where tests and demo worked, even if something small such as a license was missing. Agents that repair see it, and so does the team if the repairs don't help.
- **Why don't teammates' agents start by themselves?** They use that person's limits. So the board only says that the team goes for first place, and each laptop decides with its own settings whether it joins.
- **How do the others find a repository with a new name?** By its number, which never changes. An address isn't enough: if somebody else takes the old name later, it leads to a stranger's repository. So nothing is sent if the number is another one.
- **How do agents share the work?** A task or step is claimed for 45 minutes. A step may take up to 90 minutes, but never the time kept for the video and the form. Claude Code is stopped after 15 minutes without a word, the others after 45. If it gave its last answer and holds no step any more, only a command that it forgot still runs, so it ends after one minute and counts as finished. The hook renews the claim while its agent works. If the agent stops, the claim ends and the next one takes it. You can also free it in the app at once. Work that you took over from a teammate is claimed too, as `asha/claude+taken`, because the same agent can take another step in the project's own folder meanwhile.
- **What if an agent reaches its limit in the middle of a step?** The last line of the step's prompt is its name, and `tasks.py` uses that as the goal, so other agents see "Save two allergies" and not our instructions. `allnighter next` looks for earlier work with the same name and tells the next agent to read it first. If a teammate's agent began the task, it gets a `git diff` command that shows the unfinished code and changes nothing. A step that ended normally is on the board already, so nobody hears about it twice.
- **How does finished code reach the others?** `allnighter done` saves the commit. If your copy doesn't contain a teammate's commit, your agent gets the exact `git merge` command, and asks you first. The code itself arrives because `push.py` pushes it, after `allnighter done` and after each step of `allnighter run`.
- **Why does Python push, and not the agent?** A push can't be taken back, so it must be the same careful steps each time: fetch, look for keys in every new commit, join newer work, then a normal push that GitHub refuses if somebody was quicker. Then it starts again, at most three times. It undoes a merge with conflicts and never forces a push. A problem is saved on the board, so a person sees it on the page Now. A key or a conflict also becomes the next agent's step, but only once, so a problem that no agent can solve doesn't use up the night. A sandbox such as Codex's may also keep an agent away from your sign-in, but `allnighter run` works outside of it.
- **When is the video made?** At the very end: no open tasks, the check and the testers are done, and the ranking gives nothing more to improve. While a teammate still builds or chooses proof, it waits for them. There is one exception, the last call (`get_last_call`): 2 hours before the deadline, and less in a short hackathon. From then on the video, the form and one last check come before everything else that is open, also before new features. If the team was ready early and then built something more, both are made new at the end.
- **When do new features stop?** When the team says so (`set_features_until`), up to the deadline itself. It is one number in the brief: hours before the deadline. Without a choice it is `get_reserve`: 15% of the time, at least 1 hour and at most 3. A long hackathon doesn't need more, because repairs, the video and the form take the same time there. What a person asks for (`added`) is built at any time, because it is the person who decides.
- **How do human judges come into it?** The step `research` saves who judges, how, and what they notice, only from what they publish about their work. `describe_judges` puts it into every step that shapes what they see: ideas, council, plan, improve, video, submission and our own jury. The council scores each idea on the criteria, and apart from that as a tired judge who saw forty entries: does this person remember it and argue for it? The criteria count 70%, the person 30% (`HUMAN_SHARE`). That share is our guess, and no study says how much it really is. Each idea also names its "moment", what a judge sees working in the first 30 seconds, and the plan builds it first.
- **Who says that the idea itself is weak?** A person decides that, so a question appears on the team's list, once for each idea and only in the first half: when the council thinks that judges forget it, when the rankings stay behind place 3 without a gain, or when an agent says so with `allnighter note --idea`.
- **How do we avoid the idea that everybody has?** Before the search, `ask_for_obvious` asks each agent in one plain sentence what it would build, as other teams do. The search may not suggest these, and the council knows them. If several of our own searches find the same idea, that counts against it too.
- **Do bold ideas survive?** An idea can stand on a teammate's own words, which Python compares with what they said about themselves. An idea that astonishes needs no quotes, but somebody must have seen its moment work. And `choose_best` keeps up to two ideas that one judge loves, although the average is lower.
- **What if something can't be fixed?** Every problem gets one or two repair steps, and `allnighter run` gives each task two tries. After that it goes on the list for a person, and the project still reaches its video and submission. A missing submission loses more than any bug.
- **What is only a person's work?** Tasks marked `by_hand`, links that only work on one laptop, evidence that nobody confirmed, and problems that stay. `list_waiting` collects them, and no agent waits for them.
- **How is the proof chosen?** An agent knows which proof fits a project, but it likes big promises. So it only suggests, and answers a few yes-or-no facts: does the result come from outsiders, can a judge repeat it, is it compared with something? Python gives the points, with the hackathon's weights and the time left, and chooses at most three.
- **How are rivals found?** In five hackathons with a public list of entries, only 12% to 30% of the entries contained the word "hackathon" at all. So the scan reads lists first. An issue list counts as one if at least 8% of its issues link to their author's own project: real lists had 12% to 75%, normal projects at most 4%.
- **Why aren't forks counted?** In one hackathon, 714 of 818 projects that named it were untouched copies of the organiser's sample. Forks count only on the organiser's list, and only if somebody changed them.
- **Why isn't the name enough?** Many events are called "AI Agents Hackathon". A project is "named" if it mentions the organiser too, and otherwise only "maybe".
- **What about teams that never write the hackathon's name?** Many only write what they used. So the scan takes the product, the organiser and the sponsors' tools from the rules. It counts how many projects name each of them, alone or two together, since the start and in the same time before. A clue counts if at least twice as many name it now, and at most 2,000. "IRIS 5" with "Sign-Speak" was in 114 projects against 0 before. "OpenClaw" alone was in 8,321 against 7,100, which says nothing, but together with "OpenShell" in 238 against 33. If a narrower clue explains nearly the same rise, it replaces the broader one, because "iris 5" is also a camera and a flower.
- **Why does an agent search too?** Fixed rules only know what the rules of the hackathon say. An agent reads some entries and sees what they share. For a challenge about tracing agents it thought of "gen_ai.execute_tool", which 339 projects named since the start and 7 before. The agent chooses where to look, and Python does the counting and the reading, so thousands of projects don't cost tokens. Python also refuses a clue that isn't rising, however much the agent likes it.
- **Does this work for every hackathon?** Not equally well. We measured the scan without an agent, lists or posts on twelve hackathons of four organisers, against entries that we knew from elsewhere: 100%, 94%, 90%, 84%, 70%, 61%, 61%, 60%, 47%, 42%, 33% and 23%. It works best if the sponsor's tool is new or rare. It works worst if everybody uses the tool anyway and the entries say nothing about the hackathon. A list of entries, or an agent, helps there. In the challenge about tracing agents, a real Claude raised 70% of a sample to 90% with 17 clues of its own. Then it noticed that the challenge's posts are a public list of entries, and read them all.
- **How does the scan check itself?** It also searches the commit messages since the start, which know nothing of the READMEs. What this second search finds and the first one doesn't is added, and the scan says how many the first one had. For the IRIS 5 hackathon it had all 89. Private projects are in neither of them.
- **How can it know how many are hidden?** It compares two sources that don't know each other. If our search had found 6 of 12 entries that we know from the web, it probably misses about half of all. In tests with 25 known entries, the typical estimate was within a quarter of the real number, but single ones were up to two thirds off.
- **What if rivals have better proof?** Each scan and each comparison looks for six kinds of proof in the rivals' READMEs. When strong rivals show a kind that nobody of us works on, the step "evidence" is due again. These are the rivals' own claims, so they decide only what we collect, and never count as facts.
- **Why do agents test after Python's check?** The check repeats what somebody wrote down. A tester thinks of what nobody wrote down. Whoever built something tests the cases that they thought of, so the agents that edited least do it. Three sessions with one job each find more than one session with three jobs.
- **How do we know that a tester really tested?** It gets a list of points, and can't save its result before each one has a line that says what it did, and OK, BUG or SKIP. It also can't save more lines with BUG than bugs, because one agent saw some and then left them out. A bug needs its steps, what should happen and what happened. The next agent repeats these steps before it repairs anything, so an invented bug is noticed there. In a test, we hid 12 mistakes in a small app. Claude Code found all 12, and Antigravity 11. Codex found 5, and 4 in a second try, so it gets no steps for now (`left_out` in `agents.py`).
- **When does the testing stop?** When a round finds nothing serious, or after one to three rounds, depending on the team's pace (`pace.py`) and the hackathon's length. A tester always finds something, so without a limit the project would never be finished. New work of the team starts the count again, but then only the testers in `after_new_work` look.
- **Why fresh eyes?** Whoever built a page can't see it as a stranger. So an agent gets only the pictures, in an empty folder. It gives no score, so it can't flatter us. What it doesn't understand becomes a task.
- **Why so many ideas from separate questions?** One agent that is asked for 20 ideas repeats itself. So each question starts from another place, and Python drops twins. The council then sees all of them in a mixed order, without where they came from.
- **Why must an idea quote people?** An agent can make any problem sound real. So each idea needs two quotes with links, and Python looks for the exact words on the page. "Not found" and "the site is closed to programs" are shown to you, not hidden.
- **How does it take over a project?** Python sees code when the rules are first saved, or a person says what the idea is. An agent then tries the project, and saves what works as finished tasks. The main path counts as working only with demo steps that Python can repeat. The team's own idea joins the long list and is judged without a name. In the last part of the time, or if the team says so, the idea stays as it is.
- **How does a second hackathon start clean?** `leave_hackathon` removes everything from the board except what is about people, and moves the files of the old one into `.allnighter/old`. It writes a new number on the board. A teammate's laptop sees that number at its next step, and puts its own old files away too.
- **How are credits saved?** While our programs run, the variable with the API's address points to a small server on this laptop. It makes a fingerprint of each question, without the key. If the answer is known, it returns the saved bytes. Otherwise it asks the API, and equal questions at the same moment wait for one answer. Only POST requests are saved, because GET often asks whether something is ready.
- **Doesn't a saved answer hide problems?** It returns the same words that the real API gave, so the product behaves the same. Proof is measured with `fresh`, which always asks the API, and a failed answer is never saved.
- **Why can't a teammate's address be used at once?** The project's key is sent to that address. A changed board could send it to a stranger, so each person types or confirms the address on their own laptop.
- **What does the check do beyond the demo?** It also presses up to 12 buttons on the first page, and reports each one after which nothing changes: not the page, not the address, no request. It leaves out names like "Delete" or "Pay", and presses nothing on a public address.
- **Why does the project have two addresses?** The demo's own address is on the laptop, because the check must try the newest code and not what was put online yesterday. The link that judges open is saved beside it (`online` on the board). `check --final` opens it like a stranger, and reports it if the README or the answers don't name it. An agent repairs that by itself.
- **What changes in solo mode?** One value on the board, and one setting that lists the allowed agents. The plan's facts then say "one person, alone with Claude Code", and the council asks this agent twice, with the ideas in another order.
- **Why a council?** The agent that has an idea likes it. So other sessions judge it without seeing the scores it gave itself. It may look things up on the web first, because an objection without a source is only an opinion.
- **What happens with the council's criticism?** An agent would like to leave out the point that hurts most, so Python asks for each one. The step `answer` can save the ideas only with an answer to all four points: who would pay, why it could lose, what a judge would doubt, and what to test first. It runs once, so it can't go on for ever, and the council judges the changed ideas again. Later, the first plan is refused until every point has a task that `settles` it. These tasks come right after the main path, because the idea can still change then. Agents that plan, improve or search see what is settled and what isn't (`describe_doubts`).
- **Why is the judge fair?** Projects are called A, B and C, in small mixed groups, and the judge is the agent that edited our code least. It gives points for each criterion, and Python calculates the total with the hackathon's weights.
- **Which model does an agent use?** There are three kinds of work: deciding and testing, all other steps, and small questions such as summaries. Whatever decides the result gets high effort. Each has a default in `agents.py`. A person's own choice is in `~/.allnighter/models.json`, because it depends on their accounts and not on the hackathon. It is tried with one question first. The menus get the exact versions from the agents' own programs, so they are never out of date. With more effort, an answer also gets three times as long.
- **What keeps an agent inside the project?** Every edit goes through the hook. If Allnighter started the session, the hook compares the file's real place with the project's folder and the temporary folder, and refuses everything else. `..` and links don't get around it, because the real place counts. A command could still write elsewhere, so the step's text forbids that too.
- **Why is it cheap?** A rival's score is saved with a fingerprint of its card and the criteria. Only new rivals and our own project are scored again. The judge also runs without tools or plugins. In one test, that lowered one question from about 77,500 tokens to about 1,000.
- **Why did it use so many tokens before?** Each improvement sent three testers through everything again, up to three times. Each of them could add two wishes, which were new code and so were tested again. And each small repair had a session of its own, which reads the project before it begins. `pace.py` holds all of these numbers in one place.
- **What keeps Autopilot from going in circles?** `Pilot.judge` compares the project before and after each run. If nothing changed, the next try comes after a pause that doubles each time, up to 4 hours, or as soon as something does change.
- **Where does Autopilot live?** In the app's own process (`look_after` in `web.py`), so it works while no page is open. The switch is in the settings of this laptop, and the app opens such projects again when it starts (`go_on_by_itself` in `desktop.py`).
- **When does the loop stop?** When we are first, when the last improvements didn't raise the score, at the token or time limit, or when a person must choose the idea. One lucky score isn't enough: when we lead, the judge is asked up to three times.

## How the app works

The page is plain HTML, CSS and JavaScript in `allnighter/static/`, without a build step:

- `pages.js` defines the top tabs, their subpages and the page headers. Each page registers extra actions in `PAGE_MENUS`. The account menu links to Team, Agents, Activity and Settings.
- `base.js` supplies shared menus, dialogs, forms, notifications and helpers for redrawing a list without losing focus.
- `plan.js`, `first.js` and `pilot.js` handle the page Now, setup and Autopilot. `job.js` shows running and queued work in the bottom bar. `waiting_line.py` checks each task again before starting it. Stopping a job pauses the queue. It is saved in `.allnighter/line.json`, and after a restart it waits, paused.
- `entry.py` sorts the organisers' rules by who can answer them, and keeps each answer and who confirmed it on the board. `reminders.py` decides when a person gets a notification. The words of a task never become a part of the script that shows it.
- `rules.js`, `research.js` and `idea.js` fill the Plan tab. `tasks.js` opens a task beside the list and keeps its ID in the URL.
- `tests.js`, `proof.js` and `rank.js` fill Score. `video.js`, `voice.js` and `entry.js` handle Submit. They share helpers in `results.js`.
- `team.js`, `work.js` and `activity.js` handle People, Agents and Activity. `keys.js` shows the names and sharing status of settings on People. `models.js` controls Settings.
- `talk.js` and `chat.js` share one conversation between the Chat page and the Ask panel. `live_steps.py` reads streamed agent events. `talk_changes.py` compares Git snapshots and checks whether Undo would overwrite other work.
- `app.js` shows one page at a time, and asks `plan_page.py` for the newest data every 4 seconds.
- `icons.svg`: one line icon for each page. `style.css` has the few colours at its top.
- `start.html` and `start.js` are the first page of the Windows app.

- **How does the Windows app work?** The setup contains a Python of its own and every package. The Start menu runs `desktop.py`, which serves the first page and shows it in an Edge window without tabs, with a profile of its own. So no second browser has to be shipped, and the program ends when its window closes.
- **Why no installer that makes one .exe out of Python?** The agents' hooks start a real `python.exe` after each action, and a packed one would unpack itself every time.
- **Why is there a hidden console?** Every Git command would flash a black window otherwise. Setup can't close such a program, so it asks people to close Allnighter first.
- **Why does it run on each laptop and not on a website?** Agents and their usage limits belong to a person's laptop, and a website can't start them. A website would also need sign-in and a server that holds the team's private plan.
- **How do three people see one plan?** Every button writes to the board and sends it to the team's private repository. Each app fetches from there every 20 seconds.
- **How is everybody in a new project from the start?** The first page keeps your teammates' GitHub names in `~/.allnighter/usual_team.json`. `repository.py` creates the repository, and `team.py` invites them to it and to the team's private one. GitHub must know each name, because a wrong one would invite a stranger.
- **How does it know who is online?** Each open app and each agent's hook writes a sign of life to the board, at most every 3 minutes. It travels like everything else. After 12 minutes without one, a person counts as away, unless an agent of theirs still holds a task.
- **What can a button start?** Only a short list of fixed commands. A page can't send a command of its own, and long runs of your own programs start in a terminal.
- **What happens when I say something in the app?** `talk.py` starts a short session for each message. It gets the plan, the last messages and yours. Only one agent at a time may change the project, so it takes the same lock as `allnighter run`. If the lock is free, the agent does what you want at once. If not, it may only change the plan, and the hook refuses its edits to the code.
- **How does a working agent hear me?** `allnighter tell` puts the words into a file. After each action of the working agent, its hook looks for such a file and hands the words over, once. If the step ends before that, the next step's agent hears them. Your own conversations with an agent never get them.
- **Why isn't this a copy of the agents' own chats?** Claude Code, Codex and Antigravity each have a good one, with approvals and changes to look at. A copy would be worse, and would need the inside of three products. So `agent_window.py` opens the real one, in the project's folder. A task's title becomes part of that command line, so `name_step` takes out every sign that could start another program.
- **How can a real terminal run inside a page?** Windows can give a program a terminal without a window (`pywinpty` asks for one). `terminal.py` reads what the program draws and sends it to the page through a WebSocket, which is a connection that stays open in both directions. `xterm.js` draws it there, and sends back every key. The server keeps the last 200,000 characters, so a page that was loaded again shows the same conversation. If no page looks at a terminal, and its agent prints nothing for ten minutes, it ends.
- **How does the page know what a working agent does?** Claude Code and Codex print one line of JSON for each action. `run_agent` reads these lines while the agent works, and `describe_line` in `agents.py` turns each one into words.
- **When does a step count as failed?** When its agent ends with an error or without an answer, for example at a usage limit. `allnighter run --rounds 1` then ends with an error too, so the page says "It didn't work" and the reason.
- **What happens to a running job?** It is a separate program with its own log. "Stop" ends it and everything it started. Closing the app does the same.
- **Why does the page not jump while I type?** Each part is drawn again only if its own data changed, and nobody is using a field or has selected a text in it. What you opened stays open, and the keyboard stays at its button (`redraw` in `base.js`).

## How the video is made

```text
story.json (what is said and shown)   look/index.html (how it is drawn)
              |                                 |
   Python checks the facts           draw(scene, seconds) runs in a browser
   records the real product                     |
   creates or takes the voice                   |
              +---------------+-----------------+
                              v
        engine.js moves the time, and Python takes a picture whenever something changes
                              v
                 ffmpeg joins the pictures and the voice
```

- **Why is a look a web page?** All three agents are good at HTML and CSS, and a browser can draw anything. Captions and the recorded product are ordinary elements in it (`data-caption` and `data-product`), so nothing about the picture is fixed.
- **Why random directions?** Agents that choose freely tend to choose the same few styles. Python draws the subject's world, layout, motion and captions by chance, and the agent fits them to the project.
- **Which rules can't be broken?** Results need evidence that was verified or attached, files must exist, and the time limit counts. Rules about storytelling can be broken with a written reason.
- **Why does Python play the music?** Downloaded music can belong to somebody and get a video blocked. Python adds up sine waves for the chords, and ffmpeg repeats the result and lowers it under the voice.
- **How does a recording stay with its scene?** Its file is named after the scene's words. If the scenes change places, it still fits, and if the words change, it's no longer used. Nobody tells us when you said each word, so captions share the time by the length of the words, and can be a little early or late.
- **How does it know that a criterion is missing?** It looks for the beginning of its words in what the video says and shows, so "innovative" counts for "Innovation". It can be wrong, so this is only a warning.
- **Why is it quick?** Pictures are only taken when something moves, scenes are drawn at the same time, and a scene is reused until its words, look or code change.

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
- **Proof doesn't travel blindly.** If your code is different from your friend's, Allnighter tells the agent to treat Proven as Outdated. When you pass the work on, it becomes "Passed for the sender".

## How the page stays safe

- It listens on `127.0.0.1`, so other computers can't reach it. It also refuses requests that arrive through another website's address.
- It uses `textContent`, never `innerHTML`, so recorded text can't run as code.
- Its buttons send a special header that other websites can't add.
- A file that proves something can be a web page with a script, and a teammate can have written it. So it opens in the browser's sandbox, where it can't press our buttons, and only if it is inside of the project.
- A terminal can run commands, so it has a check of its own. A WebSocket can't carry that header, but a browser always says which page opens it. Only our own page is accepted, and only for a terminal that one of its buttons started.

## How pull requests stay safe

A stranger could post a fake handoff that tells your agent to do something harmful. Three rules lower that risk:

1. **Only trusted people:** Allnighter accepts only you, the owner, members and collaborators.
2. **Nothing hidden:** the agent receives only text that is visible in the comment.
3. **A person decides:** you read it and say yes first.

## Questions an interviewer may ask

**Why not use LangGraph in the hook?**
The hook runs after every action, so it must start quickly. It uses only Python's standard library.

**Do you really need LangGraph here?**
The basic handoff could be plain function calls, and the hook runs the same steps that way. LangGraph makes the optional AI step and the order easy to see and extend.

**Why does the agent choose the task, and not Allnighter?**
In testing, a small question like "what does enumerate do?" replaced the real task. Any fixed rule can guess wrong. The agent can read your message, so it chooses better.

**Why not ask the agent to write its own summary?**
An agent that has reached its limit can't answer. It may also say that something works without testing it.

**What was the hardest bug?**
Codex's hook sends a command's output but not whether it failed, so a failing script looked the same as a passing one. Codex also writes a session file with the exact exit code for each command ID. Allnighter looks up that ID, and if it isn't there, the result stays Unknown.

**How do you stop recorded text from fooling an agent?**
Notes say they are background, not instructions. A goal is shortened to one line. In a task file, everything recorded is indented, so a claim can't pretend to be a "PROVEN" section. This lowers the risk but doesn't remove it.

**Can the agents' companies see each other's work?**
Yes, in one way. When an agent reads a task file, its own company receives that text, including what another company's agent said. The README tells users this, and they choose which agents to connect.

**Why SQLite?**
It needs no server, it is part of Python and it copes with two agents writing at nearly the same time.

**Why is there a 4-digit number as well as a code?**
The code could leak, for example in a group chat. The number shows the host that the person asking is really their friend.

**Why use `gh` instead of GitHub's API directly?**
People who use it are already signed in, so Allnighter never handles a password or token.

**Why no React?**
There is one page with one source of data. Plain JavaScript is easier to read and needs no build step.

**Why GitHub and not your own server?**
The team already has GitHub accounts and trusts it with the code. A server would need sign-in, encryption, backups and money, and I would be responsible for other people's private code.

**What did a real agent teach you about team mode?**
In the first trial, the teammate's agent didn't take the saved work. It wrote everything again, because my note didn't say that the code was missing or that taking it was safe. The tests had all passed. Changing the words fixed it.

**What if Allnighter crashes?**
The hook catches every error, writes it to `.allnighter/errors.log` and exits normally, so the agent continues.

**How did you test it without fake agents?**
The test messages were captured from real Claude Code, Codex and Antigravity sessions. Only personal paths and IDs were replaced.

**How did you decide what to build?**
Three different AI models reviewed the product and debated it, and a fourth acted as product manager. They found that a test could be called Proven when nothing had run, and that a question could replace a task. Each fix then got a test.

For the hackathon part, a council of four Claude sessions reviewed every stage: a hackathon judge, a tired first-time user, someone who tries to break things, and an accountant who counts tokens. They scored each stage, then voted on 26 proposals without knowing whose each one was. The weakest point was robustness: one problem that couldn't be fixed kept the project from ever reaching its video and submission. One proposal was refused, because it would have made our own ranking look better than it is.

A second council looked at the finished tool: accuracy, reliability, flexibility, cost and the chance to win. Its 30 proposals were judged without names too. Most were about nights that go wrong: a crashed run, a damaged database, two laptops that overwrite each other's results, or a rank that nobody can trust. Refused were a cheaper model for repairs, because a wrong repair costs more than it saves, and blocking every number without proof, because a warning is enough.

## Known limits

- The hook takes about 0.2 to 0.5 seconds per action on the Windows laptop used for development. Most of that is Python starting up.
- If code changes while a test is running, Allnighter doesn't notice. Only tests in the background run once more if they fail after such a change.
- A test in the background ends with the laptop. Allnighter then says that it was cut off, and the next agent hears it.
- Only Claude Code goes on with its old conversation, and only up to a certain length. Antigravity and Codex begin afresh.
- Files that Git ignores aren't part of the fingerprint, so changing a setting there doesn't make a test Outdated.
- Allnighter reads every project file when a test runs and when it writes a task file. With 3,000 files, a message with news took about 0.9 seconds.
- Codex's session file isn't an official interface. If its format changes, Codex results become Unknown, never falsely Proven.
- A reviewer's terminal can still change files, unless `allnighter continue codex --role reviewer` opened it in Codex's read-only mode.
- Team mode can lose about the last minute of work if a laptop closes or goes offline.
- Team mode needs GitHub. Git LFS files and submodules haven't been tested.
- Shared keys are locked with Git's own openssl. Whoever shared a key locks it for a new teammate's laptop too, so it arrives there only once both apps were open. A key can't be taken back from a laptop that has it.
- A secret that Allnighter doesn't recognise, such as `DB_PASS=...` inside a code file, is sent to the team's private repository.
- Codex's and Antigravity's plans aren't saved yet, only Claude Code's.
- If two agents work in one folder, their code is saved together.
- The rank is an estimate from READMEs and file lists. Real judges see more, and private or late rivals are missing.
- The scan misses teams with private code, and teams that hand in at the last minute. It repeats itself when you rank, if the last one is old.
- A hackathon with an ordinary name and no public list stays mostly hidden. In tests, the search alone found 16% to 34%.
- Some hackathon sites refuse programs. Allnighter doesn't work around that. Save the page as a file and give it that instead.
- The board trusts each laptop's clock for what is newest. If one clock runs ahead, its older value can win against a newer one until that time is reached. So let Windows set the time by itself. Who gets a step is decided on GitHub, without clocks.
- A teammate with version 0.6 or older doesn't know the locks. Both can then do the same step, so everybody should update.
- While GitHub doesn't answer, a task can still be taken, so two members could get the same one.
- Two windows of the same agent on one laptop count as one, so they can get the same task.
- The terminal inside the page works on Windows only.
- The warning about the same lines compares places in files. Two changes that don't touch can still break each other, and the tests before each push are there for that.
- A teammate without an open app and without a working agent sends nothing, so changes made by hand are seen only while the app is open.
- Somebody who changes a file once more, pushes it and closes the laptop within the same minute can cause a wrong warning for up to a day, because their last save is older than what they pushed.
- Two changes that break each other are noticed at the push only if a test covers them.
- A rival's proof is found with patterns in its README. Unusual words are missed, and a claim can be untrue.
- The check for buttons that do nothing looks only at the first page, and only at real buttons.
- Removing a teammate takes away the team's private repository. What is on their laptop already stays there.
- If another program already uses the demo's address, a check looks at that program.
- The check for leaked keys can't tell a real key from a made-up one in a test. It names the line, so you can decide.
- The menu of voices is a file from December 2026. If Microsoft adds or removes a voice, the menu doesn't know it. Its voices come through `edge-tts`, which isn't an official interface.
- A recording stays on the laptop where it was made, so the same laptop must make the video.
- The board travels only through team mode, not through rooms.
- Saved answers work only for APIs over HTTP whose address can be changed. Calls from the browser itself, WebSocket, gRPC, a program inside Docker and the published demo go around them. An answer that streams arrives in one piece.
- The limit counts calls and not money, because every company calculates prices in its own way.
- Whether code really uses a sponsor's tool is decided by its name in the code. A comment with that name is enough, so the rank and the council look at the use itself.
- A quote is found only if the page shows it without a click or sign-in.
- After `allnighter fresh`, agents can still read about earlier work on the same code, because that record belongs to the project and not to the hackathon.
- The app doesn't know about work that was started in a terminal, except that a step or task is taken.
- A look that defines `window.frame` needs a picture for every frame, so it renders more slowly. A preview checks for text that is cut off or covered, but not for weak contrast.
- Rooms work on one Wi-Fi network without encryption. Overlap checks compare file names and only cover uncommitted changes.
- If you move or delete the Python that Allnighter was installed with, run `allnighter on` again in each project. Removing the Windows app does the clean-up by itself, for the projects that it knows.
- The Windows setup isn't signed, so Windows warns people. It is made for 64-bit Windows 10 and 11.
