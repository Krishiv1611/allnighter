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

from lobby.agents import read_message
from lobby.code_version import get_code_version
from lobby.proof import is_test_command
from lobby.setup_project import read_settings
from lobby.storage import read_events, save_event


def find_project(folder):
    """Look in this folder and the ones above it for a project that uses Lobby."""
    folder = Path(folder).resolve()
    for possible_project in [folder, *folder.parents]:
        if (possible_project / ".lobby" / "settings.json").exists():
            return possible_project
    return None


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
    data = json.loads(message)
    project = find_project(data.get("cwd") or Path.cwd())
    if project is None:
        return

    event = read_message(agent, event_name, data)
    if event is None or is_repeated_prompt(project, event):
        return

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
    try:
        message = sys.stdin.buffer.read().decode("utf-8")
        record(agent, event_name, message)
    except Exception:
        try:
            log_error()
        except Exception:
            pass  # even a broken log must not stop the agent

    if agent == "antigravity":
        print("{}")  # Antigravity expects JSON back


if __name__ == "__main__":
    main()
