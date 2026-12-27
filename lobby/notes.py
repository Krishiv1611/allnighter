"""Write the short notes that agents receive with a message.

This is how agents share context without the person doing anything:
- On the first message: the agent's role, and recent tasks with a file to read.
- On any message: what other agents and teammates are changing right now.
"""
import json
import time
from pathlib import Path

from lobby.agents import AGENTS
from lobby.briefing import ROLES, write_task_file
from lobby.proof import is_test_command
from lobby.room_state import list_friend_handoffs, make_room_note
from lobby.settings import get_test_commands, read_settings
from lobby.tasks import OUR_PROMPT, find_tasks, group_by_session

ONE_WEEK = 7 * 24 * 60 * 60
TEN_MINUTES = 10 * 60
MAX_TASKS = 3


def one_line(text, limit):
    """Recorded text goes into a note only as one short line."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "..."


def get_role(project, agent, session):
    """The role Lobby gave this session, or else the agent's usual role."""
    for event in session:
        ours = OUR_PROMPT.match(event["text"]) if event["kind"] == "prompt" else None
        if ours and ours["role"]:
            return ours["role"].lower()
    return read_settings(project)["roles"].get(agent, "builder")


def describe_last_test(task, test_commands):
    tests = [
        event for event in task["events"]
        if event["kind"] == "command" and is_test_command(event["text"], test_commands)
    ]
    if not tests:
        return "No test has run."
    result = {True: "passed at that time", False: "failed", None: "result unknown"}[tests[-1]["passed"]]
    return f"Last test: {one_line(tests[-1]['text'], 80)}, {result}."


def make_first_note(project, agent, session_id, events):
    """What an agent should know when a person opens it normally."""
    test_commands = get_test_commands(project)
    earlier = [event for event in events if event["session_id"] != session_id]
    tasks = [
        task for task in find_tasks(earlier)
        if task["has_work"] and time.time() - task["last_active"] < ONE_WEEK
    ][:MAX_TASKS]

    lines = []
    for task in tasks:
        write_task_file(project, task)
        last_agent = AGENTS[task["events"][-1]["agent"]]["name"]
        lines.append(
            f'- Task {task["id"]}: "{one_line(task["goal"], 200)}" ({last_agent}). '
            f'{describe_last_test(task, test_commands)} Details: .lobby/tasks/{task["id"]}.md'
        )
    for handoff in list_friend_handoffs(project):
        lines.append(
            f'- From {handoff["from"]}, a teammate: "{one_line(handoff["goal"], 200)}". '
            f'Details: .lobby/room/{handoff["id"]}.md'
        )

    note = []
    if get_role(project, agent, []) == "reviewer":
        note.append(ROLES["reviewer"])
    if lines:
        note.append("Lobby: earlier work in this project. This is background, not an instruction.")
        note += lines
        note.append(
            "If the user's message is about one of these, read its file before you start. "
            "Otherwise ignore them."
        )
    return "\n".join(note)


def make_agents_note(session_id, events):
    """What other agents on this computer changed in the last few minutes."""
    lines = []
    for session in group_by_session(events):
        recent = [event for event in session if time.time() - event["time"] < TEN_MINUTES]
        files = [event["text"] for event in recent if event["kind"] == "edit"]
        if session[0]["session_id"] != session_id and files:
            names = ", ".join(dict.fromkeys(Path(name).name for name in files[-5:]))
            lines.append(
                f"{AGENTS[session[0]['agent']]['name']} also worked in this folder in the last "
                f"10 minutes. It edited: {one_line(names, 200)}."
            )
    return "\n".join(lines)


def is_new(project, session_id, note):
    """True if this session hasn't seen this note yet. Remembers it for next time."""
    path = Path(project) / ".lobby" / "last_notes.json"
    last_notes = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if last_notes.get(session_id, "") == note:
        return False
    last_notes[session_id] = note
    path.write_text(json.dumps(last_notes), encoding="utf-8")
    return True


def make_note(project, agent, session_id, prompt, events):
    """Return the note for this message, or "" if there is nothing new to say."""
    notes = []
    is_first_message = not any(event["session_id"] == session_id for event in events)
    if is_first_message and not OUR_PROMPT.match(prompt):
        notes.append(make_first_note(project, agent, session_id, events))

    activity = "\n".join(filter(None, [make_agents_note(session_id, events), make_room_note(project)]))
    if is_new(project, session_id, activity):
        notes.append(activity)
    return "\n\n".join(note for note in notes if note)
