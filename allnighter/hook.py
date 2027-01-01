"""The small program that an agent runs while it works.

The agent sends a message to this program. We save it, and sometimes answer with
a short note. Two rules:
1. Stay fast: only use Python's standard library here, never LangGraph.
2. Never break the agent: if something goes wrong, write it to a log and exit normally.
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

# The agent starts this file directly and skips Python's installed packages,
# which makes it start faster. So we tell Python where the allnighter folder is.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from allnighter.agents import make_answer, make_event, make_refusal, read_message
from allnighter.board import NOT_SHOWN, read_board, renew, say_active, say_done
from allnighter.briefing import split_sections
from allnighter.code_version import get_code_version
from allnighter.hackathon import find_waiting, one_line
from allnighter.locks import RENEW_AFTER, WORK_LASTS, end_turn
from allnighter.notes import get_role, hear, make_activity_note, make_note, may_change_project
from allnighter.proof import is_test_command
from allnighter.reminders import daily_agent_hint
from allnighter.roles import can_edit
from allnighter.secrets_filter import hide_secrets
from allnighter.settings import find_project, get_test_commands, read_settings
from allnighter.storage import read_events, read_first_prompt, save_event
from allnighter.tasks import CONTINUE_PROMPT, NAMES_STEP, OUR_PROMPTS, TALK_PROMPT, split_into_turns
from allnighter.team_sync import fetch_if_old, read_team, start_saving
from allnighter.together import make_edit_note

HEARS = {"claude": ("UserPromptSubmit", "PostToolUse", "PostToolUseFailure"), "codex": ("UserPromptSubmit", "PostToolUse"), "antigravity": ("PreInvocation",)}  # events whose answer reaches the agent
TAKES_A_STEP = re.compile(r"allnighter\S*\s+next\b")  # also "C:\\...\\allnighter.exe" next claude
WAITS = re.compile(r"\b(?:sleep|Start-Sleep(?:\s+-Seconds)?)\s+(?:[2-9]\d|\d{3,})\b|\bseq\s+(?:\d+\s+)?\d{2,}\b.*\bsleep\b", re.DOTALL)  # at least 20 seconds, or a loop
MAY_WAIT = 2  # times in one session. After that it hears how to do it better
ALLNIGHTER_FILE = re.compile(r"\.allnighter[\\/]+(tasks|room)[\\/]+(\d+)\.md")


def get_session(events, session_id):
    return [event for event in events if event["session_id"] == session_id]


def is_repeated_prompt(session, event):
    """Antigravity repeats the request before every model call. We save it once."""
    if event["agent"] != "antigravity":
        return False
    prompts = [earlier["text"] for earlier in session if earlier["kind"] == "prompt"]
    return bool(prompts) and prompts[-1] == hide_secrets(event["text"])


def record_opened_task(project, agent, data):
    """If the agent read a task's file, this session now belongs to that task."""
    tool_input = data.get("tool_input") or data.get("toolCall", {}).get("args", {})
    opened = ALLNIGHTER_FILE.search(json.dumps(tool_input))
    if not opened:
        return

    session_id = data.get("session_id") or data.get("conversationId", "")
    folder, number = opened.groups()
    if folder == "tasks":
        save_event(project, make_event(agent, session_id, "joined", number))
        return

    path = project / ".allnighter" / "room" / f"{number}.md"
    turns = split_into_turns(get_session(read_events(project), session_id))
    has_edited = bool(turns) and any(event["kind"] == "edit" for event in turns[-1])
    if path.exists() and not has_edited:
        text = path.read_text(encoding="utf-8")
        goal = split_sections(text).get("GOAL", "")
        save_event(project, make_event(agent, session_id, "received", goal, text))


def hint_waiting(project, event):
    """One agent sat in 41 loops that only waited for its tests. Said once, because whoever hears it all the time stops to listen."""
    if event["kind"] != "command" or not os.environ.get("ALLNIGHTER_AGENT") or not WAITS.search(event["text"]):
        return ""
    waited = sum(earlier["kind"] == "command" and bool(WAITS.search(earlier["text"])) for earlier in get_session(read_events(project), event["session_id"]))
    return (
        "Allnighter: you wait for a program again and again, and that costs the team its evening. Let it run without you, and go on with the next part of your work: "
        'allnighter later "<what it shows>" --task <your task> -- <command>. You hear how it ends. If nothing else is missing, finish your task now.'
    ) if waited == MAY_WAIT + 1 else ""


def find_outside(project, agent, data):
    """The first file of this edit that isn't in the project. The temporary folder is fine, because agents try things out there."""
    edit = read_message(agent, "PostToolUse", data)  # reads the files' names, as if it had happened already
    allowed = [Path(project).resolve(), Path(tempfile.gettempdir()).resolve()]
    for name in edit["text"].split(", ") if edit and edit["kind"] == "edit" else []:
        path = Path(data.get("cwd") or project, name).resolve()
        if not any(path.is_relative_to(folder) for folder in allowed):
            return name
    return None


def check_edit(project, agent, data):
    """Why this edit isn't allowed, or ""."""
    session = get_session(read_events(project), data.get("session_id") or data.get("conversationId", ""))
    role = get_role(project, agent, session)
    if not can_edit(project, role):
        return f"your role is {role.capitalize()}, so you can't edit files. Report the problem instead."
    # Nobody watches a step that we started. In a session of their own, a person decides what an agent may change.
    prompts = [event["text"] for event in session if event["kind"] == "prompt"]
    outside = find_outside(project, agent, data) if any(prompt.startswith(OUR_PROMPTS) for prompt in prompts) else None
    if outside:
        return f"{outside} is outside this project. Change only files in {project}. To try something out, use the temporary folder."
    if prompts and prompts[0].startswith(TALK_PROMPT) and not may_change_project(project, session) and changes_code(project, agent, data):
        return "another agent changes this project right now. Make a task of it, or pass it on: allnighter tell \"...\""
    return ""


def changes_code(project, agent, data):
    """False if this edit changes only Allnighter's own files, such as the video's story, or something outside the project."""
    edit, home = read_message(agent, "PostToolUse", data), Path(project).resolve()
    paths = [Path(data.get("cwd") or project, name).resolve() for name in edit["text"].split(", ")] if edit else []
    return any(path.is_relative_to(home) and not path.is_relative_to(home / ".allnighter") for path in paths)


def get_lane(project, agent, session_id):
    """An agent that answers in the chat isn't the one that does the step, although both can be Claude."""
    if read_first_prompt(project, session_id).startswith(TALK_PROMPT):
        return f"{agent}+chat"
    # shortcut: a project that is itself a worktree looks the same, so its agent can be shown twice. Remember the folders if somebody works like that.
    return f"{agent}+taken" if (Path(project) / ".git").is_file() else agent  # a folder for a teammate's work, see continue_work


def handle_prompt(project, event):
    events = read_events(project)
    session = get_session(events, event["session_id"])
    if is_repeated_prompt(session, event):
        return make_activity_note(project, event["session_id"], events)

    save_event(project, event)  # first, so a slow network or a problem can't lose the request
    team = read_team(project)
    is_shown = NAMES_STEP in event["text"] or not read_settings(project)["quiet"]  # a step's name is in the plan anyway
    what = one_line(event["text"].rpartition(NAMES_STEP)[2], 100) if is_shown else NOT_SHOWN
    if event["text"].startswith(CONTINUE_PROMPT):
        what = "Goes on with work that had stopped"
    say_active(project, team["me"] if team else "me", get_lane(project, event["agent"], event["session_id"]), what)
    if team:
        start_saving(project)
        fetch_if_old(project)
    if not can_edit(project, get_role(project, event["agent"], [*session, event])):  # then its answer is a review
        save_event(project, make_event(event["agent"], event["session_id"], "role", "reviewer"))
    note = make_note(project, event["agent"], event["session_id"], event["text"], events)
    if event["text"].startswith(OUR_PROMPTS) or os.environ.get("ALLNIGHTER_AGENT"):  # nobody reads along there
        return note
    hint = daily_agent_hint(project, lambda: find_waiting(read_board(project), get_code_version(project)), team["me"] if team else "me")
    return "\n\n".join(filter(None, [note, hint]))


def record(project, agent, event_name, data):
    """Save what happened. Returns a note for the agent, or ""."""
    event = read_message(agent, event_name, data)
    is_edit = event is not None and event["kind"] == "edit"
    if event_name == "PostToolUse" and not is_edit:
        record_opened_task(project, agent, data)
    if event is None:
        return ""
    if event["kind"] == "prompt":
        return handle_prompt(project, event)

    if event["kind"] == "command" and is_test_command(event["text"], get_test_commands(project)):
        event["code_version"] = get_code_version(project)
    save_event(project, event)
    team = read_team(project)
    person = team["me"] if team else "me"
    lane = get_lane(project, agent, event["session_id"])
    if lane != f"{agent}+chat":
        for name in {agent, lane}:
            renew(project, f"{person}/{name}", after=RENEW_AFTER, lasts=WORK_LASTS)  # still busy with its step
    if event_name in ("Stop", "StopFailure"):
        say_done(project, person, lane)
        # The person can have two windows with the same agent, and only one of them does the step.
        if any(earlier["kind"] == "command" and TAKES_A_STEP.search(earlier["text"]) for earlier in get_session(read_events(project), event["session_id"])):
            end_turn(project, agent)
    else:
        say_active(project, person, lane)
    if team:
        start_saving(project, now=event["kind"] == "stopped")
    return hint_waiting(project, event)


def handle(agent, event_name, message):
    """Return what the agent should see, or ""."""
    data = json.loads(message)
    project = find_project(data.get("cwd") or Path.cwd())
    if project is None:
        return make_answer(agent, event_name, "")

    if event_name == "PreToolUse":  # we only receive this for tools that edit files
        problem = check_edit(project, agent, data)
        return make_refusal(agent, problem) if problem else make_answer(agent, event_name, "")

    note = record(project, agent, event_name, data)
    notes = [note]
    if event_name in HEARS[agent]:
        session_id = data.get("session_id") or data.get("conversationId", "")
        notes += [hear(project, session_id), make_edit_note(project, session_id, data.get("cwd") or project)]
    return make_answer(agent, event_name, "\n\n".join(filter(None, notes)))


def log_error():
    import traceback  # only needed when something goes wrong

    project = find_project(Path.cwd())
    if project:
        with open(project / ".allnighter" / "errors.log", "a", encoding="utf-8") as log:
            log.write(traceback.format_exc() + "\n")


def main():
    agent, event_name = sys.argv[1], sys.argv[2]
    try:
        answer = handle(agent, event_name, sys.stdin.buffer.read().decode("utf-8"))
    except Exception:
        answer = make_answer(agent, event_name, "")
        try:
            log_error()
        except Exception:
            pass  # even a broken log must not stop the agent

    if answer:
        sys.stdout.buffer.write(answer.encode("utf-8") + b"\n")


if __name__ == "__main__":
    main()
