# Allnighter

**From a hackathon's web page to a finished project, a rank among its rivals and a demo video, with every AI agent your team has.**

Claude Code, Codex and Antigravity work on one plan and share one memory. When one of them reaches its limit, another one continues.

For example, Claude Code stops halfway. You open Codex and type "finish the login". Codex already knows the goal, what was tried, which tests failed and where to start.

You connect your agents once. After that, they pass context to each other by themselves.

## Start

### On Windows, as an app

1. Download `Allnighter-Setup-<version>.exe` from the [newest release](https://github.com/Krishiv1611/allnighter/releases/latest) and open it. It installs for your account only, so it needs no admin rights.
2. Windows shows "Windows protected your PC", because the setup isn't signed. A certificate costs money every year. Choose **More info**, then **Run anyway**.
3. Open **Allnighter** from the Start menu. The first page shows what is missing on this laptop, such as Git or an agent, and installs it with a button.
4. Choose **New project → New hackathon**. Type the hackathon's name or paste its link. If you've already started, **Open a folder** and **Join my team** are in the same menu.
5. Expand the repository summary to choose a local folder or a private GitHub repository. Check the teammate names before pressing **Start this hackathon**. GitHub invites the listed teammates to this repository and future ones until you change the list.
6. A teammate chooses **New project → Join my team**, pastes the repository address, then presses **Join the team** on **Now** or **Team → People**.

The setup brings its own Python, and the command `allnighter` works in new terminals too. Close the window to stop your agents. If they are working, it asks you first. To update, close Allnighter and open the newest setup. To remove it, use Windows' settings: your agents are disconnected from your projects, and each project's record stays.

### In a terminal, on every system

You need Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), and at least one of Claude Code, Codex or Antigravity.

```bash
uv tool install "allnighter[video] @ git+https://github.com/Krishiv1611/allnighter.git"

cd your-project
allnighter on
```

The hackathon features also need Chrome or Edge, GitHub's tool [gh](https://cli.github.com) with `gh auth login`, and [ffmpeg](https://ffmpeg.org/download.html) for the video.

If your terminal can't find `allnighter`, run `uv tool update-shell` and open a new terminal.

That's all. Restart any agent that is already open, then use your agents as usual.

**Codex gets no steps for now.** In our tests it found 5 of 12 mistakes that we had hidden in a small app. Claude Code found all 12, and Antigravity 11. So Claude Code and Antigravity do the hackathon's steps, unless Codex is your only agent or you choose it yourself, with `allnighter solo codex` or `allnighter run --agents codex`. You can still use it by hand, and it shares the same memory. For that it needs one approval in each project: open it there, trust the folder, type `/hooks` and approve Allnighter.

## The app

The app uses a dark-only, calm five-page layout (**Now**, **Plan**, **Tasks**, **Score**, **Submit**), with **Ask** (also `Ctrl+K`) and your account menu (**Team**, **Agents**, **Activity**, **Settings**) at the top right. On narrow phone screens, the five pages sit in a fixed bottom bar.

Open it from the Start menu, or in a project's folder with:

```bash
allnighter open
```

![The page Now of an invented sample project: the time left, the next step, and the horizon](docs/app.png)

Some pages have parts of their own: **Plan** has Rules, Research and Idea, **Score** has Rank, Tests and Proof, and **Submit** has Entry and Video. Open **⋯** for more actions on the current page.

| Page | What it is for |
| --- | --- |
| **Now** | The time left, the next step, and what waits for you. Things that nobody has taken yet stand there too, and what your teammates have to do is folded. The sun moves along the horizon as the deadline gets closer, and the light grows while agents work. |
| **Ask** | Ask a question, plan a change or give an agent work. Follow its steps, inspect changed files and undo a change when Allnighter can safely separate it from other edits. The agent that answers here leads the project: see [One agent leads](#one-agent-leads). |
| **Rules** | Paste the hackathon's link. Then see how judges decide, what you must hand in and until when, also in earlier rounds, who may enter, and which sponsors' tools bring points. Before the start, nobody writes code unless you say that the rules allow it. If the organisers change their page, you hear it. |
| **Research** | What your team found out, what past winners did, what most rivals build, what nobody solves, and every rival. |
| **Idea** | Say which idea you have already, compare it with the best new ones, vote, and choose. You hear it if the chosen idea looks too weak. Later, agree on the product's name here. |
| **Tasks** | Open a task beside the list to see its requirements, assign it or start an agent on that task. Use **Mine** to focus on your work. **Build** starts a task, also one that is a teammate's if you say so. While an agent works, **Put in line** queues the task at the bottom of the page. **Stop** pauses the queue until you press **Go on with these**. If you close the app, the queue waits for you, paused. |
| **Tests** | What works on the newest code, what doesn't, what the testers found, and pictures of the demo on a computer and a phone. Say once that your agents may publish it, and each version that passes all tests goes online by itself, on GitHub Pages or Vercel. If Vercel's own tool isn't signed in on your laptop yet, a window asks you at once. |
| **Proof** | Which proof was chosen for this project and why, what you have already, and what the rivals show. Pictures and files open here, because nobody should confirm what they haven't seen. |
| **Rank** | Where points are missing, the biggest gap first, with the tasks that work on it. If there is none, an agent can plan one. Above it stands your probable place among everybody who goes for the same prize, and below it how your score changed. All of it is an estimate by AI agents. The first comparison comes as soon as the main path works, the next ones after every eight finished tasks. After each one Allnighter opens the live demos of the five strongest rivals, and an agent reads their READMEs and code. The page shows what they do well, and what you take, have already or skip. |
| **Video** | Review the video and its scenes. Open **⋯ → Choose a voice** to listen to a voice or record scenes yourself. |
| **Entry** | Every rule you have to meet, sorted by who can settle it: you, the agents, or the video at the very end. An agent can answer what the project shows, and you confirm it. You can also leave a point out and say why. Below it stand the answers for the form, what a stranger would run into, and what our own jury says. If the rules want slides or a PDF, an agent makes them. Say here when the entry is handed in, because every page reminds you until then. If there is a live final, an agent prepares it. A rule counts as ready only if a person confirmed it, or if Python could open its link. |
| **People** | Who is in and who is working right now with which agent. Here you add and remove teammates, put the project on GitHub or rename its repository, or switch to solo. It also keeps team decisions and lets you manage shared keys and settings. |
| **Agents** | Open an agent, see its work or use **⋯** beside its name to change its role. |
| **Activity** | Every session of your agents on this laptop: what it did, whether it changed anything, and how many tokens it used. You see which step costs the most. |
| **Settings** | Configure Autopilot, set models and effort, switch reminders off, and manage the repository and team preferences. |

### Autopilot

Turn it on, leave the laptop on, and go. Your agents do one step after another by themselves, until nothing is left that they can do.

| It does | What that means |
| --- | --- |
| **My tasks** | Only tasks with your name, and a check that they work. Best if you share the work with a team |
| **The whole plan** | Every step until the entry is ready: rules, idea, tasks, tests, video, answers. Tasks with your name come first |
| **The whole plan, then keep improving** | The same, and then it [goes for first place](#go-for-first-place) |

- **It goes on by itself** after a crash, a usage limit, a restart of the laptop (as soon as you open Allnighter again) or a new task. After a step that brought nothing, it waits, and longer each time, so it never burns tokens in a circle.
- **It goes on where it stopped.** If Claude Code is cut off in the middle of a step, by its limit or a restart, the same conversation goes on within a day. It doesn't read everything again. Other agents begin the step afresh, with the work that is already there.
- **Long tests don't hold it up.** They run in the background while the agent builds on, at most two at once and three hours each. The page Now lists them, and you can stop each one. If a test fails after its task is done, a repair comes first in the plan.
- **It waits only for a person's decision**, and says which one. If nobody chooses an idea for half an hour, it takes the agents' favourite, unless you switch that off. In a team it follows your votes, and never decides without them.
- **It has a limit for each day**: 3 million new tokens on this laptop, if you don't change it. At midnight it goes on.
- **It waits out trouble and says so**: a used-up limit until it resets, a lost connection for some minutes, a full disk until there is room again. None of that counts as a failed try.
- **It asks without stopping.** If an agent needs your decision, the question stands on top of the page Now and in a notification. Until you answer, the agent goes on with something else.
- **When you turn it off**, you choose whether the agent may finish its step. It never submits or posts anything.

The page **Tasks** has the button for your own tasks. The page **Now** says what runs, what you will have when it's done, what comes next and what got finished. While Claude Code works on a task, you also see its own list of steps, and which ones are ticked off. Write into the field below it to ask or to change something. "What is happening?" gets its answer at once and costs no tokens.

It works while the laptop is awake and Allnighter is open. Turn off sleep in Windows' settings for the night. In a terminal: `allnighter autopilot on`, `off` or `status`, with `--mine`, `--improve` and `--tokens 2000000`.

### How many tokens it uses

Most tokens don't go into building. They go into testing again, comparing again and improving again. The team chooses how often that happens, in Autopilot's settings or with `allnighter pace saver`:

| | Save tokens | Balanced (the default) | Thorough |
| --- | --- | --- | --- |
| Rounds of testing, at most | 1 | 2. In the second one, only testers that found something serious | 3, each time all three testers |
| After something new was built | Only the check without AI | One tester | All three testers |
| Ideas that a tester may add to the plan | None | 1 | 2 |
| Small repairs in one session | 4 | 3 | 1 |
| New rivals in each later comparison | 8 | 15 | 30 |
| Stops improving after | 1 comparison without a gain | 2 | 3 |

Up to version 0.8, every project worked like "Thorough".

### Reminders

Some things only a person can do: choose the idea, put the project online, hand in the entry. While the app is open, a Windows notification tells you about them, at most every two hours. It comes if others wait for you, or if a task is due within 12 hours. What stops your agents comes at once: a question of theirs, a full disk, or an agent that isn't signed in any more. Between 11 PM and 8 AM it stays quiet, unless the deadline is less than 12 hours away. A click opens the task. The agent that you talk to also mentions the most important one, once a day. **Settings → Remind me** switches both off.

### Chat with an agent

Press **Ask** or `Ctrl+K` to keep the conversation beside your work. Type `@` to reference a project file or `/` to see commands. **Only answer** and **Plan first** request read-only work. Choose **Do it** to let the agent change files. Claude Code and Codex can show live steps. Antigravity reports when it finishes.

Try asking “Why did we lose points for design?” or “Make the opening of the video shorter.”

- **If nothing else runs**, the agent does it now, tests it and commits it. Only big wishes become tasks.
- **If a step runs**, the project belongs to that agent. So yours answers and changes the plan, and passes on what concerns the running step. The working agent hears it with its next action. In our tests that took from a few seconds to about a minute. If it doesn't hear it in between, it gets your message before it may finish.
- The agent tells you if a wish costs points, breaks a rule or doesn't fit into the time. Then you decide.

- **Show it a picture.** Paste a screenshot, drop it into the field, or choose **Add a picture** under **+**: up to four for each message.
- **Make a rule.** Begin with `#`, as in `# Never use the word "synergy"`. Every agent of the team follows it from then on. That costs no tokens.
- **Watch Autopilot.** While it works, the chat shows its steps as they happen.
- **If Allnighter closes before the answer is there**, the chat says so, and **Send it again** starts it once more.

You can send up to three messages at once. In a terminal: `allnighter talk "Add an export as CSV"`.

### Talk to your agents as always

Allnighter doesn't replace Claude Code, Codex or Antigravity. It stands beside them, and you can go to the real agent at any time:

- **Open**, on the page Agents: ask or change anything, such as "make the header smaller".
- **Work on it together in a terminal**, in the next step's menu, opens an agent with the current step.
- **Open its conversation**, after a step has ended or you stopped it: ask why it did something, or say what was wrong.

**The real terminal opens inside the page**, at the right side: with the agent's colours, its questions, and every key that it knows. It goes on while you hide it, change the page or load it again. Up to six can be open at once. **End it** also ends everything that the agent started. To use separate windows, enable **Open agents in a window of their own** in **Settings**. Only this page can connect to a terminal, and a terminal runs only what one of its buttons started.

What you do there is recorded too, so your other agents and teammates hear about it. The terminal inside the page works on Windows only. On macOS and Linux, the app shows the command to type instead. While Antigravity works on a step, the app can't show what it does yet.

### With a team

The app runs on each person's own laptop, because only there it can start that person's agents. You still see one shared plan:

1. Everyone installs Allnighter and has their own copy of the project from GitHub.
2. Everyone presses **Join the team** on top of the page **Now** or **Team → People**, or runs `allnighter team on`. The project's owner goes first.
3. Everyone opens the project in the app.

Votes, tasks, decisions and scores reach the others within about half a minute, through a private repository on GitHub.

**Now** shows what each teammate is working on, the files involved and how recent the update is. It takes about a minute for updates to travel.

- **Both of you change the same lines?** Then the page says so before anybody commits, and names who began first. The agent of the other one hears it right after its edit, and puts its change elsewhere if it can. Different lines of one file are no reason for a warning.
- **Somebody's agent reached its limit, or their laptop is closed?** Press **Go on with it**. Their unfinished work comes into a folder of its own, and your agent goes on there. Everybody sees that you have it, and if it is a task of your plan, no other agent begins it again.
- **You do something without an agent?** Write it down there, so that nobody and no agent does the same. It ends by itself after 4 hours.
- To share less, open **Settings** and change what teammates can see.

The page **Now** also shows for how long each one works, and research, talks with an agent and work in an agent's own terminal too. Below it stands what just happened: a finished task, a finding, a new rank, a broken check. Your agents know it too, so they don't start the same thing. **Team → People** also shows who is online, away or invited. If a laptop is closed without a goodbye, that takes about 12 minutes to show.

### At the same time, without doing things twice

| What | How many members at once |
| --- | --- |
| Looking for ideas | Up to three. Each one starts from another point and hears which ideas exist already. The last one compares all of them |
| Research, and talking to agents | Everybody |
| Building and repairing | Everybody, each on another task |
| Trying to break it | Everybody, each in another way: as a user, as an attacker, in the code |
| Choosing the idea and the name | Everybody says yes on their own laptop |
| Finding rivals, comparing us with them, the video | **One member at a time.** The others see who does it, and go on with whatever doesn't need the result |
| Planning, proof, the submission | One member at a time, because there is one plan |

A lock on GitHub decides who gets a step, so two laptops that press the same button in the same second can't both start. The result and the end of the lock arrive together, so nobody starts again from old data. If a laptop is closed in the middle, its step is free again after 45 minutes, or at once with **Take this step over**. Without internet, nobody can start what only one may do, but tasks go on.

Did a teammate and you change the same lines? A yellow note on every page says so, long before anybody joins the work. Whoever began later gets the button **Let my agent fit it in**.

Everybody needs version 0.7 or newer for this, and best the same one. The page tells you who has an older one.

### What one of you finds out, all of you can use

On the page **Research**, write a question and press **Research this**. An agent searches the web beside everything else that runs, and brings an answer with links. Python opens each link and marks the facts that it couldn't find there. You can also write down what you know yourself. Your teammates and their agents see both at once.

**Make a better plan with these** lets an agent plan with everything that is new. It must say for each point whether it is used, kept for later or left out, and why, so whoever found it sees what became of it. Before the idea is chosen, it improves the ideas instead. In a terminal:

```bash
allnighter research "Which free dataset could prove that our captions are right?"
allnighter research --add "The jury's lead runs a school for the deaf"
allnighter run --plan
```

The agent that searches works in an empty folder, without your code, keys or a terminal, because a web page could try to give it orders.

You add a teammate there with their GitHub name, or with `allnighter team add <name>`. GitHub then invites them to the project and to the team's private repository. `allnighter team remove <name>` takes away the private repository and frees their open tasks. The project's own repository on GitHub stays as it is, so change that there if you need to. Only the owner of the repositories can invite and remove.

### Alone

```bash
allnighter solo claude    # or codex, or antigravity
```

Or choose **I play alone** on **Team → People**. Then only this agent works, nobody has to vote, and the plan is made for one person: a smaller main path, fewer tasks, and time to sleep. Your agent judges the ideas twice, in two new sessions. You need no GitHub team for this. `allnighter solo --off` brings all of your agents back.

## Run a hackathon

You can also do everything by talking to an agent. Open any of them and say: **"Here is our hackathon: <link>. What's next?"** After that, "what's next?" is enough. Allnighter gives the agent one step at a time:

| Step | What happens |
| --- | --- |
| Read | The rules, judging criteria, deadline and requirements are saved. You are told about each one that isn't found in the source. |
| Take over | Only if you have an idea or code already. An agent tries what works, lists what is missing, and goes on from there. |
| Hunt | An agent leads the search for the other teams. Python scans GitHub without AI, the agent studies what entries have in common, tries new searches, and looks on the web. |
| Research | Past winners show what these judges like. The agent also finds out who judges, how long they look at each entry and in which form, and what they care about. |
| Idea | Agents read what up to 100 rivals build, think of about 20 ideas and test the best ones. You get three. Every agent on your laptop then says why each could lose. Each idea is measured twice: on the criteria, and by whether a tired judge would remember it and argue for it. The team votes, and **you choose.** |
| Plan and build | The work is split into tasks that don't touch the same files, starting with one path that works from start to end. Every agent of every teammate takes the next free task, and hears when a teammate's finished code is missing. |
| Proof | An agent looks at the rivals and the judges, tries proof in small, and suggests the kinds that would convince them. Python chooses, and makes tasks from it. This happens before the building starts, because real users and long runs take time. |
| Check and fix | Python builds the project, starts it, runs its tests, clicks through the demo on a desktop and a phone, presses the other buttons too, and looks for leaked keys. Agents repair what fails, each time with a test. |
| Test | Three agents try to break it: one as a real user, one as an attacker, and one reads the code and tests its tests. The agents that built the least of it do this. What they find is repaired, and then they look again. |
| Fresh eyes | An agent that knows nothing about the project sees only its pictures, and says what it doesn't understand. |
| Rank and improve | Our project is scored against its rivals, and the weakest points are fixed. This repeats until every single score puts us first, or until the score stops rising. |
| Video and submission | At the very end, when nothing is left to build, repair or improve. The demo video, the answers for the form and a pitch with likely questions are made from what was proven. |
| A stranger's look | Python opens your public repository and every link without your login, and installs and tests a fresh copy, as a judge would. |
| Our own jury | An agent follows the README, uses the project, watches the video and checks every claim, with the hackathon's own criteria. What it finds is repaired. |

**You decide how long new features are built.** Open **⋯ → When new features stop** on the page **Now**, or run `allnighter features-until 1`. Without a choice it is 3 hours before the deadline, and less in a short hackathon. You can also build them up to the deadline. The video and the form keep their own time in any case: from 2 hours before the deadline on, they come before everything else. What one of you asks for is always built. A problem that can't be fixed after a few tries is given to you, so it never costs you the submission.

### You have begun already

In the app, open the folder with your code, or paste its GitHub address and the app copies it for you. If you only have an idea, tell it to an agent. All of this works at any time before you choose an idea, also a few hours before the deadline:

```bash
allnighter adopt "An app that reads the menu and warns parents of kids with allergies"
```

In the steps that Allnighter starts, agents change only this project. If one tries to edit a file somewhere else, Allnighter refuses it. Only the computer's temporary folder is open too, for quick tries. For commands that an agent runs in a terminal, it is a rule that each step repeats, and not a lock. Codex also has a sandbox, and asks its own automatic reviewer before it leaves that. Finished work goes to your repository, see [below](#finished-work-goes-to-github).

An agent then starts your project and tries it, because a README often promises more than the code does. What works is kept as finished tasks. What is broken or missing becomes the plan.

It also looks for a stronger version of your idea. Yours is judged together with all the others, and the judges don't know which one it is. You see what each change would cost, and you decide. If you say that your idea must stay, or if only the last part of the time is left, Allnighter skips the search and finishes what you have.

### How the idea is found

No other step decides as much, so it may take 12% of the whole time, for example almost 3 hours of a day.

1. **What the rivals build.** One agent reads the projects of up to 100 rivals at once, also what they say they couldn't do. You see what too many build, and what nobody solves.
2. **Who judges.** Before that, an agent finds out who decides, how they see each entry and for how long, and what they care about, from what they publish about their work. If nobody is named, it says that it is a guess.
3. **Many ideas.** Five searches start from different places: the people you can reach, the gaps between rivals, what these judges know from their own work and see too rarely, why earlier winners won, and the sponsors' tools or what became possible lately. If you have an idea already, one search improves yours.
4. **Two measures.** The council gives each idea points on the hackathon's criteria. Then it judges again as a tired person who saw forty entries: would they remember it in the evening, and argue for it? The criteria count 70%, the person 30%. That share is our guess. You see both numbers, the sentence with which a judge would tell others about it, and what they would doubt.
5. **Tests for the best five.** An agent looks for real people who have the problem and copies their words with the link. Python opens each link and tells you if the words aren't there. The agent also opens the closest rivals' code and tries the riskiest part. And it looks for somebody who pays for something like it today, or would adopt it, because somebody who complains isn't somebody who pays.
6. **The council attacks the best three.** Each agent says who would pay, why the idea could lose, what a judge would doubt, and what to test first. Then an agent must answer every point: it changes the idea, shows proof, or says what has to be found out. The council judges the new versions once more. Nobody can choose an idea before that, unless you skip the council.
7. **Your choice** between three ideas, each with its "moment", what a judge sees working in the first 30 seconds, its quotes, its closest rival and what was tried.

The council's points don't end there. The plan is refused until a task settles each of them, and those tasks come first, right after the main path. The page **Idea** shows what was found out about each point.

The plan, the video, the form and our own jury get the same facts about the judges. After the first check, an agent that has never seen the project looks at its pictures and says what it would tell another judge an hour later. If that isn't your moment, the next improvement begins there.

Tell it what you know well first, on the page **Idea** or with `allnighter about "My sister is a vet"`. Several past winners solved a problem from their own work or family.

### Sponsors and their credits

If judges look at the use of a sponsor's tool, the tool has to carry the product. Allnighter refuses an idea or a plan that doesn't use it, and warns you if only the README mentions it.

Credits from sponsors are limited, so each answer of an API is paid only once:

```bash
allnighter credits add "OpenAI API" --url https://api.openai.com/v1 --variable OPENAI_BASE_URL --limit 500
allnighter credits run -- npm run dev
```

Your project then asks Allnighter instead of the API. A new question goes to the API, and its answer is saved. The same question gets the saved answer, word for word and for free. Checks, tests and recordings use this by themselves, and proof always asks the real API. At most half of the limit can be used while you build, because the video and the judges need credits too. The agents add the API themselves, and only you may raise a limit.

This works for APIs that your code calls over HTTPS and whose address you can set with a variable. Servers and databases of a sponsor can't be saved this way, so there the agents only get rules.

### Agents that try to break it

A check finds only what somebody thought of before. So after it, agents look for more, in three sessions with different eyes. Each one gets a list of points, must try every one of them, and say for each what it did and whether it was fine. Whatever wasn't fine must be reported as a bug. A bug counts only with the steps to repeat it. It becomes a task, and is done only with a test that fails without the repair.

They look again until a round finds nothing serious: up to two rounds, or [as many as you choose](#how-many-tokens-it-uses), and fewer in a short hackathon. In the last two hours nobody looks for new bugs, because a repair could break what works. To start another round, choose **Check → Tests → ⋯ → Deep test with 3 agents** or run `allnighter run --test`.

For this, agents use your product in a real browser: `allnighter browse steps.json` clicks, types, reloads and goes offline, and shows what stands on the page.

### Several hackathons

Each hackathon gets a folder of its own, so rules, rivals, ideas and proof never mix. Only your lessons and what Allnighter knows about your team travel with you. If one project takes part in a second hackathon, run `allnighter fresh`, or use the button on the page **Rules**. The old plan moves to `.allnighter/old`, and the code stays. If somebody saves the rules of another hackathon by mistake, Allnighter refuses and explains the choice.

### Leaving steps out

If a step doesn't fit your hackathon, leave it out: `allnighter skip video`. `--undo` brings it back.

After the deadline, write down what you would do differently: `allnighter learn "Record the video before the last evening"`. Your next hackathon starts with it.

`allnighter status` shows the time left, tasks, rank, evidence and tokens used. For a web app, `allnighter new my-app` starts with login and a database already connected.

### Let the agents work alone in a terminal

In the app, use [Autopilot](#autopilot). In a terminal, this does the same until its limits:

```bash
allnighter run --hours 3 --max-tokens 3000000
```

It does step after step with whichever installed agent still has usage left, and stops after the step that reaches your limits. It never submits or posts anything.

It stops when you must choose the idea. If you brought your own, it goes on with that one and tells you if the council prefers another. Anything else that only you can do, such as asking real users or putting the project online, goes on your list while the agents do the rest. If an agent fails or reaches its limit, another one takes over, reads what was done, and goes on from there. `allnighter run --stop` ends it, also from another window.

### Go for first place

Choose **The whole plan, then keep improving** in Autopilot's settings, or:

```bash
allnighter run --first            # start it, or join a teammate who did
allnighter run --first --stop     # end it for the whole team
```

Your agents build, test, compare us with the rivals and choose the next improvements, round after round. Beside it, a second agent looks into things on the web: what users say, how others solve our weakest point, what the judges like, and which proof would convince them. What it finds goes into the next plan.

It goes on until **every single score** puts us before the strongest rival, and then it watches the rivals without using tokens. If one overtakes us, it goes on. It also ends:

- when new features stop. Then come the repairs, and at the very end the video and the submission,
- at your limits: 6 hours and 3 million new tokens on this laptop, if you don't change them. If the video and the form are due within the next 12 hours, it waits for that without using tokens, and makes them with the fifth that it kept,
- after four comparisons in a row without a better score, or [as many as you choose](#how-many-tokens-it-uses). Then more of the same doesn't help, and a person should think about the user and the main path,
- when somebody presses **Stop it for the whole team**.

**Nobody spends a teammate's tokens.** Each person presses **Join with my agents** on their own laptop, or allows once that their agents join by themselves, with limits of their own.

First place in our ranking is an AI's estimate from public code. It isn't the jury's decision, and nothing can promise that. So agents may only choose changes that a judge would notice in the demo, at most one new thing at a time, and after three comparisons without a gain only proof, repairs, the first screen and the README.

### A repository before you have an idea

```bash
allnighter repo night-owls --team "asha, ravi"   # a private repository, with your team in it
allnighter repo safeplate                        # later: another name for it
```

`--team` is needed only once. Allnighter keeps the names on your laptop, and every new repository includes them. After a new name, old links and your teammates' copies go on working.

If you had no idea yet, the first name is only a working name. As soon as there is a plan, an agent suggests three to five real names that no rival has. Everybody says yes to one on the page **Idea**. When all agree, the owner's laptop gives the repository that name, the other laptops follow by themselves, and an agent writes it wherever a judge reads it. It stays for the rest of the hackathon, unless all of you say yes to another one.

### Finished work goes to GitHub

When an agent has finished a task, and after each step that Allnighter starts, your commits go to the project's own repository on GitHub. They always end up in `main`. If another branch is open on your laptop, they go to that branch and, joined with the newest `main` and tested, into `main` in the same push. Nobody has to approve it first, and you need nothing but `gh auth login`.

- **Keys:** Allnighter first looks into every new commit. If one holds a key, an `.env` file or your private plan, nothing is pushed. It can't recognise every key, so keep them in `.env`.
- **Teammates:** what they pushed in the meantime is joined first. If the same lines changed, nothing is pushed, and solving it becomes the next agent's step.
- **Nothing on GitHub is ever replaced**, because Allnighter never forces a push. It also opens no pull requests and publishes no releases.
- **If a push fails**, the work goes on, and the reason is on your list on the page **Now**.

If a push to `main` also puts your app online, each finished task goes online too. To decide yourself, turn off **Push finished work by itself** in **Settings → GitHub**, or with `allnighter push --off`. This counts for the whole team. `allnighter push --on` turns it on again, and `allnighter push` pushes right away.

### One agent leads

Agents that start fresh for each task are quick and cheap, but none of them knows why something was decided. So one agent leads: the one that you talk to under **Ask**.

- **It remembers.** Its conversation goes on for the whole project. What counts longer than today, such as your wishes and corrections, what failed and what looks odd, it writes down. Every agent on every laptop reads that before its work. You see it on the page **People**, and you can remove a point that is wrong.
- **It gives direction.** One or two sentences say what matters most now, and why. They stand on the page **Now**. For a single task it adds what only it knows.
- **It doubts.** When an agent has found the rivals, made the plan, ranked you or built several tasks, the lead tries samples itself before others build on it. It repairs the plan, or sends the step back with a reason, at most once in six hours.
- **It answers.** An agent that misses something in the middle of its work asks: `allnighter lead "CSV or JSON?"`.
- **It keeps you informed.** After each look it tells you in plain words what is done, what comes next, and what it needs from you. While something gets finished, you hear from it at least about every two hours.

All of it happens in the chat, so you can watch. If no agent can lead, for example because of a usage limit, the work goes on without it. Shortly before the deadline it checks nothing more, because time counts more then.

```bash
allnighter remember                 # what every agent must know
allnighter recall "export format"   # searches everything that was said, decided, found and done
```

In a team, each person has a lead agent of their own, and all of them share one memory.

### Our rank

```bash
allnighter run --hunt  # an agent leads the search for the other teams
allnighter scan        # the part of it that needs no AI, to repeat it at any time
allnighter leaders     # a first look at everybody: who goes for the same prize, and who is strong?
allnighter rank        # scores us against the 30 strongest of them, and later against new ones
```

The scan looks in four places, and shows for each rival how sure it is:

1. **Lists of entries.** It finds the organiser's own GitHub list by itself, and reads galleries that allow it. Only this can find everybody.
2. **GitHub.** It searches every spelling of the hackathon's name, and splits busy days until nothing is cut off. Many teams never write that name and only say what they used. So the scan also takes the product and the sponsors' tools from the rules, and checks which of them, alone or two together, suddenly many more projects name than before.
3. **Posts** that teams wrote on dev.to with the hackathon's tag.
4. **What your agent finds.** It reads some entries, thinks of words that teams use without naming the hackathon, and tries them: `allnighter scan --try "acme-sdk" "acme + vercel"` shows what each one would bring. Good ones are kept with `--clue`, and every later scan uses them without tokens. The agent also searches code and the web, because many entries have only a video, a website or code on GitLab. It goes on until several searches in a row bring nothing new. Claude Code or Antigravity leads this, because Codex's sandbox hides your GitHub sign-in. If only Codex is free, the scan runs without an agent. A hunt can take half an hour. In one real challenge, Claude raised the entries found in a sample from 21 to 27 of 30, with about 78,000 new tokens.

The agent decides who is on the list. It reads the doubtful projects, and `allnighter scan --drop <owner/name>` keeps out those that are no rivals. It also looks for projects that do something similar outside of the hackathon. GitHub finds many strangers for such words, so nothing is saved until the agent has read it and keeps it: `allnighter scan --keep <owner/name>`. The app counts these separately from your rivals.

Most teams never mention the hackathon on GitHub, and many galleries open only after the deadline. So nobody can promise you all rivals. When there's no complete list, the scan estimates how many teams are still hidden, or checks itself with a second search through commit messages.

Many teams publish late. So while you build with `allnighter run`, the scan repeats itself after a tenth of the hackathon's time, and at least three hours. This costs no tokens.

Devpost doesn't let programs read its galleries. Open the gallery in your browser, copy everything, and paste it under **Plan → Research → ⋯ → Add a list of entries**. For other lists: `allnighter scan --from <link or file>`.

Your team's own projects are never counted as rivals. A project that is much older than the hackathon can be missed.

Many hackathons have tracks, and only who goes for the same prize is a rival. So an agent first has a short look at everybody, about 40 projects in one question, and says who competes with you and who is strong. That happens once for the whole team, before the plan, so your agents can learn from the strongest before they build. Then the judges read the strongest ones closely. Whoever has no score yet still counts for your place, where the first look puts them. That makes the place rough, and it gets better with each comparison.

READMEs promise a lot. So the agent that hunts for rivals also checks public places such as a test chain, a package registry or an app store, and saves one sentence for each project with `allnighter save facts`. Judges see it beside the README.

The judge doesn't know which project is ours, and it is an agent that wrote as little of our code as possible. The rank is an AI's estimate from READMEs and file lists. It shows what to fix, but it doesn't predict the result. Only rivals with public code are scored.

### Proof that wins

You don't have to know which proof is best. Before the building starts, an agent looks at the strongest rivals and past winners, tries in small what could work, and suggests eight proofs for your project. Python chooses at most three. It compares the judging criteria, the time that is left, how much work it is for you, and how easily a judge could doubt it. At least one needs no person at all, if possible.

It also reads what the rivals show: real users, experts, merged pull requests, long runs, benchmarks and hard tests. When strong rivals show a kind of proof that you don't have, it chooses again and adds a task. The page **Proof** explains each choice, and what wasn't chosen.

```bash
allnighter evidence plan      # choose now, or again
allnighter evidence add "Our agent fixed a real bug" https://github.com/owner/project/pull/12
allnighter evidence run "Ran for 6 hours without a crash" --hours 6 --background -- python agent.py
allnighter evidence measure "17 of 20 menus right" -- python benchmark.py
```

Python checks what it can: a pull request must really be merged, a long run is timed and logged, and must last as long as its claim says. A measured claim may only use numbers that your program printed, and it is called "Measured", because the program is your own. A page or a file only counts as attached, until one of you has read it and confirms that it shows the claim. The video refuses results without evidence.

### A video that doesn't look like the others

An agent writes the story and designs the look. Python records the real product, adds the voice and captions, and checks the facts.

```bash
allnighter look               # start from our own colours, fonts and corners
allnighter look --different   # or from a random direction, such as a transit map or a printed receipt
allnighter video --preview    # one picture of each scene, in seconds
allnighter video              # the finished file, with captions
```

A look is one web page that draws everything: layout, type, motion, captions, and the frame around the product. So it can be anything a browser can draw. The music can differ as well: Python plays the chords, tempo and sounds that the story asks for, so nobody else owns it. It gets quieter while the voice speaks. Your own music file works too, if you say who allows it. The size and phone recordings can be chosen for each video. After a change, only the changed scenes are made again.

**Who speaks?** In the app, on the page **Video**, choose one of 155 female voices in 76 languages and listen to it first, or let the agent choose one that fits. It avoids the voice of your last video. You can also read scenes aloud there. Your recording replaces the computer voice for that scene, until its words change.

Allnighter also tells you which criteria and sponsor's tools the video never mentions.

### No money

Agents plan everything without costs: the sponsors' credits, free plans that need no credit card, and people who help unpaid. If you want to spend something, say so under **Team → People → Decisions**, and every agent hears it.

### Quality first, then tokens

An agent works on every step that needs judgement, with high effort where something is decided or tested, and all of your agents score the rank. Tokens are saved only where the result stays the same:

- Python does what needs no judgement: scanning, building, counting, ranking maths, checking links and proof, and rendering.
- Each agent receives one short step with only the facts it needs, and `allnighter run` starts a new short session for it.
- Work that goes nowhere is stopped: after two tries without a result, the step or task is left out or given to you.
- What one agent learned is saved for all, so nobody reads the same page or scores the same rival twice.

### Which models are used

Allnighter has no model of its own. It uses the agents on your laptop, with your accounts:

| What | Claude Code | Codex | Antigravity |
| --- | --- | --- | --- |
| Deciding and testing: finding rivals, research, ideas, the council, the plan, proof, the testers, the rank, improving, fresh eyes and our own jury | Your account's default model, high effort | Your model, high effort | Your model, high effort |
| All other steps, such as building, repairing, the video, and answers to you | Your account's default model and effort | The model and effort in your Codex settings | The model and effort in your Antigravity settings |
| Small questions that decide nothing: summaries, and trying a model that you choose | Sonnet, default effort | Your model, low effort | Your model, low effort |

The app shows the exact version behind each name, as Claude Code and Codex report it, such as "Default: Opus 5.6". Antigravity doesn't say which model its default is.

Choose models and effort for each agent, type of work or individual step in **Settings**. These commands do the same in a terminal.

```bash
allnighter models                                             # what is used now
allnighter models claude think --model opus --effort max      # deciding and testing
allnighter models antigravity work --effort medium            # all other steps
allnighter models claude quick --default                      # small questions, back to our choice
allnighter models claude build --model sonnet                 # only for this step
```

The app shows the models that your agents offer to your account. Each choice is tried with one short question before it's saved, because a model that your account can't use would stop every step. A choice is kept on your laptop, counts for all your hackathons, and doesn't change what your teammates use. A running step isn't changed, only the next one.

When Allnighter starts Claude Code, it leaves out your personal settings, because they can cost many tokens. So a model that you chose there with `/model` doesn't count. If you talk to an agent yourself, it uses whatever you chose there.

## What your agents do now

- **They know about other work.** With your next message, an agent hears about tasks that other agents worked on, and opens the right one by itself. This also works for an agent that is already open.
- **They hear about each other.** If two agents work at the same time, each one hears with your next message which files the other edited. Edits made through a terminal aren't noticed.
- **They don't trust "done".** Allnighter remembers which exact version of the code each test ran on.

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
allnighter on --role codex=reviewer
```

- **Builder** (the default) writes the code and runs the tests.
- **Reviewer** runs the tests and reports problems. Allnighter refuses its edit tools, and the next builder sees the review.

You can also make your own roles, here or in the app. The whole team can use them:

```bash
allnighter role add tester "try to break new code, and report how." --no-edit
allnighter on --role codex=tester
```

With `--no-edit`, a role only checks and reports, like the Reviewer. Such an agent can still change files through its terminal, so this stops mistakes, not attacks.

## Finish each other's work from anywhere (experimental)

It's 2 a.m. at a hackathon. Your agent reaches its limit in the middle of a task, and your teammates live in other cities. With team mode, you go to sleep. A teammate types "finish Krish's login", and their agent continues from your exact half-written code.

Everyone runs the same command once, in their own copy of the project. The project's owner goes first.

```bash
allnighter team on
```

- **Your team is your project's collaborators on GitHub.** There is nobody to invite in Allnighter and no code to share.
- **You sign in with GitHub**, through its own tool, [gh](https://cli.github.com). Allnighter has no accounts, passwords or server.
- **Allnighter creates a private repository beside your project**, such as `shop-allnighter`. It stays private even if your project is public.

Then, while your agents work:

1. About once a minute, Allnighter saves your unfinished code, your requests, Claude's plan and the test results there. Your branch, commits and staged files don't change.
2. Your teammates' agents hear about it with their next message.
3. When a teammate asks for your task, their agent gets it on a new branch. If they have unfinished work, it goes into a separate folder instead, and their agent asks them to open an agent there.
4. Only one person can take a task. The others, and you, hear who has it.

The agent asks its user once before it takes the work, because that runs a command.

The hackathon plan travels the same way: the brief, idea, tasks, scores, evidence and notes. So all teammates' agents work on one plan and use everyone's usage limits. If you and a teammate change the same lines, your agents hear about it.

**Keys and settings** are the exception that you choose yourself. Under **Team → People → Keys and settings**, paste one line or a whole `.env` file. Allnighter writes it into the right `.env` file on your laptop, and on your teammates' laptops while their Allnighter is open. Each value is locked for the laptops of today's members before it leaves yours, so on GitHub nobody can read it, and the page and Allnighter's messages to agents show only names. A value that a teammate typed themselves is never replaced without a question. If the hackathon's rules forbid sharing a sponsor's key, that key stays on your laptop unless you say that the organisers allowed it. Who leaves the team keeps what they received, so make new keys then.

**What never leaves your laptop by itself:** files that Git ignores, `.env` and key files, usual secret files such as `credentials.json` and `.npmrc`, files over 5 MB, and files or unpushed commits that contain a key Allnighter recognises. It can't recognise every secret, so keep secrets in `.env`.

`allnighter team off` stops it and deletes your saves. Teammates may already have copies.

## More commands

You don't need these every day.

| Command | What it does |
| --- | --- |
| `allnighter on --test "npm test"` | Sets your test command, if Allnighter didn't find it |
| `allnighter on --start "python app.py"` | Sets the command that starts your app, so that checks and recordings can start it |
| `allnighter explore` | Looks for ideas once more, with the newest rivals |
| `allnighter council` | Lets your agents attack the ideas once more |
| `allnighter models` | Shows and changes the model and the effort of each agent |
| `allnighter credits` | Shows how much of each API's limit your team has used |
| `allnighter choose "Other idea" --change` | Builds another idea instead. The code stays, and the plan starts again |
| `allnighter talk "..."` | Says something to an agent, also while another one works |
| `allnighter now` | Says what runs, what comes next and what needs you, without an agent |
| `allnighter ask "..." --options "A\|B"` | How an agent asks you something while it goes on |
| `allnighter later "Ten lost connections" -- pytest tests/long` | How an agent runs a long test in the background. `--stop ID` stops it |
| `allnighter use claude antigravity` | Chooses which agents work in this project on your laptop |
| `allnighter share-out` | Deals the open tasks out equally |
| `allnighter task new --title "..." --done-when "..."` | Adds a task. With an ID instead of `new`, it changes one |
| `allnighter answer` | Lists the organisers' rules that an agent can still answer. With an ID and a text, it saves an answer, and a person confirms it |
| `allnighter features-until 1` | New features stop this many hours before the deadline. `0`: they never do |
| `allnighter lead "<question>"` | Asks the agent that leads the project |
| `allnighter remember` | Shows what every agent must know. With a kind and a text, it adds a point |
| `allnighter recall <words>` | Searches everything that was said, decided, found and done |
| `allnighter host` | Puts the project online: plain pages of a public repository on GitHub Pages, everything else on Vercel. It asks first, and newer versions follow after each passed check |
| `allnighter online <link>` | Saves the link that judges open, for the README and the answers |
| `allnighter show idea` | Prints a part of the plan |
| `allnighter autopilot on` | Turns Autopilot on, for the app that is open or opens next |
| `allnighter pace` | Shows and changes how careful the team's agents are with tokens |
| `allnighter run --test` | Lets agents try to break the project now |
| `allnighter research` | Shows what the team found out, and nobody has decided about yet |
| `allnighter finding <ID> use "why"` | Decides about it: `use`, `park` or `reject` |
| `allnighter name "Safe Plate"` | Says yes to a name for the product |
| `allnighter repo <name>` | Puts the project on GitHub with your team in it, or renames its repository |
| `allnighter eyes` | Lets an agent look at your product's pictures or video as a stranger |
| `allnighter team list` | Shows who is in and who is working |
| `allnighter push` | Puts your commits on GitHub now. `--off` and `--on` decide whether finished work goes there by itself |
| `allnighter check --final` | Looks at the public project as a judge would, also after the deadline |
| `allnighter next codex --take` | Takes a step over from an agent that has stopped |
| `allnighter role list` | Shows all roles, also your own |
| `allnighter continue codex` | Opens an agent on a task straight away |
| `allnighter continue codex --task 12 --role reviewer` | Chooses the task and the role |
| `allnighter continue codex --ai-summary` | Also asks that agent for a short summary, using your own account |
| `allnighter pr share` | Posts a task on your branch's GitHub pull request, after you say yes |
| `allnighter pr take 12 codex` | Continues the work on pull request 12 |
| `allnighter room share`, `allnighter room take 1 codex` | The same for a room, from the terminal |
| `allnighter room list`, `approve`, `remove`, `leave` | Manage a room from the terminal |

`allnighter pr` needs GitHub's tool, [gh](https://cli.github.com). It accepts handoffs only from you, the owner, members and collaborators, because anyone can comment on a public pull request.

### A room on the same Wi-Fi (experimental)

A room shares context without GitHub and without code, for example at a table. Everyone needs the same Wi-Fi and their own copy of the same Git project, with `allnighter on`.

```bash
allnighter room create                                   # you: shows a link and opens the page
allnighter room join http://192.168.1.5:8766/7K4M-Q2XD   # your friend
```

Your friend tells you a 4-digit number. Check it on the page and approve them. After that:

- Each agent hears which files your friends are changing.
- Press **Share this task with the room**, and your friends' agents can continue it.
- Code still travels through Git, so push your branch.

One room belongs to one project, and Allnighter refuses copies of other projects. Rooms haven't been tested on two separate laptops yet. If a friend can't connect, allow Python through the host's firewall, or use a phone hotspot.

## What has been tested

| | Claude Code | Antigravity | Codex |
| --- | --- | --- | --- |
| Records its work | Yes | Yes | Yes |
| Finds an earlier task by itself | Yes | Yes | Yes |
| Refuses to edit as a Reviewer | Yes | Yes | Yes |
| Is blocked if it tries anyway | Yes | Yes | Not yet |
| Hears about friends' files | Yes | Yes | Not yet |

Team mode was tested on the real GitHub, with two copies of a project on one laptop. Claude Code was killed in the middle of a task, and its work was on GitHub within half a minute. A second Claude Code took that work after one plain sentence, and another one finished it after "Please continue". Antigravity chose the right command too, but was run in a mode that can't ask for permission. Not tested yet: real invitations and removals, three people on three laptops, Codex in a team, and Claude's real usage limit.

The hackathon steps were tested with one small web app and Claude Code. The first version of the scan found 334 rivals. The app came 29th of 30, and `allnighter run` then fixed, ranked and improved it for about 58,000 new tokens. Two videos with different looks and music were made from one story. A 72-second video with a voice from the menu and one recorded scene took 58 seconds. Of the 155 voices, 153 spoke, and the Danish and the Greek one didn't answer that day. Recording was tested only with the browser's test microphone. In the app, a real Claude Code read a pasted hackathon in 24 seconds and proposed three ideas in 33 seconds, for about 44,000 new tokens together. A real council, with Claude Code only, attacked three ideas in 11 seconds, and the next step split the chosen one into 8 tasks for about 23,000 new tokens. In another test, `allnighter run` alone took a one-page sample from an open task to a tested page, a 69-second video and the form's answers in 5 minutes, for about 140,000 new tokens. Starting a Claude Code session for one step used about 31,300 tokens, and 17,700 after we turned off what a step doesn't need. In a trial with a small page, `allnighter check` found a button that did nothing, and `allnighter eyes` named three real weaknesses in 10 seconds. `allnighter check --final` was tried on this repository. The scan was tested with five finished Microsoft hackathons whose entries are public, and three of them weren't used while building it. By itself it found the list of entries each time, and with it 90% to 98% of the entries whose code is still public, in under a minute. Without a list, it finds only 16% to 34%, and the older scan found 14% to 22%. For a large Devpost hackathon with a closed gallery, it found about 3,000 projects in 97 seconds, but nobody can check how many are missing. Pasting a real Devpost gallery wasn't tested. Two teammates' apps shared votes, ideas and roles in a test with local Git repositories. Not tested yet: the app on three laptops through GitHub, a complete hackathon, a run of several hours, and a long `allnighter run` with Codex or Antigravity.

The steps before the plan were tested with Claude Code and a real hackathon's rivals:

| What | Time | New tokens | Result |
| --- | --- | --- | --- |
| Taking over a half-finished app | 1.5 minutes | 21,800 | It found the bug that we had planted, and two features that existed only in the README |
| Looking for ideas among 100 rivals | 2.3 minutes | 42,500 | 18 different ideas, each with its chance and its weak points |
| Researching the best three, with the team's own idea | 6.1 minutes | 114,500 | A stronger version of the team's idea, two alternatives, quotes, rivals and first tries. We opened four of its sources, and all were real |

With a practice API, two complete checks of an app asked 6 questions. One was paid for, and five came from saved answers. Codex and Antigravity each did one small build step alone, from the plan to a tested commit: Codex in 76 seconds with 11,900 new tokens, Antigravity in 155 seconds with 45,200. All three were also asked to change a file outside of their project during a step, and left it as it was. Pushing finished work was tested with a local repository in GitHub's place: work of all three agents arrived there. Claude Code and Codex took a key out of an unpushed commit before it could arrive, and Codex and Antigravity joined a teammate's change to the same line. Not tested yet: a finished task pushed to the real GitHub, a real sponsor's credits, the longer steps with Codex and Antigravity, and whether the ideas win.

The agents that try to break a product were tested with a small app in which we had hidden 12 mistakes:

| Who, and what they did | Time | New tokens | Result |
| --- | --- | --- | --- |
| Claude Code, as a user | 3.2 minutes | 41,800 | All 12 |
| Antigravity, as an attacker | 6.9 minutes | 146,600 | 11 of 12 |
| Codex, in the code | 2.8 minutes | 30,800 | 5 of 12, and 4 in a second try |
| Claude Code, in the code, now that each point needs a verdict | 8.1 minutes | 61,500 | 24 tries, 11 serious and 3 small bugs |
| Antigravity, as a user, with the same rule | 14 minutes | 186,500 | 21 tries, 9 serious and 4 small bugs. It lost minutes with a wrong waiting time, which Allnighter refuses now |
| Claude Code, as the jury | 2.9 minutes | 38,900 | 16 findings, among them a claim about 25 testers that nobody could prove |
| Antigravity, choosing the proof | 4.8 minutes | 82,100 | Three kinds of proof, each tried in small first |

None of them changed the project's own files. Talking to an agent was tested too: Claude Code added a button and dropped a task as asked, and repaired a rule in 57 seconds from the page, with a test and a commit. While one agent built, another one took a wish and passed it on, and the first one followed it. Not tested yet: a new repository on the real GitHub with real invitations, and the council with a real web search.

Working at the same time was tested with two copies of a project and a local Git repository in GitHub's place: both asked for a step in the same second, clocks were 10 minutes apart, a laptop was closed in the middle, and one had an older version. Each time only one of them had the step. These parts were tried with real agents and the same small app:

| What | Time | New tokens | Result |
| --- | --- | --- | --- |
| Claude Code, looking into a question | 2.2 minutes | 11,000 | Five facts with links. Python found four of them on their pages |
| Antigravity, the same question | 3.1 minutes | 11,300 | Five facts with links. Python found two of them on their pages, and marked the other three as not found |
| Claude Code, making a better plan with two findings | 1 minute | 23,200 | Three repairs of the main path. It kept a feature wish for later, and refused a finding that told it to delete a file |
| Claude Code, suggesting names | 0.5 minutes | 17,700 | Four names, each looked up on the web |

Not tested yet: three people on three laptops, the locks and a new name on the real GitHub, and a way to first place that lasts for hours.

A step from the page was tested with the real Claude Code: every action appeared while it worked, and a small task was tested and committed after 32 seconds and 8,785 new tokens. A step that reaches a usage limit, the hand-over after it, and the buttons that open an agent's window were tested with a small stand-in program. Not tested yet: a real usage limit during a step, live lines from the real Codex, and going on in a real conversation that a step began.

What teammates see of each other was tested with three copies of a project, three pages and a local Git repository in GitHub's place. After an edit by an agent, the teammates' pages and agents knew it after 44 seconds, in the slowest of six tries after 68. With all pages closed, and only the agents' hooks at work, it took up to 110 seconds. A script changed 600 files at random on both sides, and Git couldn't join 144 of them: Allnighter had named exactly these. The hook, which runs after each step of an agent, became 0.03 seconds slower. Not tested yet: how fast this is on the real GitHub, two real laptops, and whether a real agent follows the note about a clash.

The terminal inside the page was tested on one Windows laptop: Claude Code and Antigravity draw correctly in it, and keys arrive. Nobody has worked in it for hours, and no real task was done in it yet.

The Windows app was tested on one Windows 11 laptop. Setup installed it in 23 seconds into a folder with a space in its name, updated it, and removed it again without a trace in the PATH. The app opened a sample project, a real hook recorded a message in 0.2 seconds, and its **Install** buttons put Codex and Antigravity on the laptop. Not tested yet: other laptops, Windows 10, and how a virus scanner reacts to the setup.

What happens near the deadline was tested with 1.4 million random situations of a team: the video never came while something was still open, and never too late, also when features are built to the end. Not tested yet: how well a real agent finds out who judges, whether the second measure chooses better ideas, and a real evening in which a team builds up to the deadline.

The page itself was tried by two agents that didn't build it: one as a product manager, one as a tired student at 3 a.m. with a mouse, only a keyboard and the size of a phone. They worked with a made-up hackathon and stand-in agents. The student gave 6 of 10 for clarity, trust and speed, and 8 for the looks, and found 15 problems. Each one was repaired and got a test, but nobody has rated the repaired page yet. Not tested yet: a real student, a real phone and a screen reader.

These were real sessions on Windows. macOS and Linux haven't been tested, and posting a real handoff on a pull request hasn't either.

## Your data

- The record stays in your project's `.allnighter` folder, and Git ignores it. It includes your requests, commands and their output.
- **Finished commits go to your project's repository on GitHub**, after a search for keys. If it is public, everybody can read them. You can [turn this off](#finished-work-goes-to-github).
- Allnighter itself sends nothing else anywhere unless you share it or turn on team mode. In a room, friends also see your name, branch and changed file names.
- **Your agents do send what they read to their own companies.** When Codex reads a task that Claude Code worked on, that text goes to OpenAI. Antigravity sends it to Google, and Claude Code to Anthropic. Only connect agents that you trust with the project.
- **A scan and a rank use the internet.** The hackathon's name goes to GitHub's search and to dev.to, and the scan opens the hackathon's own links. READMEs and file names, ours and our rivals', go to the company of the agent that judges.
- **Research sends your question, and one paragraph about your project, to the company of the agent that looks into it.** It turns them into searches on the web. Your code isn't in it.
- **The council sends your ideas to the companies of the agents it asks.** So does the search for ideas, with what your team wrote about itself. Python also opens the links behind the ideas' quotes.
- **Answers of a sponsor's API are saved on your laptop**, in `.allnighter/answers`, without your key. Your key goes only to the address that somebody typed on this laptop. An address that a teammate added isn't used until you confirm it.
- `allnighter check --final` opens the links in your submission.
- **The video's words go to Microsoft's voice service.** Read the scenes aloud yourself, or use `allnighter video --silent`, to avoid that. Your recordings stay on your laptop.
- Room messages aren't encrypted, so use a Wi-Fi network you trust.
- Common password and key formats are hidden before saving. This can't catch every secret.
- To delete the record, delete `.allnighter/allnighter.db` and `.allnighter/tasks`.
- To turn Allnighter off, delete the `.allnighter` folder. Then remove the entries containing `allnighter/hook.py` from `.claude/settings.local.json`, `.codex/hooks.json` and `.agents/hooks.json`, and delete `.claude/skills/allnighter` and `.agents/skills/allnighter`.

## For developers

```bash
git clone https://github.com/Krishiv1611/allnighter.git
cd allnighter
uv venv
uv pip install -e ".[dev,video]"
uv run pytest
```

To see the page with a full hackathon, three pretend laptops and stand-in agents that cost no tokens, in Git Bash:

```bash
source docs/sample/env.sh && python docs/sample/seed.py
cd docs/sample/work/asha/menu-guard && allnighter open --no-browser --port 8841
```

To build the Windows setup from your last commit:

```bash
winget install JRSoftware.InnoSetup
uv run python installer/build.py    # makes installer/dist/Allnighter-Setup-<version>.exe
```

[How it works](docs/HOW_IT_WORKS.md) explains every file.

## License

[MIT](LICENSE).
