"""The newest view of the room, saved as a file.

`allnighter open` writes this file every few seconds. The hook only reads it, so an
agent never has to wait for the network.
"""
import json
import time
from pathlib import Path

from allnighter.shared_handoff import make_received_text

TOO_OLD = 60  # seconds
MAX_HANDOFFS = 3


def state_path(project):
    return Path(project) / ".allnighter" / "room_state.json"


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


def find_overlaps(room, my_files):
    overlaps = []
    for member in room["members"]:
        shared_files = sorted(set(my_files) & set(member["files"]))
        if member["name"] != room["me"] and shared_files:
            overlaps.append({"name": member["name"], "branch": member["branch"], "files": shared_files})
    return overlaps


def make_room_note(project):
    """Tell the agent what teammates are changing, before the work clashes."""
    room = read_room(project)
    return "" if room is None or time.time() - room["time"] > TOO_OLD else describe_changes(room)


def describe_changes(room):
    """The same words for a room and for a team."""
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


# ---------- Handoffs that friends shared ----------

def room_folder(project):
    return Path(project) / ".allnighter" / "room"


def list_friend_handoffs(project, since=0):
    """Prepare handoffs that arrived after a certain time as files an agent can read."""
    if read_room(project) is None or not room_folder(project).exists():
        return []

    saved = [path for path in room_folder(project).glob("*.json") if path.stat().st_mtime > since]
    saved.sort(key=lambda path: int(path.stem), reverse=True)
    handoffs = [json.loads(path.read_text(encoding="utf-8")) for path in saved[:MAX_HANDOFFS]]
    for handoff in handoffs:
        text = make_received_text(project, handoff, "in your room", "Get their branch from GitHub first.")
        (room_folder(project) / f"{handoff['id']}.md").write_text(text, encoding="utf-8")
    return handoffs
