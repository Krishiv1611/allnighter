"""Small helpers that several tests use."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from allnighter.git_tools import git
from allnighter.storage import save_event

HOOK_FILE = Path(__file__).parent.parent / "allnighter" / "hook.py"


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
    log = Path(project) / ".allnighter" / "errors.log"
    assert not log.exists(), log.read_text()
    return result.stdout.decode("utf-8")


def read_note(answer):
    """The text that Claude Code or Codex receives."""
    return json.loads(answer)["hookSpecificOutput"]["additionalContext"] if answer else ""


def run_git(folder, *arguments):
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    subprocess.run(["git", *identity, *arguments], cwd=folder, check=True, capture_output=True)


def work_halfway(folder):
    """Edited, new, staged and deleted files, and a commit that was never pushed."""
    (folder / "committed.py").write_text("done = True\n")
    run_git(folder, "add", "committed.py")
    run_git(folder, "commit", "-qm", "not pushed yet")
    (folder / "app.py").write_text("def login():\n    return 'half'\n")
    (folder / "new folder").mkdir()
    (folder / "new folder" / "new é.py").write_text("new = 1\n", encoding="utf-8")
    (folder / "staged.py").write_text("staged = 1\n")
    run_git(folder, "add", "staged.py")
    (folder / "old.py").unlink()


def look_at(folder):
    """Everything about a folder that Allnighter must not change."""
    files = {
        str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*")
        if path.is_file() and ".git" not in path.parts and ".allnighter" not in path.parts
    }
    index = hashlib.sha256((folder / ".git" / "index").read_bytes()).hexdigest()
    return git(folder, "rev-parse", "HEAD"), git(folder, "branch", "--show-current"), index, git(folder, "stash", "list"), files
