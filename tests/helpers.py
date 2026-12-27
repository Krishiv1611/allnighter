"""Small helpers that several tests use."""
import json
import subprocess
import sys
from pathlib import Path

from lobby.storage import save_event

HOOK_FILE = Path(__file__).parent.parent / "lobby" / "hook.py"


def record(project, kind, text, session="s1", agent="claude", **changes):
    event = {
        "agent": agent, "session_id": session, "kind": kind, "text": text,
        "output": "", "passed": None, "code_version": "",
    }
    event.update(changes)
    return save_event(project, event)


def section(text, title):
    """Return the part of a handoff under one title."""
    return text.split(f"\n{title}\n")[1].split("\n\n")[0]


def run_hook(project, agent, event_name, message):
    """Start the hook as a separate program, like a real agent does."""
    result = subprocess.run(
        [sys.executable, "-S", "-P", str(HOOK_FILE), agent, event_name],
        input=json.dumps({"cwd": str(project), **message}).encode("utf-8"), cwd=project, capture_output=True,
    )
    assert result.returncode == 0 and result.stderr == b""
    log = Path(project) / ".lobby" / "errors.log"
    assert not log.exists(), log.read_text()
    return result.stdout.decode("utf-8")


def read_note(answer):
    """The text that Claude Code or Codex receives."""
    return json.loads(answer)["hookSpecificOutput"]["additionalContext"] if answer else ""
