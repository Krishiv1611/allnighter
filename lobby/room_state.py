"""The newest view of the room, saved as a file.

`lobby open` writes this file every few seconds. The hook only reads it, so an
agent never has to wait for the network.
"""
import json
import time
from pathlib import Path

TOO_OLD = 60  # seconds


def state_path(project):
    return Path(project) / ".lobby" / "room_state.json"


def read_room(project):
    """Return the last known view of the room, or None if we aren't in one."""
    path = state_path(project)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def write_room(project, room):
    # Write a second file and swap it in, so the hook never reads half a file.
    path = state_path(project)
    new_path = path.with_suffix(".new")
    new_path.write_text(json.dumps(room), encoding="utf-8")
    new_path.replace(path)


def one_line(text):
    """Text from other computers: keep it short and on one line."""
    return " ".join(text.split())[:120]


def make_overlap_warning(project):
    room = read_room(project)
    if room is None or time.time() - room["time"] > TOO_OLD:
        return ""

    warnings = []
    for overlap in room["overlaps"]:
        files = ", ".join(one_line(name) for name in overlap["files"][:5])
        warnings.append(
            f"{one_line(overlap['name'])}, a teammate, is also changing: {files} "
            f"(branch: {one_line(overlap['branch'])})."
        )
    if warnings:
        warnings.append("The user may want to agree with them before these files change more.")
    return "\n".join(warnings)


def get_new_warning(project, session_id):
    """Return the warning only if this session hasn't seen it yet."""
    warning = make_overlap_warning(project)
    path = Path(project) / ".lobby" / "last_warnings.json"
    last_warnings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    if last_warnings.get(session_id, "") == warning:
        return ""
    last_warnings[session_id] = warning
    path.write_text(json.dumps(last_warnings), encoding="utf-8")
    return warning
