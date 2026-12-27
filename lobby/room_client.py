"""Talk to a room: join it, share a handoff, take one, and stay in sync."""
import json
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from lobby.code_version import run_git
from lobby.room_state import read_room, state_path, write_room
from lobby.shared_handoff import get_branch, make_received_text, make_shared_handoff, save_received_handoff

ANSWER_TIMEOUT = 5  # seconds
JOIN_TIMEOUT = 10 * 60


# ---------- Settings: which room this project is in ----------

def settings_path(project):
    return Path(project) / ".lobby" / "room.json"


def save_room_settings(project, address, key, name):
    settings = {"address": address, "key": key, "name": name}
    settings_path(project).write_text(json.dumps(settings), encoding="utf-8")


def read_room_settings(project):
    path = settings_path(project)
    if not path.exists():
        raise ValueError("You aren't in a room. Run: lobby room create, or: lobby room join <link>")
    return json.loads(path.read_text(encoding="utf-8"))


def leave_room(project):
    settings_path(project).unlink(missing_ok=True)
    state_path(project).unlink(missing_ok=True)


# ---------- Sending a request ----------

def send(address, method, path, data=None, key=None):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        response = httpx.request(method, address + path, json=data, headers=headers, timeout=ANSWER_TIMEOUT)
    except (httpx.NetworkError, httpx.TimeoutException):
        raise ValueError("Can't reach the room. Is the host running it, and are you on the same Wi-Fi?")

    if response.status_code == 422:
        raise ValueError("The room didn't accept this. A name can use letters, numbers, spaces and . _ -")
    if response.status_code >= 400:
        raise ValueError(response.json().get("detail", "The room refused this."))
    return response.json()


def call_room(project, method, path, data=None):
    settings = read_room_settings(project)
    return send(settings["address"], method, path, data, settings["key"])


# ---------- Joining ----------

def join_room(project, link, name, show_number, wait=2):
    """Ask to join, show our number, then wait until the host approves us."""
    parts = urlparse(link)
    code = parts.path.strip("/")
    if parts.scheme not in ("http", "https") or not parts.netloc or not code:
        raise ValueError("This isn't a room link. It looks like http://192.168.1.5:8766/7K4M-Q2XD")

    address = f"{parts.scheme}://{parts.netloc}"
    answer = send(address, "POST", "/join", {"code": code, "name": name})
    show_number(answer["number"])

    give_up = time.time() + JOIN_TIMEOUT
    while time.time() < give_up:
        if send(address, "GET", "/me", key=answer["key"])["status"] == "approved":
            save_room_settings(project, address, answer["key"], name)
            return
        time.sleep(wait)
    raise ValueError("The host didn't approve you in time. Please try again.")


# ---------- Handoffs ----------

def share_handoff(project):
    return call_room(project, "POST", "/handoffs", make_shared_handoff(project))["id"]


def take_handoff(project, number):
    handoff = call_room(project, "GET", f"/handoffs/{number}")
    text = make_received_text(project, handoff, "in your room", "Get their branch from GitHub first.")
    save_received_handoff(project, handoff, text)
    return text


# ---------- Staying in sync ----------

def list_changed_names(project):
    """Names of files that were changed but not committed yet."""
    changed = run_git(project, "diff", "--name-only", "--relative", "HEAD") or ""
    new = run_git(project, "ls-files", "--others", "--exclude-standard") or ""
    return sorted(set(changed.splitlines() + new.splitlines()))[:500]


def find_overlaps(room, my_files):
    overlaps = []
    for member in room["members"]:
        shared_files = sorted(set(my_files) & set(member["files"]))
        if member["name"] != room["me"] and shared_files:
            overlaps.append({"name": member["name"], "branch": member["branch"], "files": shared_files})
    return overlaps


def sync_room(project):
    """Tell the room what we're changing, then save what the room looks like."""
    my_files = list_changed_names(project)
    try:
        call_room(project, "POST", "/activity", {"branch": get_branch(project), "files": my_files})
        room = call_room(project, "GET", "/room")
    except ValueError as error:
        last_room = read_room(project) or {"members": [], "requests": [], "handoffs": [], "time": 0}
        write_room(project, {**last_room, "online": False, "problem": str(error), "overlaps": []})
        return

    room.update(online=True, problem="", time=time.time(), overlaps=find_overlaps(room, my_files))
    write_room(project, room)
