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


def make_room_note(project):
    """Tell the agent what teammates are changing, before the work clashes."""
    room = read_room(project)
    if room is None or time.time() - room["time"] > TOO_OLD:
        return ""

    def list_files(files):
        return ", ".join(one_line(name) for name in files[:5])

    notes = [
        f"{one_line(member['name'])}, a teammate, is changing: {list_files(member['files'])} "
        f"(branch: {one_line(member['branch'])})."
        for member in room["members"]
        if member["name"] != room["me"] and member["active"] and member["files"]
    ]
    notes += [
        f"This project and {one_line(overlap['name'])}'s copy have both already changed: {list_files(overlap['files'])}."
        for overlap in room["overlaps"]
    ]
    if notes:
        notes.append("If this task needs one of these files, the user may want to agree with the teammate first.")
    return "\n".join(notes)


def get_new_note(project, session_id):
    """Return the note only if this session hasn't seen it yet."""
    note = make_room_note(project)
    path = Path(project) / ".lobby" / "last_notes.json"
    last_notes = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    if last_notes.get(session_id, "") == note:
        return ""
    last_notes[session_id] = note
    path.write_text(json.dumps(last_notes), encoding="utf-8")
    return note
