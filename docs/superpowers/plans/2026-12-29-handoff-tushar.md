# Handoff: Bugs, Teamwork, Terminals and Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. The stages run **one after another**, each by a fresh subagent.

**Goal:** Allnighter with its bugs fixed, teammates who don't get in each other's way, real agent terminals in the page, and a calm, premium, Apple-like design.

**Architecture:** Python, FastAPI, SQLite and Git stay. The page stays plain HTML, CSS and JavaScript without a build step.

**Spec:** `docs/handoff/TEAMMATES.md`, `docs/handoff/TERMINAL.md`, and `BUGS.md` / `DESIGN.md` there if they exist.

**State:** tasks 1 to 6 are done on the branch `premium`. What `docs/handoff/` described is built now, so its notes are only in Git's history (commit a7cd744). The sample hackathon stayed, in `docs/sample/`.

## Where we stopped (29 December)

| Stage | State |
| --- | --- |
| 1 Bug reviewer | Fixes in 59 files and 39 new tests are on branch `premium`, on top of `b0c6d43`. Last complete run: 1,057 passed, 1 failed (`test_find_rivals.py::test_a_scan_that_fails_in_an_unexpected_way_does_not_stop_the_step`). Not reviewed by a second person |
| 2 Field engineer | Prototype for working at the same time: `docs/handoff/together.patch`, made for `b232e31`, 24 tests. Not on the branch, complete suite not run with it |
| Terminal | Tried with the real Claude Code and Antigravity on Windows: works. Experiment in `docs/handoff/terminal/`. Not built |
| 3 to 6 Design, product manager, user, last fixes | Not started |

## Global Constraints

- Nothing may lose a feature. Real features, no mocks. The page never promises more than the code does.
- Beginner-friendly code: short functions, plain names. The owner must explain it in interviews.
- Nothing loaded from the internet by the page. New dependencies: only `pywinpty` (Windows) and a copied `xterm.js`.
- Subagents never commit, push, change GitHub or start a real agent. The lead checks and commits after each stage.
- Every bug fix and feature begins with a test that fails. Never run two pytest runs at once: they delete each other's folders.
- `main` changes only at the end, when all tests pass.

## Review Focus

- A teammate's save is old, broken or missing: no alarm and no error.
- Two people change different lines of one file: no alarm.
- Another website connects to the terminal: refused.
- The page is reloaded while a terminal runs: the conversation is still there.
- Titles or names with quotes, `&`, HTML, Hindi or emoji: shown as text, never run.

## Setup

```bash
git fetch && git switch premium
uv venv && uv pip install -e ".[dev,video]" pytest-xdist
.venv/Scripts/python.exe -m pytest -q -n 6 -p no:cacheprovider        # 4 to 6 minutes
```

A sample hackathon with three pretend laptops, in Git Bash. These scripts were moved here and not run again since:

```bash
source docs/sample/env.sh && python docs/sample/seed.py
cd docs/sample/work/asha/menu-guard && allnighter open --no-browser --port 8841
```

`bin/mode.txt` makes the stand-in agent `work`, reach its `limit` or `crash`. Pictures of all pages, in a new terminal without env.sh:
`python docs/sample/shots.py 8841 pics [--dark] [--phone]`.

## Tasks

Start each subagent with: "Read docs/superpowers/plans/2026-12-29-handoff-tushar.md and follow its Global Constraints", then its prompt.

### Task 1: Finish the bug stage
- [ ] Read `docs/handoff/BUGS.md` (unchecked). The failing test is repaired, so run the complete suite first.
- [ ] Fix the two medium bugs in its section 3.
- [ ] Subagent (code reviewer, changes nothing): "Review `git diff b0c6d43..premium -- allnighter tests`. Find fixes that are wrong, incomplete or break a deliberate choice in docs/HOW_IT_WORKS.md. Give file:line and how to see it."
- [ ] Fix what it proves. Complete suite: 0 failed. Commit.

### Task 2: Working at the same time
**Files:** create `allnighter/together.py`, `tests/test_together.py`; the patch also changes hook, locks, push, team_save, team_sync, plan_page, web and others.
**Produces:** `describe_together(project, people) -> {"teammates": [...], "clashes": [...], "news": time, "shares": bool}` for `/api/plan`.
- [ ] `git apply --3way docs/handoff/together.patch`, solve conflicts so that the bug fixes stay.
- [ ] `pytest tests/test_together.py`: 24 tests pass. Then the complete suite.
- [ ] Subagent (forward deployed engineer): "Is this the best way for three people with AI agents to work at once? Test with three sample laptops: same lines, different lines, a renamed function, a sleeping laptop, two pushes at once. Measure how old a teammate's news is, and that an edit is slowed by less than 0.3 seconds. Then name at most eight features that should work better for a tired user, by help divided by work."
- [ ] Show it on every page in plain elements: who does what, in which files, how old the news is, real clashes, stopped work with "Go on with it", and a switch for not sharing. Commit.

### Task 3: Real terminals in the page
**Files:** create `allnighter/terminal.py`, `allnighter/static/terminal.js`, `tests/test_terminal.py`; modify `web.py`, `agent_window.py`, `pyproject.toml`.
- [ ] Failing tests: a wrong or missing `Origin` is refused; an unknown agent is refused; closing ends the program and its children; a reconnect gets the last screen.
- [ ] Build it as in `TERMINAL.md`. "Do it with me", "Open" and "Open its conversation" open inside the page; the separate window stays as a small button.
- [ ] Try Codex too. Commit.

### Task 4: Redesign
- [ ] Subagent (frontend designer): "Redesign every page and the start page: calm, premium, Apple-like. One clear next action on each page, generous space, one accent colour, system fonts, soft depth, short useful motion that respects reduced motion, light and dark, phone width. Cover the small details: loading, empty, error, disabled and success states, keyboard use, focus, long and Hindi text, readable numbers (3,000,000), no button covered by another. The nine hackathon stages stay out of the way until a hackathon is loaded. Keep every feature and every element ID that the tests use. Look at pictures of all pages before and after, light, dark and phone."
- [ ] Complete suite, look at all pictures yourself, commit.

### Task 5: Product manager
- [ ] Subagent (changes nothing): "Test the whole product as three people: first visit without a hackathon, middle of a hackathon with a wish that has no button, and a teammate at 3 a.m. who goes on with stopped work. Count clicks. List what is untrue, confusing or missing. At most ten must-fixes, each with a check."
- [ ] Fix the must-fixes, commit.

### Task 6: User
- [ ] Subagent (changes nothing, may not read the code): "You are a tired student in a hackathon. Use only the page. Rate first impression, clarity, trust, speed and looks from 1 to 10 with reasons. Did it really help, compared with using Claude Code alone? What would make you stop using it?"
- [ ] Fix what costs the most points, complete suite, commit.

### Task 7: Finish
- [ ] Update README and HOW_IT_WORKS, also with what wasn't tested. Move or delete `docs/handoff/`.
- [ ] Join the newest `main`, complete suite with 0 failed, merge, push. Build the Windows setup only when the owner says so.
