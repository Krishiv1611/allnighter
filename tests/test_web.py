import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from allnighter.code_version import get_code_version
from allnighter.desktop import create_start_app
from allnighter.room_state import write_room
from allnighter.setup_project import turn_on
from allnighter.team_sync import allnighter_file, write_json
from allnighter.web import create_app
from tests.helpers import record


@pytest.fixture
def project(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "login.py").write_text("print('login')")
    turn_on(tmp_path, ["pytest"], ["claude"])
    return tmp_path


@pytest.fixture
def browser(project):
    return TestClient(create_app(project), base_url="http://127.0.0.1")


def test_the_page_opens(browser):
    page = browser.get("/")
    assert page.status_code == 200
    assert "Allnighter" in page.text


def test_the_browser_asks_for_new_files_after_an_update(browser):
    """0.10.1 was installed, and the window still ran the pages of 0.10.0 out of its own memory."""
    for app in (browser, TestClient(create_start_app(), base_url="http://127.0.0.1")):
        for address in ("/", "/static/base.js", "/static/style.css"):
            page = app.get(address)
            assert page.status_code == 200 and page.headers["cache-control"] == "no-cache", address
        unchanged = app.get("/static/style.css", headers={"If-None-Match": page.headers["etag"]})
        assert unchanged.status_code == 304 and unchanged.headers["cache-control"] == "no-cache", "asking costs next to nothing"


def test_the_page_works_before_anything_is_recorded(browser):
    data = browser.get("/api/project").json()
    assert data["tasks"] == [] and data["task"] is None
    assert [agent["last_heard"] for agent in data["agents"]] == [None, None, None]


def test_the_page_shows_the_real_record(project, browser):
    record(project, "prompt", "Add login")
    record(project, "command", "pytest", passed=True, code_version=get_code_version(project))

    data = browser.get("/api/project").json()

    assert data["name"] == project.name
    task = data["task"]
    assert task["requests"] == ["Add login"]
    assert task["tests"][0]["status"] == "Proven"
    assert [event["text"] for event in task["timeline"]] == ["pytest", "Add login"]  # newest first
    assert task["timeline"][0]["agent"] == "Claude Code"
    assert "GOAL" in task["handoff"]


def test_the_page_can_show_another_task(project, browser):
    first = record(project, "prompt", "Add login", session="a")
    record(project, "edit", "login.py", session="a")
    record(project, "prompt", "Fix the footer", session="b")
    record(project, "edit", "footer.py", session="b")

    assert browser.get("/api/project").json()["task"]["requests"] == ["Fix the footer"]
    assert browser.get(f"/api/project?task={first}").json()["task"]["requests"] == ["Add login"]
    assert browser.get("/api/project?task=999").status_code == 404


def test_the_page_shows_which_agents_really_connected(project, browser):
    record(project, "prompt", "Add login", agent="codex")
    record(project, "received", "From a friend", session="r", agent="antigravity")

    agents = {agent["id"]: agent for agent in browser.get("/api/project").json()["agents"]}
    assert agents["codex"]["last_heard"] is not None
    assert agents["claude"]["last_heard"] is None
    assert agents["antigravity"]["last_heard"] is None  # a friend's agent doesn't count


def test_the_page_shows_whether_the_team_is_up_to_date(project, browser):
    assert browser.get("/api/project").json()["team"] is None
    write_json(allnighter_file(project, "team.json"), {"repository": "krish/shop-allnighter", "url": "x", "me": "krish"})
    write_json(allnighter_file(project, "team_state.json"), {"last_saved": 5, "problem": "No internet", "sent": {}})
    team = browser.get("/api/project").json()["team"]
    assert team == {"repository": "krish/shop-allnighter", "last_saved": 5, "problem": "No internet"}


def test_a_role_can_be_set_on_the_page(browser):
    headers = {"X-Allnighter": "1"}
    assert browser.post("/api/role", json={"agent": "codex", "role": "reviewer"}, headers=headers).status_code == 200
    assert browser.get("/api/project").json()["agents"][1]["role"] == "reviewer"
    assert browser.post("/api/role", json={"agent": "codex", "role": "king"}, headers=headers).status_code == 400


def test_the_proof_updates_when_the_code_changes(project, browser):
    record(project, "prompt", "Add login")
    record(project, "command", "pytest", passed=True, code_version=get_code_version(project))
    (project / "login.py").write_text("print('changed')")

    assert browser.get("/api/project").json()["task"]["tests"][0]["status"] == "Outdated"


def test_looking_at_the_page_does_not_write_a_handoff(project, browser):
    record(project, "prompt", "Add login")
    browser.get("/api/project")
    assert not (project / ".allnighter" / "handoff.md").exists()


ROOM = {
    "me": "Aman", "is_host": True, "online": True, "problem": "", "time": 0,
    "members": [{"name": "Riya", "is_host": False, "branch": "login", "files": ["login.py"], "active": False}],
    "requests": [{"name": "Sam", "number": "4821"}],
    "handoffs": [], "overlaps": [],
}


def test_the_page_shows_the_room_even_before_work_starts(project, browser):
    assert browser.get("/api/project").json()["room"] is None
    write_room(project, ROOM)

    room = browser.get("/api/project").json()["room"]
    assert room["requests"][0]["name"] == "Sam"
    assert room["members"][0]["files"] == ["login.py"]


def test_buttons_explain_problems(browser):
    answer = browser.post("/api/room/approve", json={"number": "4821"}, headers={"X-Allnighter": "1"})
    assert answer.status_code == 400
    assert "You aren't in a room" in answer.json()["detail"]


@pytest.mark.parametrize("path", ["role", "room/approve", "room/remove", "room/share"])
def test_other_websites_cannot_press_our_buttons(browser, path):
    # Our page adds the X-Allnighter header. Browsers don't let other websites add it.
    assert browser.post(f"/api/{path}", json={}).status_code == 403


def test_other_websites_cannot_read_the_record(project):
    # A harmful website could point its own address at this computer.
    stranger = TestClient(create_app(project), base_url="http://evil.example")
    assert stranger.get("/api/project").status_code == 400


def test_no_two_scripts_of_the_page_use_the_same_name():
    """All scripts share one space, so the second function with a name silently replaces the first, and a page breaks."""
    static = Path(__file__).parent.parent / "allnighter" / "static"
    scripts = re.findall(r'src="/static/(\w+\.js)"', (static / "index.html").read_text(encoding="utf-8"))
    names = Counter(name for script in scripts for name in re.findall(r"^(?:async )?(?:function|const|let) (\w+)", (static / script).read_text(encoding="utf-8"), re.MULTILINE))
    assert len(names) > 300 and [name for name, count in names.items() if count > 1] == []


def test_every_id_of_the_page_exists_once():
    """Research and People both had a part called "room", so the people of a shared room never appeared."""
    page = (Path(__file__).parent.parent / "allnighter" / "static" / "index.html").read_text(encoding="utf-8")
    ids = Counter(re.findall(r'\sid="([^"]+)"', page))
    assert len(ids) > 200 and [name for name, count in ids.items() if count > 1] == []
