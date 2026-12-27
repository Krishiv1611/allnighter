"""What rooms and pull requests have in common: sending and receiving a handoff."""
import re
import time
from pathlib import Path

from lobby.agents import AGENTS
from lobby.code_version import get_code_version, run_git
from lobby.handoff import preview_handoff
from lobby.storage import save_event


def hide_home_folder(text):
    r"""Replace your home folder with ~, because it often contains your name.

    Terminals write it in several ways: C:\Users\me, C:/Users/me or /c/Users/me.
    """
    home = Path.home()
    drive = home.drive.rstrip(":")
    start = rf"(?:{drive}:|/{drive})" if drive else ""
    folders = [re.escape(folder) for folder in home.parts[1:]]
    pattern = start + "".join(rf"[\\/]+{folder}" for folder in folders) + r"(?![\w-])"
    return re.sub(pattern, "~", text, flags=re.IGNORECASE)


def get_branch(project):
    return (run_git(project, "branch", "--show-current") or "").strip()


def has_unshared_code(project):
    """True if a friend can't get all of our code from GitHub yet."""
    uncommitted = run_git(project, "status", "--porcelain")
    unpushed = run_git(project, "log", "--oneline", "@{upstream}..")  # None: never pushed
    return bool(uncommitted) or unpushed is None or bool(unpushed)


def make_shared_handoff(project):
    work = preview_handoff(project)
    return {
        "goal": hide_home_folder("\n".join(work["requests"]))[:2000],
        "text": hide_home_folder(work["text"]),
        "agent": work["events"][-1]["agent"],
        "branch": get_branch(project),
        "code_version": get_code_version(project),
    }


def make_received_text(project, handoff, place, how_to_get_code):
    """Add who it came from, and a warning if our code isn't the same."""
    notes = [f"From {handoff['from']}, a teammate {place}. Branch: {handoff['branch'] or 'unknown'}"]
    if handoff["code_version"] != get_code_version(project):
        notes.append(
            f"Your code is different from theirs. {how_to_get_code} Until you run the tests "
            "yourself, treat everything under PROVEN as OUTDATED."
        )
    return "\n".join(notes) + "\n\n" + handoff["text"]


def save_received_handoff(project, handoff, text):
    (Path(project) / ".lobby" / "handoff.md").write_text(text, encoding="utf-8")

    # Remember the goal, so it stays when this work is handed on again.
    save_event(project, {
        "agent": handoff["agent"] if handoff["agent"] in AGENTS else "claude",
        "session_id": f"received-{time.time()}",
        "kind": "prompt",
        "text": handoff["goal"],
        "output": "",
        "passed": None,
        "code_version": "",
    })
