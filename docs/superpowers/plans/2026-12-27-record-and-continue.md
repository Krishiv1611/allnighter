# Record and Continue Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Record real work from Claude Code, Codex and Antigravity, then continue it in another agent with a handoff that separates proof from claims.

**Architecture:** Each agent runs `lobby/hook.py` through its own hook file. The hook turns the agent's message into one common event and saves it in SQLite. `lobby continue` runs a LangGraph workflow that reads those events and writes `.lobby/handoff.md`, then opens the next agent.

**Tech Stack:** Python 3.11+, SQLite, LangGraph, LangChain Core, pytest

**Spec:** https://claude.ai/artifact/F3U48JZUdYj7CMqMVRUtEM

## All features, in order

Nothing from the spec is dropped. This plan builds the first part, and each later part gets its own plan.

| Part | Commands | Release |
| --- | --- | --- |
| 1. This plan | `lobby on`, `lobby continue` | 0.1 |
| 2. Second opinion | `lobby review`, `lobby note`, `lobby back`, custom roles | 0.2 |
| 3. Friends | `lobby room`, join codes, overlap warnings | 0.3 |

## Global Constraints

- Beginner-friendly Python: small files, plain functions, clear names, no clever tricks.
- Agent integrations are real. Test data is copied from messages the agents really sent.
- The hook uses only Python's standard library, because importing LangGraph on every action would slow the agent.
- A Lobby error must never stop or block an agent.
- Existing agent settings are merged, never replaced.
- A handoff stays under 1,500 tokens (6,000 characters).
- Never guess that a test passed. If the result is unclear, it is Unknown.
- Recorded data stays on the computer, in `.lobby/`, outside Git.

## Review Focus

- `pytest | tail` hides a failure: the result must be Unknown, not passed (Task 2).
- A password in a command or its output: it must be hidden before saving (Task 1).
- Broken or unexpected JSON from an agent: the hook exits normally and logs the error (Task 4).
- An existing settings file with the user's own hooks: they must survive `lobby on`, even when it runs twice (Task 4).
- Moving Claude Code to Codex and back again: the original goal must still be there (Task 5).

## Files

| File | Job |
| --- | --- |
| `lobby/storage.py` | Save and read events in SQLite |
| `lobby/secrets_filter.py` | Hide passwords and keys |
| `lobby/code_version.py` | Give the current code a fingerprint |
| `lobby/proof.py` | Decide Proven, Outdated, Failed or Unknown |
| `lobby/agents.py` | Everything that differs between the three agents |
| `lobby/hook.py` | The small program each agent runs |
| `lobby/setup_project.py` | `lobby on` |
| `lobby/handoff.py` | The LangGraph workflow |
| `lobby/agent_model.py` | Use an installed agent as a LangChain model |
| `lobby/cli.py` | Read the user's command |

### Task 1: Save events safely

**Files:** Create `pyproject.toml`, `lobby/__init__.py`, `lobby/storage.py`, `lobby/secrets_filter.py`; Test `tests/test_storage.py`

**Interfaces:**
- Produces: `save_event(project: Path, event: dict) -> None` and `read_events(project: Path) -> list[dict]`, oldest first.
- Produces: `hide_secrets(text: str) -> str`.
- An event has `agent`, `session_id`, `kind`, `text`, `output`, `passed`, `code_version` and `time`. `kind` is `prompt`, `command`, `edit` or `claim`. `passed` is `True`, `False` or `None`.

- [x] Write failing tests: events come back in order with `passed` still `True`, `False` or `None`; `API_KEY=abc123secret` and `sk-` keys are stored as `[hidden]`; output keeps only its last 2,000 characters.
- [x] Run `pytest tests/test_storage.py`. Expected: fails because the module is missing.
- [x] Implement, run again. Expected: passes. Commit.

### Task 2: Decide what is proven

**Files:** Create `lobby/code_version.py`, `lobby/proof.py`; Test `tests/test_proof.py`

**Interfaces:**
- Consumes: the event shape from Task 1.
- Produces: `get_code_version(project: Path) -> str`, `is_test_command(command: str, test_commands: list[str]) -> bool`, `result_is_clear(command: str) -> bool`.
- Produces: `check_tests(events, test_commands, current_version) -> list[dict]`, one item per test command with `command`, `status` and `output`. Status is `Proven`, `Outdated`, `Failed` or `Unknown`.

- [x] Write failing tests: a pass on the same code is Proven; editing a file makes it Outdated; a failure is Failed; `pytest | tail` is Unknown; only the newest run of each command counts; `__pycache__` doesn't change the version; `echo pytest` isn't a test.
- [x] Run, watch them fail, implement, run again, commit.

### Task 3: Understand all three agents

**Files:** Create `lobby/agents.py`; Test `tests/test_agents.py`, `tests/real_messages/*.jsonl`

**Interfaces:**
- Produces: `AGENTS: dict[str, dict]` with keys `claude`, `codex` and `antigravity`; `read_message(agent: str, event_name: str, data: dict) -> dict | None`, which returns an event or `None` when there is nothing to save.

- [x] Copy real captured messages into `tests/real_messages/`, replacing personal paths and IDs only.
- [x] Write failing tests for each agent: the prompt, a passing test, a failing command, an edit and the final claim are all recognised.
- [x] Run, watch them fail, implement, run again, commit.

### Task 4: Connect a project

**Files:** Create `lobby/hook.py`, `lobby/setup_project.py`; Test `tests/test_hook.py`, `tests/test_setup.py`

**Interfaces:**
- Consumes: `read_message`, `save_event`, `get_code_version`, `is_test_command`.
- Produces: `turn_on(project: Path, test_commands: list[str]) -> None`, `find_test_commands(project: Path) -> list[str]`, `read_settings(project: Path) -> dict`.

- [x] Write failing tests that start `lobby/hook.py` as a real separate process: a real message is saved; broken JSON still exits with 0 and writes `.lobby/errors.log`; the user's own hooks survive running `turn_on` twice; an unreadable settings file is reported and left unchanged.
- [x] Run, watch them fail, implement, run again, commit.

### Task 5: Build the handoff with LangGraph

**Files:** Create `lobby/handoff.py`, `lobby/agent_model.py`; Test `tests/test_handoff.py`

**Interfaces:**
- Produces: `create_handoff(project: Path, next_agent: str, use_ai: bool = False) -> str`, which also writes `.lobby/handoff.md`.
- Produces: `get_agent_model(agent: str, project: Path) -> Runnable`, which runs an installed agent once without letting it edit.
- Steps: `collect_work`, `check_proof`, `find_failures`, optional `summarise`, `write_handoff`. A conditional edge chooses `summarise` only when `use_ai` is true.

- [x] Write failing tests: goal, proven, outdated, claimed and failed sections are correct; a command that later passed isn't listed as failed; the goal survives a move to Codex and back; the text stays under 6,000 characters.
- [x] Run, watch them fail, implement, run again, commit.

### Task 6: Commands, guide and real trial

**Files:** Create `lobby/cli.py`, `README.md`, `docs/HOW_IT_WORKS.md`; Test `tests/test_cli.py`

**Interfaces:**
- Consumes: `turn_on`, `create_handoff`, `AGENTS`.
- Produces: `lobby on` and `lobby continue <agent> [--ai-summary] [--no-open]`.

- [x] Write failing tests: `continue` before `on` gives a helpful message; `--no-open` writes the handoff without opening an agent; a missing agent is explained.
- [x] Run, watch them fail, implement, run again.
- [x] Trial: record a real task in each agent, continue it in another and save the results in `docs/HOW_IT_WORKS.md`.
- [x] Commit.
