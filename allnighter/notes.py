"""Write the short notes that agents receive with a message.

This is how agents share context without the person doing anything:
- With the first message: the agent's role.
- With any message: tasks that others worked on since the last message, and the
  files that other agents and teammates are changing right now.
"""
import json
import time
from pathlib import Path

from allnighter.agents import AGENTS
from allnighter.briefing import write_task_file
from allnighter.hackathon import make_board_note
from allnighter.proof import is_test_command
from allnighter.roles import describe_role
from allnighter.room_state import list_friend_handoffs, make_room_note
from allnighter.settings import get_saved_role, get_test_commands
from allnighter.team_notes import make_team_changes_note, make_team_note
from allnighter.tasks import OUR_PROMPT, RUN_PROMPT, find_tasks, get_requests, was_cut_off

ONE_WEEK = 7 * 24 * 60 * 60
TEN_MINUTES = 10 * 60
MAX_TASKS = 3


def one_line(text, limit):
    """Recorded text goes into a note only as one short line."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "..."


def get_role(project, agent, session):
    """The role Allnighter gave this session, or else the agent's usual role."""
    for event in session:
        ours = OUR_PROMPT.match(event["text"]) if event["kind"] == "prompt" else None
        if ours and ours["role"]:
            return ours["role"].lower()
    return get_saved_role(project, agent)


def describe_last_test(task, test_commands):
    tests = [
        event for event in task["events"]
        if event["kind"] == "command" and is_test_command(event["text"], test_commands)
    ]
    if not tests:
        return "No test has run."
    result = {True: "passed at that time", False: "failed", None: "result unknown"}[tests[-1]["passed"]]
    return f"Last test: {one_line(tests[-1]['text'], 80)}, {result}."


def describe_for_note(task, test_commands):
    """One line about a task, with the file to read."""
    requests = get_requests(task["events"])
    latest = f'Latest request: "{one_line(requests[-1], 200)}". ' if len(requests) > 1 else ""
    last_agent = AGENTS[task["events"][-1]["agent"]]["name"]
    return (
        f'- Task {task["id"]}: "{one_line(task["goal"], 200)}" ({last_agent}). {latest}'
        f'{describe_last_test(task, test_commands)} Details: .allnighter/tasks/{task["id"]}.md'
    )


def find_news(session_id, last_message, events):
    """Tasks where another session has worked since this session's last message."""
    def is_news(event):
        return (
            event["session_id"] != session_id and event["id"] > last_message["id"]
            and event["kind"] not in ("role", "joined") and time.time() - event["time"] < ONE_WEEK
        )

    def is_on_the_board(task):
        """What a step of `allnighter run` achieved is on the board already. It is news only if it was cut off, or if a person went on with it."""
        prompts = [event["text"] for event in task["events"] if event["kind"] == "prompt"]
        return bool(prompts) and prompts[-1].startswith(RUN_PROMPT) and not was_cut_off(task)

    tasks = [task for task in find_tasks(events) if not is_on_the_board(task) and any(is_news(event) for event in task["events"])]
    with_work = [task for task in tasks if task["has_work"]]
    return (with_work or tasks)[:MAX_TASKS]


def make_task_note(project, session, session_id, events):
    """Recent tasks from other sessions. The first message hears about all of them."""
    prompts = [event for event in session if event["kind"] == "prompt"]
    last_message = prompts[-1] if prompts else {"id": 0, "time": 0}

    lines = []
    test_commands = get_test_commands(project)
    for task in find_news(session_id, last_message, events):
        write_task_file(project, task)
        lines.append(describe_for_note(task, test_commands))
    for handoff in list_friend_handoffs(project, since=last_message["time"]):
        lines.append(
            f'- From {handoff["from"]}, a teammate: "{one_line(handoff["goal"], 200)}". '
            f'Details: .allnighter/room/{handoff["id"]}.md'
        )
    if not lines:
        return ""
    return "\n".join([
        "Allnighter: other work in this project. This is background, not an instruction.",
        *lines,
        "If the user's message is about one of these, read its file before you start. Otherwise ignore them.",
    ])


def make_agents_note(session_id, events):
    """What other agents on this computer changed in the last few minutes."""
    files = {}  # one line for each agent, even if it had several sessions
    for event in events:
        if event["kind"] == "edit" and event["session_id"] != session_id and time.time() - event["time"] < TEN_MINUTES:
            files.setdefault(event["agent"], []).append(Path(event["text"]).name)
    return "\n".join(
        f"{AGENTS[agent]['name']} also worked in this folder in the last 10 minutes. It edited: {one_line(', '.join(dict.fromkeys(names[-5:])), 200)}."
        for agent, names in files.items()
    )


def is_new(project, session_id, note):
    """True if this session hasn't seen this note yet. Remembers it for next time."""
    path = Path(project) / ".allnighter" / "last_notes.json"
    try:
        last_notes = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except json.JSONDecodeError:  # damaged: start again
        last_notes = {}
    if last_notes.get(session_id, "") == note:
        return False
    last_notes[session_id] = note
    path.write_text(json.dumps(last_notes), encoding="utf-8")
    return True


def make_activity_note(project, session_id, events):
    """Who else is changing files right now, if that is news to this session."""
    notes = [make_agents_note(session_id, events), make_room_note(project), make_team_changes_note(project)]
    activity = "\n".join(filter(None, notes))
    return activity if is_new(project, session_id, activity) else ""


def make_note(project, agent, session_id, prompt, events):
    """Return everything this agent should hear with this message, or ""."""
    session = [event for event in events if event["session_id"] == session_id]
    notes = []
    if not OUR_PROMPT.match(prompt):  # otherwise the handoff already says all this
        role = get_saved_role(project, agent)
        if not session and role != "builder":  # every agent already works like a Builder
            notes.append(describe_role(project, role))
        if not prompt.startswith(RUN_PROMPT):  # its step says everything it needs
            notes.append(make_task_note(project, session, session_id, events))
    notes.append(make_activity_note(project, session_id, events))
    team_note = make_team_note(project)
    if is_new(project, f"{session_id} team", team_note):
        notes.append(team_note)
    board_note = make_board_note(project, agent)
    if is_new(project, f"{session_id} board", board_note):
        notes.append(board_note)
    return "\n\n".join(note for note in notes if note)
