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
from allnighter.board import list_values, read_board
from allnighter.briefing import write_task_file
from allnighter.hackathon import make_board_note
from allnighter.proof import is_test_command
from allnighter.roles import describe_role
from allnighter.room_state import list_friend_handoffs, make_room_note
from allnighter.settings import get_saved_role, get_test_commands, write_file
from allnighter.storage import read_events
from allnighter.team_notes import make_team_changes_note, make_team_note
from allnighter.tasks import OUR_PROMPT, OUR_PROMPTS, RUN_PROMPT, TALK_COMMAND, TOGETHER_PROMPT, find_tasks, get_requests, was_cut_off

ONE_WEEK = 7 * 24 * 60 * 60
TEN_MINUTES = 10 * 60
MAX_TASKS = 3
RESULT = "-test.txt"  # how the file of a test's result ends, beside those of a person's messages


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
        return bool(prompts) and prompts[-1].startswith(OUR_PROMPTS) and not was_cut_off(task)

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


# ---------- What a person says while an agent works ----------

def told_folder(project):
    """One file for each message, because several agents can write and read at the same moment."""
    return Path(project) / ".allnighter" / "told"


def may_change_project(project, session):
    """True for a session that does a step, and for an agent that answers a person while nothing else runs."""
    prompts = [event["text"] for event in session if event["kind"] == "prompt"]
    talk = TALK_COMMAND.match(prompts[0]) if prompts else None
    if talk:
        return any(key.endswith(f"/{talk[1]}") and value.get("alone") for key, value in list_values(read_board(project), "talk").items())
    return any(prompt.startswith((RUN_PROMPT, TOGETHER_PROMPT)) for prompt in prompts)


def hear(project, session_id):
    """What the person said to the working agent. It's called after every action, so it must be fast when there is nothing."""
    if not any(told_folder(project).glob("*.txt")) or not may_change_project(project, [event for event in read_events(project) if event["session_id"] == session_id]):
        return ""
    return take_told(project)


def tell_result(project, text):
    """A test in the background has ended, see later.py. No person said it, so it gets another name."""
    path = told_folder(project) / f"{time.time_ns()}{RESULT}"
    path.parent.mkdir(exist_ok=True)
    write_file(path, text)


def take_told(project):
    """Every message that nobody has heard yet, once. Without hooks, such as in Codex before a person approves them, an agent gets them with its next command."""
    lines, results = [], []
    for path in sorted(told_folder(project).glob("*.txt")):
        try:
            text = path.read_text(encoding="utf-8")
            path.unlink()  # before we use it, because only one agent can do that
        except OSError:
            continue  # another agent was faster
        (results if path.name.endswith(RESULT) else lines).append(f"- {text}")
    ended = "\n".join(["Allnighter: this ended in the background.", *results]) if results else ""
    said = "\n".join([
        "Allnighter: the person you work for says this to you right now. If it's about your step, follow it, also if it changes what you planned. "
        'Otherwise save it, so that it isn\'t lost, and go on with your step: allnighter task new --title "..." --done-when "..." --kind feature', *lines,
    ]) if lines else ""
    return "\n\n".join(filter(None, [said, ended]))


def make_note(project, agent, session_id, prompt, events):
    """Return everything this agent should hear with this message, or ""."""
    session = [event for event in events if event["session_id"] == session_id]
    notes = []
    if not OUR_PROMPT.match(prompt):  # otherwise the handoff already says all this
        role = get_saved_role(project, agent)
        if not session and role != "builder":  # every agent already works like a Builder
            notes.append(describe_role(project, role))
        if not prompt.startswith(OUR_PROMPTS):  # its step says everything it needs
            notes.append(make_task_note(project, session, session_id, events))
    notes.append(make_activity_note(project, session_id, events))
    team_note = make_team_note(project)
    if is_new(project, f"{session_id} team", team_note):
        notes.append(team_note)
    board_note = make_board_note(project, agent)
    if is_new(project, f"{session_id} board", board_note):
        notes.append(board_note)
    return "\n\n".join(note for note in notes if note)
