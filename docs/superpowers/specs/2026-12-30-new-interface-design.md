# A completely new interface

Status: approved on 30 December 2026, with brighter colours and the light look as the default. Being built on the branch `github-look`, made from version 0.9.0.

## What was asked for

A complete change of the look and of how the app is used, on every page. It takes GitHub as an inspiration, because GitHub
is easy to use, but it isn't a copy of it. It follows known rules for interfaces that people understand.

## What we learned first

From GitHub's design system (primer.style) and the Nielsen Norman Group:

- Few entries in the navigation, and always a clear sign of where you are, which isn't only a colour.
- Tabs for pages that have an address. A list at the side for the pages inside one tab. Never more than two levels.
- Show the essentials first. Details open on demand: beside the list, not in place of it.
- An item opens from its own title, and the list stays where it is.
- Empty places say what belongs there and offer one action. Errors stand where the content would be, and say what to do.
- A message that something worked is only needed when the page doesn't show it anyway.
- Say what runs, which steps are done and which are left. "Please wait" isn't enough after ten seconds.
- The words of the person, not of the program. The same word and the same place for the same thing.
- Every extra piece of information makes the important ones harder to see.

Not read: the articles about interfaces for AI agents. Only a summary of a search was read.

## The plan

This follows two reviews of the old pages and what the user said about the first plan. The clickable demo shows it:
`docs/sample/demo/demo.html`. Its data is invented.

**What the user decided**

- All navigation is horizontal and at the top, also between the pages inside one tab.
- The conversation with an agent works like Claude Code.
- Few options on each page.

**Navigation.** Seven tabs: Overview, Chat, Plan (Rules, Research, Idea), Tasks, Check (Tests, Proof, Rank),
Submit (Video, Entry), Team (People, Agents, Activity). The old addresses stay.

**One main button on each page.** What is needed rarely stands behind one "..." menu. Forms open only when a person asks
for them. Details are folded. Settings have a place of their own.

**Overview.** One card for the next step, or for what runs now. It replaces the two cards "Autopilot" and "next step".
Then what needs a person, one row and one button each: "I'll do it", then "Mark as done". Then what happened.

**Tasks.** One list in groups, no board. A task opens beside the list.

**Chat.** Steps, changed code, commands with their results and a to-do list appear live. "/" for commands, "@" for files,
three ways to work ("Do it", "Plan first", "Only answer"), a stop button, and messages that wait for their turn.
Autopilot's work can be watched here. The chat opens beside every page. Only Claude Code and Codex report each step while
they work. Antigravity prints nothing before its end, so its chat shows less.

**Undo** in place of questions for: done, dropped, a new owner.

**Look.** A light and a dark one. All text has a contrast of at least 4.5 to 1. The orange of the morning is only in
the line that shows the time.

## How it is built

1. The shell and the parts that every page uses: `style.css`, the header, tabs, boxes, rows, labels, `pages.js`, `app.js`.
2. Then several agents at once, each with its own pages and its own files:
   Overview; Tasks; Chat; Rules, Research and Idea; Tests, Proof, Rank, Video and Entry; Team, Agents, Activity, settings and the first page.
   `plan.js` is split by page before that, so that no two of them change the same file.
3. They don't run the tests at the same time. They look at pictures of their pages, on a desktop and a phone.
4. At the end: all tests, the README, and `docs/app.png`.
