import subprocess

import pytest
from fastapi.testclient import TestClient

from lobby.code_version import get_code_version
from lobby.room_state import write_room
from lobby.setup_project import turn_on
from lobby.storage import save_event
from lobby.web import create_app


@pytest.fixture
def project(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "login.py").write_text("print('login')")
    turn_on(tmp_path, ["pytest"], ["claude"])
    return tmp_path


@pytest.fixture
def browser(project):
    return TestClient(create_app(project), base_url="http://127.0.0.1")


def record(project, kind, text, **changes):
    event = {
        "agent": "claude", "session_id": "s1", "kind": kind, "text": text,
        "output": "", "passed": None, "code_version": "",
    }
    event.update(changes)
    save_event(project, event)


def test_the_page_opens(browser):
    page = browser.get("/")
    assert page.status_code == 200
    assert "Lobby" in page.text


def test_the_page_works_before_anything_is_recorded(browser):
    data = browser.get("/api/project").json()
    assert data["timeline"] == []
    assert data["handoff"] == ""


def test_the_page_shows_the_real_record(project, browser):
    record(project, "prompt", "Add login")
    record(project, "command", "pytest", passed=True, code_version=get_code_version(project))

    data = browser.get("/api/project").json()

    assert data["name"] == project.name
    assert data["requests"] == ["Add login"]
    assert data["tests"][0]["status"] == "Proven"
    assert [event["text"] for event in data["timeline"]] == ["pytest", "Add login"]  # newest first
    assert data["timeline"][0]["agent"] == "Claude Code"
    assert "GOAL" in data["handoff"]


def test_the_proof_updates_when_the_code_changes(project, browser):
    record(project, "prompt", "Add login")
    record(project, "command", "pytest", passed=True, code_version=get_code_version(project))
    (project / "login.py").write_text("print('changed')")

    assert browser.get("/api/project").json()["tests"][0]["status"] == "Outdated"


def test_looking_at_the_page_does_not_write_a_handoff(project, browser):
    record(project, "prompt", "Add login")
    browser.get("/api/project")
    assert not (project / ".lobby" / "handoff.md").exists()


ROOM = {
    "me": "Aman", "is_host": True, "online": True, "problem": "", "time": 0,
    "members": [{"name": "Riya", "is_host": False, "branch": "login", "files": ["login.py"], "last_seen": 0}],
    "requests": [{"name": "Sam", "number": "4821"}],
    "handoffs": [], "overlaps": [],
}


def test_the_page_shows_the_room_even_before_work_starts(project, browser):
    assert browser.get("/api/project").json()["room"] is None
    write_room(project, ROOM)

    room = browser.get("/api/project").json()["room"]
    assert room["requests"][0]["name"] == "Sam"
    assert room["members"][0]["active"] is False  # last seen a long time ago


def test_buttons_explain_problems(browser):
    answer = browser.post("/api/room/approve", json={"number": "4821"}, headers={"X-Lobby": "1"})
    assert answer.status_code == 400
    assert "You aren't in a room" in answer.json()["detail"]


@pytest.mark.parametrize("action", ["approve", "remove", "share"])
def test_other_websites_cannot_press_our_buttons(browser, action):
    # Our page adds the X-Lobby header. Browsers don't let other websites add it.
    assert browser.post(f"/api/room/{action}", json={}).status_code == 403


def test_other_websites_cannot_read_the_record(project):
    # A harmful website could point its own address at this computer.
    stranger = TestClient(create_app(project), base_url="http://evil.example")
    assert stranger.get("/api/project").status_code == 400
