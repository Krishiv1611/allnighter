"""Two project folders talk to a real room server running on this computer."""
import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from lobby.handoff import CONTINUE_PROMPT, create_handoff
from lobby.room_client import (
    call_room, join_room, leave_room, read_room, save_room_settings, share_handoff, sync_room, take_handoff,
)
from lobby.room_server import create_room, create_room_app
from lobby.setup_project import turn_on
from lobby.storage import save_event

HOOK_FILE = Path(__file__).parent.parent / "lobby" / "hook.py"


def git(folder, *arguments):
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    subprocess.run(["git", *identity, *arguments], cwd=folder, check=True, capture_output=True)


def record(project, kind, text, session="s1", **changes):
    event = {
        "agent": "claude", "session_id": session, "kind": kind, "text": text,
        "output": "", "passed": None, "code_version": "",
    }
    event.update(changes)
    save_event(project, event)


@pytest.fixture
def aman(tmp_path):
    """The host's copy of the project."""
    folder = tmp_path / "aman"
    folder.mkdir()
    git(folder, "init", "-q", "-b", "main")
    (folder / "app.py").write_text("print('hello')\n")
    git(folder, "add", ".")
    git(folder, "commit", "-q", "-m", "start")
    turn_on(folder, ["pytest"], ["claude"])
    return folder


@pytest.fixture
def riya(tmp_path, aman):
    """A friend's copy of the same project."""
    git(tmp_path, "clone", "-q", str(aman), "riya")
    turn_on(tmp_path / "riya", ["pytest"], ["claude"])
    return tmp_path / "riya"


@pytest.fixture
def room(tmp_path, aman):
    database = tmp_path / "room.db"
    code, host_key = create_room(database, "Aman")
    with socket.socket() as free_socket:
        free_socket.bind(("127.0.0.1", 0))
        port = free_socket.getsockname()[1]

    server = uvicorn.Server(uvicorn.Config(create_room_app(database), port=port, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.02)

    address = f"http://127.0.0.1:{port}"
    save_room_settings(aman, address, host_key, "Aman")
    yield {"link": f"{address}/{code}", "server": server}
    server.should_exit = True
    thread.join()


def approve(aman, number):
    call_room(aman, "POST", "/approve", {"number": number})


@pytest.fixture
def riya_in_room(room, aman, riya):
    join_room(riya, room["link"], "Riya", show_number=lambda number: approve(aman, number), wait=0.05)
    return riya


def test_joining_waits_until_the_host_approves(room, aman, riya):
    seen = []

    def show_number(number):
        seen.append(number)
        threading.Timer(0.3, approve, [aman, number]).start()

    join_room(riya, room["link"], "Riya", show_number, wait=0.05)

    assert len(seen[0]) == 4
    assert call_room(riya, "GET", "/room")["me"] == "Riya"


def test_a_broken_link_is_explained(riya):
    with pytest.raises(ValueError, match="link"):
        join_room(riya, "hello", "Riya", print)


def test_a_wrong_code_is_explained(room, riya):
    with pytest.raises(ValueError, match="code isn't right"):
        join_room(riya, room["link"][:-9] + "AAAA-AAAA", "Riya", print)


def test_an_unreachable_room_is_explained(riya):
    save_room_settings(riya, "http://127.0.0.1:9", "key", "Riya")
    with pytest.raises(ValueError, match="same Wi-Fi"):
        call_room(riya, "GET", "/room")


def test_a_friend_can_continue_my_task(aman, riya_in_room):
    record(aman, "prompt", "Add email login")
    number = share_handoff(aman)

    text = take_handoff(riya_in_room, number)

    assert "From Aman" in text
    assert "Add email login" in text
    assert (riya_in_room / ".lobby" / "handoff.md").read_text(encoding="utf-8") == text


def test_the_goal_stays_when_the_friend_hands_it_on(aman, riya_in_room):
    record(riya_in_room, "prompt", "Something unrelated", session="old")
    record(aman, "prompt", "Add email login")
    take_handoff(riya_in_room, share_handoff(aman))
    record(riya_in_room, "prompt", CONTINUE_PROMPT, session="new", agent="codex")

    text = create_handoff(riya_in_room, "claude")
    assert "Add email login" in text
    assert "Something unrelated" not in text


def test_same_code_gives_no_warning_but_different_code_does(aman, riya_in_room):
    record(aman, "prompt", "Add email login")
    assert "Your code is different" not in take_handoff(riya_in_room, share_handoff(aman))

    (aman / "app.py").write_text("print('changed')\n")
    assert "Your code is different" in take_handoff(riya_in_room, share_handoff(aman))


def test_both_people_see_an_overlap(aman, riya_in_room):
    (aman / "app.py").write_text("print('aman')\n")
    (riya_in_room / "app.py").write_text("print('riya')\n")
    sync_room(riya_in_room)
    sync_room(aman)
    sync_room(riya_in_room)

    assert read_room(aman)["overlaps"] == [{"name": "Riya", "branch": "main", "files": ["app.py"]}]
    assert read_room(riya_in_room)["overlaps"][0]["name"] == "Aman"


def test_different_files_are_not_an_overlap(aman, riya_in_room):
    (aman / "app.py").write_text("print('aman')\n")
    (riya_in_room / "other.py").write_text("")
    sync_room(riya_in_room)
    sync_room(aman)
    assert read_room(aman)["overlaps"] == []


def test_the_last_view_stays_when_the_room_goes_offline(room, aman):
    sync_room(aman)
    save_room_settings(aman, "http://127.0.0.1:9", "key", "Aman")
    sync_room(aman)

    state = read_room(aman)
    assert state["online"] is False
    assert state["members"][0]["name"] == "Aman"


def test_leaving_forgets_the_room(aman, riya_in_room):
    sync_room(riya_in_room)
    leave_room(riya_in_room)
    assert read_room(riya_in_room) is None


def send_prompt(project, agent, event_name, message):
    result = subprocess.run(
        [sys.executable, "-S", "-P", str(HOOK_FILE), agent, event_name],
        input=json.dumps({**message, "cwd": str(project)}).encode(), capture_output=True,
    )
    assert result.returncode == 0 and result.stderr == b""
    return result.stdout.decode()


def make_overlap(aman, riya):
    (aman / "app.py").write_text("print('aman')\n")
    (riya / "app.py").write_text("print('riya')\n")
    sync_room(riya)
    sync_room(aman)


def test_the_agent_is_warned_once_about_an_overlap(aman, riya_in_room):
    make_overlap(aman, riya_in_room)
    message = {"session_id": "s1", "prompt": "Change app.py"}

    first = json.loads(send_prompt(aman, "claude", "UserPromptSubmit", message))
    second = send_prompt(aman, "claude", "UserPromptSubmit", message)

    warning = first["hookSpecificOutput"]["additionalContext"]
    assert "Riya" in warning and "app.py" in warning
    assert second == ""


def test_the_agent_hears_about_a_teammate_before_a_clash(aman, riya_in_room):
    # Only Riya has changed app.py so far. Aman's agent should know before it starts.
    (riya_in_room / "app.py").write_text("print('riya')\n")
    sync_room(riya_in_room)
    sync_room(aman)

    answer = json.loads(send_prompt(aman, "claude", "UserPromptSubmit", {"session_id": "s1", "prompt": "hi"}))
    note = answer["hookSpecificOutput"]["additionalContext"]
    assert "Riya, a teammate, is changing: app.py" in note
    assert "already changed" not in note


def test_antigravity_gets_the_warning_in_its_own_format(aman, riya_in_room):
    make_overlap(aman, riya_in_room)
    message = {"conversationId": "s1", "invocationNum": 0, "lastUserInput": "Change app.py"}

    answer = json.loads(send_prompt(aman, "antigravity", "PreInvocation", message))
    assert "Riya" in answer["injectSteps"][0]["systemMessage"]["systemMessage"]


def test_an_old_overlap_is_not_reported(aman, riya_in_room):
    make_overlap(aman, riya_in_room)
    path = aman / ".lobby" / "room_state.json"
    state = json.loads(path.read_text())
    state["time"] -= 3600
    path.write_text(json.dumps(state))

    assert send_prompt(aman, "claude", "UserPromptSubmit", {"session_id": "s1", "prompt": "hi"}) == ""
