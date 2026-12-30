# Autopilot, fewer tokens, and a familiar interface

## Why

A user of the app said, after a real hackathon:

1. It takes too long to understand what to do, how a team works together, and what the app does right now.
2. It wastes tokens, because the agents go round in circles.
3. No switch lets an agent do all assigned tasks, and then go on improving, while nobody is there.
4. It should follow the conventions of the software that people use every day at work.

## What we found

- The loop existed twice: "Keep going without me", a small link inside one box, and "Go for first place", far below. Neither survives a restart of the app, a daily limit or a crash. Neither can do only my tasks.
- A wish such as "do all of my tasks, one by one" went to the chat, which is one long session of at most 90 minutes.
- After each improvement, three testers started again from round 1, for up to three rounds. Each may add two wishes of its own as new tasks. Each small repair got a session of its own, which costs about 18,000 tokens before it reads the first file.
- Nobody could see which step used the tokens.
- What runs was shown as the raw command: `> cat > scripts/test-card.ts <<'E'`.
- The Build page listed the same tasks under "Free to take" that were already assigned to "You", and the biggest button of each row was "Done".

## Decisions

### Autopilot (`pilot.py`)

- One switch, on every page, for this project on this laptop. It is kept in `.allnighter/settings.json`, so it is still on after a restart.
- Three scopes: **my tasks**, **the whole plan** (default), **the whole plan, then keep improving**.
- A daily limit of new tokens instead of hours. The next day it goes on by itself.
- The app's background loop starts `allnighter run --auto` when there is something to do. The run ends when there is nothing left, so waiting costs nothing and the chat can change the project meanwhile.
- It starts again only when something changed, or after a pause that doubles each time (from 1 minute after a crash, from 30 minutes after a run without a result, at most 4 hours). So it can't go round in circles.
- Stop means off. It never starts again against the person's will.
- "Decide for me": if nobody chooses an idea for 30 minutes, it takes the one with the most votes, or alone the council's favourite. In a team without votes it waits.
- It never submits, publishes or posts anything. That stays as it is.

### Fewer tokens

- A choice for the whole team: **Save tokens**, **Balanced** (default), **Thorough** (what it did before).
- Balanced: later test rounds repeat only the looks that found something serious. After new work, one tester looks, and not three. Up to three small repairs share one session.
- Each session is written down with its step, time, tokens and result (`sessions.py`). The new page **Activity** shows where the tokens went.

### The interface

- Conventions from Jira, Linear and GitHub: grouped navigation, a top bar with the page's name, the time left, Autopilot and the chat; an **Overview**; a **Tasks** board with To do, In progress, Needs a person and Done; badges; a menu with three dots for what is rarely needed; an activity log.
- "Tonight" is called **Overview** now, and "Build" is called **Tasks**. Their addresses stay.
- What an agent does is said in plain words: "Runs the tests". The raw output stays one click away.
- A setup checklist until the team, the rules and Autopilot are ready.
- "Share out the tasks" gives open tasks without a person evenly to the team.

### Not in this change

Light mode (removed on purpose), a hosted version, accounts and permissions, a new installer.

## Approaches that we didn't take

- **Rewrite the page with a framework.** Weeks of work, a build step, and more than a thousand tests that know this page. The conventions don't need it.
- **Only more hours for the old loop.** It would still end with a crash or a restart, and block the chat while it waits.
