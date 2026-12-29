# Feature: see what each teammate is doing

The owner's words: "it should be written what the other person is doing it should be shown to us to maintain concurrency"

## What exists already (read, 29 December)
- people.py `find_work`: for each person the agent, the task or step, a few words, and since when. Tonight shows it under "The team right now".
- locks.py: only one member gets a task or step. notes.py and people.py `describe_team_now`: agents hear what teammates do.
- team_sync.py saves which files each teammate has changed (`files`, `last_active`), but only agents hear about them, not the person at the page.

## What a person still can't see
1. **Which files** a teammate is changing, and that both of us are changing the same one, before it becomes a conflict.
2. **The newest thing** that a teammate's agent did ("ran pytest, failed", "edited rules.py") and how old that news is.
3. It from **any page**. Today it is only on Tonight, below the fold.
4. What a teammate does **by hand**, without an agent.
5. Work that **stopped** halfway (limit, laptop closed), with one button to go on with it.

## What it should be
- **A small team strip on every page**: each teammate with a state (working, here, stopped, away) and a few words, such as
  "Ravi · Codex · Read a photo of a menu · photo.py · 20 s ago". Selecting a person shows the details.
- **A clear warning on every page if two of us change the same file**: "You and Ravi are both changing rules.py", with who began first.
- **"I'm working on..."**: one line that a person can write about themself. It ends by itself after some hours, or when they clear it.
- **Stopped work**: "Asha's Claude Code stopped at its limit: Save two allergies" with **Go on with it**. It opens the agent, which takes the work.
- On each task in Build: who is on it right now, and what they did last.

## Limits
- Honest about time: news travels about once a minute, so always show how old it is, and never write "live" for a teammate.
- Privacy: no commands' output, no prompts and no code are shown. Only file names inside the project, the task's name, and the kind of action.
- Use what is saved already. No new service, no new dependency, and no extra pushes to GitHub only for this.
- The person must be able to turn off sharing their file names and actions.
- Small and easy to explain. If something in this list costs much and helps little, say so.
