"""The small program that an agent runs while it works.

The agent sends a message to this program. We save it and get out of the way.
Two rules:
1. Stay fast: only use Python's standard library here, never LangGraph.
2. Never break the agent: if something goes wrong, write it to a log and exit normally.
"""
import json
import sys
from pathlib import Path

# The agent starts this file directly and skips Python's installed packages,
# which makes it start faster. So we tell Python where the lobby folder is.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lobby.agents import make_answer, read_message
from lobby.code_version import get_code_version
from lobby.proof import is_test_command
from lobby.room_state import get_new_warning
from lobby.setup_project import find_project, read_settings
from lobby.storage import read_events, save_event


def is_repeated_prompt(project, event):
    """Antigravity repeats the request before every model call. We save it once."""
    if event["kind"] != "prompt":
        return False

    earlier_prompts = [
        earlier["text"]
        for earlier in read_events(project)
        if earlier["kind"] == "prompt" and earlier["session_id"] == event["session_id"]
    ]
    return bool(earlier_prompts) and earlier_prompts[-1] == event["text"]


def record(agent, event_name, message):
    """Save the event. Return a note for the agent, or "" if there is none."""
    data = json.loads(message)
    project = find_project(data.get("cwd") or Path.cwd())
    if project is None:
        return ""

    event = read_message(agent, event_name, data)
    if event is None:
        return ""
    if not is_repeated_prompt(project, event):
        save(project, event)
    if event["kind"] == "prompt":
        return get_new_warning(project, event["session_id"])
    return ""


def save(project, event):
    if event["kind"] == "command":
        test_commands = read_settings(project)["test_commands"]
        if is_test_command(event["text"], test_commands):
            event["code_version"] = get_code_version(project)

    save_event(project, event)


def log_error():
    import traceback  # only needed when something goes wrong

    project = find_project(Path.cwd())
    if project:
        with open(project / ".lobby" / "errors.log", "a", encoding="utf-8") as log:
            log.write(traceback.format_exc() + "\n")


def main():
    agent, event_name = sys.argv[1], sys.argv[2]
    note = ""
    try:
        message = sys.stdin.buffer.read().decode("utf-8")
        note = record(agent, event_name, message)
    except Exception:
        try:
            log_error()
        except Exception:
            pass  # even a broken log must not stop the agent

    answer = make_answer(agent, event_name, note)
    if answer:
        print(answer)


if __name__ == "__main__":
    main()
