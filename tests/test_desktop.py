"""The Windows app: its first page, opening and copying projects, and leaving nothing broken behind."""
import json
import os
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from allnighter import cli, desktop, plan_page, setup_project
from allnighter.setup_project import read_projects, remember_project, turn_off, turn_on
from tests.helpers import run_git
from tests.test_hackathon import BRIEF
from tests.test_plan_page import FakeWorker, open_app, press
from tests.test_team import api, both_in_team  # noqa: F401 (fixtures)

pytestmark = pytest.mark.skipif(os.name != "nt", reason="the app is made for Windows")


@pytest.fixture
def start(monkeypatch):
    monkeypatch.setattr(cli, "is_installed", lambda agent: agent == "claude")
    monkeypatch.setattr(desktop, "servers", {})
    app = desktop.create_start_app()
    app.state.port = 8764
    yield TestClient(app, base_url="http://127.0.0.1", headers={"X-Allnighter": "1"})
    for server, _ in desktop.servers.values():
        server.should_exit = True
        server.thread.join(20)


def ask(start, action, expect=200, **data):
    answer = start.post(f"/api/start/{action}", json=data)
    assert answer.status_code == expect, answer.text
    return answer.json()


def test_a_new_folder_becomes_a_project_with_its_own_pages(start, tmp_path):
    folder = tmp_path / "my app"
    folder.mkdir()
    assert ask(start, "open", folder=str(folder)) == {"needs_git": "my app"} and not (folder / ".git").exists()
    address = ask(start, "open", folder=str(folder), start_git=True)["address"]
    assert address.endswith("/?start=8764") and httpx.get(address).status_code == 200
    assert "hook.py" in (folder / ".claude" / "settings.local.json").read_text()

    (folder / "src").mkdir()
    assert ask(start, "open", folder=str(folder / "src"))["address"] == address  # a folder inside it means the same project
    projects = start.get("/api/start").json()["projects"]
    assert [(project["name"], project["is_open"]) for project in projects] == [("my app", True)]
    ask(start, "forget", folder=str(folder))
    assert start.get("/api/start").json()["projects"] == [] and folder.is_dir()


def test_each_hackathon_gets_a_folder_of_its_own(start, tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, "pick_folder", lambda title: str(tmp_path))
    assert ask(start, "new", name="Kiro Hack: 2027!")["address"].endswith("/?start=8764")
    folder = tmp_path / "kiro-hack-2027"
    assert (folder / ".git").is_dir()
    assert "exists already" in ask(start, "new", 400, name="Kiro Hack 2027")["detail"]
    assert "name first" in ask(start, "new", 400, name=" ../ ")["detail"]
    monkeypatch.setattr(desktop, "pick_folder", lambda title: str(folder))
    assert "inside another project" in ask(start, "new", 400, name="Second")["detail"]
    monkeypatch.setattr(desktop, "pick_folder", lambda title: "")  # the person changed their mind
    assert ask(start, "new", name="Third") == {}


def test_a_new_hackathon_gets_the_name_that_the_person_wants(start, tmp_path, monkeypatch):
    made = []
    monkeypatch.setattr(desktop, "pick_folder", lambda title: str(tmp_path))
    monkeypatch.setattr("allnighter.github.sign_in", lambda _: "asha")
    monkeypatch.setattr("allnighter.github.find_repository", lambda _, name: {"full_name": name} if name == "asha/taken" else None)
    monkeypatch.setattr("allnighter.repository.create", lambda project, name: made.append((project, name)))
    monkeypatch.setattr("allnighter.github.find_person", lambda _, name: {"RAVI": "ravi", "krish": "krish"}[name])
    ask(start, "new", name="Kiro Hack 2027", repository="Night Owls", on_github=True, friends="@RAVI, krish")
    assert start.get("/api/start").json()["friends"] == ["ravi", "krish"], "the next hackathon has the same team"
    assert made == [(tmp_path / "Night-Owls", "Night-Owls")] and (tmp_path / "Night-Owls" / ".git").is_dir()
    assert "called taken on GitHub already" in ask(start, "new", 400, name="Kiro", repository="taken", on_github=True)["detail"]
    assert not (tmp_path / "taken").exists(), "problems show up before anything is made"
    assert "isn't a GitHub name" in ask(start, "new", 400, name="Kiro", repository="late", on_github=True, friends="../x")["detail"]
    ask(start, "new", name="Kiro Hack 2027", repository="quiet")
    assert start.get("/api/start").json()["friends"] == ["ravi", "krish"], "a project without GitHub changes nothing"
    assert len(made) == 1 and (tmp_path / "quiet").is_dir(), "without GitHub if the person doesn't want it"

    def fail(*_):
        raise ValueError("GitHub didn't answer in time.")

    monkeypatch.setattr("allnighter.repository.create", fail)
    said = ask(start, "new", 400, name="Kiro", repository="late", on_github=True, friends="")["detail"]
    assert "is ready in" in said and "didn't answer" in said and "page Team" in said


def test_a_folder_that_holds_everything_is_no_project(start, tmp_path, monkeypatch):
    assert "doesn't exist" in ask(start, "open", 400, folder=str(tmp_path / "gone"))["detail"]
    assert "doesn't exist" in ask(start, "open", 400, folder="")["detail"]
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    for folder in (tmp_path, tmp_path.anchor):
        assert "much more than one project" in ask(start, "open", 400, folder=str(folder))["detail"]


def test_a_project_is_copied_from_github(start, tmp_path, monkeypatch):
    commands = []
    monkeypatch.setattr("allnighter.git_tools.git", lambda *arguments, **_: commands.append(arguments))
    monkeypatch.setattr("allnighter.github.accept_invitation", lambda _, name: commands.append(name))
    monkeypatch.setattr(desktop, "pick_folder", lambda title: str(tmp_path))
    for link in ("--upload-pack=calc", "ext::sh -c calc", "https://github.com/owner", "file:///c:/x/y"):
        assert "Paste the project's address" in ask(start, "copy", 400, link=link)["detail"]
    assert ask(start, "copy", link="https://github.com/krish/shop.git") == {"folder": str(tmp_path / "shop")}, "the page opens it next"
    assert commands == ["krish/shop", (str(tmp_path), "clone", "--", "https://github.com/krish/shop.git", str(tmp_path / "shop"))]
    (tmp_path / "shop").mkdir()
    assert "exists already" in ask(start, "copy", 400, link="https://github.com/krish/shop")["detail"]


def test_only_known_tools_are_installed_and_opened(start, monkeypatch):
    commands = []
    monkeypatch.setattr(desktop, "open_terminal", commands.append)
    monkeypatch.setattr(desktop.shutil, "which", lambda program: program)
    ask(start, "install", tool="ffmpeg")
    ask(start, "open-tool", tool="gh")
    assert commands == ["winget install --exact --id Gyan.FFmpeg --source winget", "gh auth login --web --git-protocol https"]
    ask(start, "install", 400, tool="calc & del")
    ask(start, "open-tool", 400, tool="git")
    assert len(commands) == 2


def test_a_missing_tool_is_shown_and_a_new_one_is_noticed(start, tmp_path, monkeypatch):
    import winreg

    monkeypatch.setenv("PATH", str(tmp_path / "old"))
    monkeypatch.setattr(winreg, "QueryValueEx", lambda key, name: (str(tmp_path / "new"), 1))
    state = lambda: {tool["id"]: tool["state"] for tool in start.get("/api/start").json()["tools"]}
    assert state()["ffmpeg"] == "missing"
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "ffmpeg.exe").write_text("")
    assert state()["ffmpeg"] == "ready"


def test_two_clicks_open_a_project_once(start, tmp_path):
    folder = tmp_path / "shop"
    folder.mkdir()
    run_git(folder, "init", "-q")
    with ThreadPoolExecutor(2) as clicks:
        answers = list(clicks.map(lambda _: ask(start, "open", folder=str(folder)), range(2)))
    assert answers[0] == answers[1] and len(desktop.servers) == 1


def test_one_project_that_cannot_be_read_does_not_hide_the_others(start, tmp_path, monkeypatch):
    """The first page stayed empty and said "Allnighter was closed"."""
    for name in ("good", "busy"):
        (tmp_path / name).mkdir()
        remember_project(tmp_path / name)

    def read(folder):
        if folder.endswith("busy"):
            raise sqlite3.OperationalError("database is locked")
        return {"brief": {"name": "Test Hack"}}

    monkeypatch.setattr("allnighter.board.read_board", read)
    assert [(project["name"], project["hackathon"]) for project in start.get("/api/start").json()["projects"]] == [("busy", ""), ("good", "Test Hack")]


def test_the_app_opens_again_while_the_last_window_still_closes(tmp_path, monkeypatch):
    """Its agents need some seconds to stop. Whoever opened Allnighter in that time saw nothing happen, and no reason."""
    opened, closing = [], [True, True, False]

    @contextmanager
    def hold_lock(path, problem):
        if closing.pop(0):
            raise ValueError(problem)
        yield

    monkeypatch.setattr(desktop, "HOME", tmp_path)
    monkeypatch.setattr(desktop, "SECONDS_TO_START", 1)
    monkeypatch.setattr(desktop.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(desktop.sys, "argv", ["allnighter"])
    monkeypatch.setattr("allnighter.git_tools.hold_lock", hold_lock)
    monkeypatch.setattr(desktop, "run_app", lambda: opened.append("a new one"))
    monkeypatch.setattr(desktop, "open_window", opened.append)
    monkeypatch.setattr(desktop, "show_problem", opened.append)
    desktop.main()
    assert opened == ["a new one"]
    closing[:] = [True]
    (tmp_path / "app.address").write_text("http://127.0.0.1:8764")
    desktop.main()
    assert opened[1:] == ["http://127.0.0.1:8764"], "and while it is open, the same one comes to the front"
    (tmp_path / "app.address").unlink()
    closing[:] = [True] * 1000
    monkeypatch.setattr(desktop, "SECONDS_TO_STOP", 0)
    desktop.main()
    assert "in a minute" in opened[2], "nobody waits for ever without a word"


def test_the_window_does_not_use_pages_that_an_older_version_saved(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(desktop, "HOME", tmp_path)
    monkeypatch.setattr(desktop, "find_browser", lambda: "msedge.exe")
    monkeypatch.setattr(desktop.subprocess, "Popen", started.append)
    desktop.open_window("http://127.0.0.1:8764")
    assert f"--disk-cache-dir={tmp_path / 'window' / 'pages'}" in started[0] and "--app=http://127.0.0.1:8764" in started[0]


def test_other_websites_cannot_press_the_buttons(start):
    assert start.post("/api/start/install", json={"tool": "git"}, headers={"X-Allnighter": ""}).status_code == 403
    assert start.get("/api/start", headers={"Host": "evil.example"}).status_code == 400


def test_removing_the_app_leaves_the_users_own_hooks(tmp_path):
    own = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "my-own"}]}]}, "model": "opus"}
    path = tmp_path / ".claude" / "settings.local.json"
    path.parent.mkdir()
    path.write_text(json.dumps(own))
    turn_on(tmp_path, ["pytest"], ["claude", "codex", "antigravity"])
    assert "hook.py" in path.read_text()
    turn_off(tmp_path)
    settings = json.loads(path.read_text())
    assert settings["hooks"]["Stop"] == own["hooks"]["Stop"] and settings["model"] == "opus"
    left = [file for file in tmp_path.rglob("*") if file.is_file() and "hook.py" in file.read_text(errors="replace")]
    assert left == [] and not (tmp_path / ".claude" / "skills" / "allnighter").exists() and (tmp_path / ".allnighter" / "settings.json").exists()


def test_the_last_used_project_comes_first(tmp_path):
    for name in ("a", "b", "a"):
        remember_project(tmp_path / name)
    assert [Path(folder).name for folder in read_projects()] == ["a", "b"]
    setup_project.projects_path().write_text('["a"]\n]', encoding="utf-8")  # two programs wrote at the same moment
    assert read_projects() == []


def test_a_person_agrees_in_the_app_before_the_team_starts(krish, api):
    worker = FakeWorker(krish)
    app = open_app(krish, worker)
    said = press(app, "team/look")["said"]
    assert "krish/shop-allnighter (private on GitHub)" in said and "asha, ravi" in said and "will create this private repository" in said
    assert api.team is None  # only looked at
    press(app, "start", what="team")
    assert worker.started == [["team", "on", "--yes"]]


def test_a_click_opens_a_project_and_leads_back(start, tmp_path):
    pytest.importorskip("playwright")
    import threading

    import uvicorn

    from allnighter.browser import open_browser
    from allnighter.hackathon import save
    from allnighter.web import find_free_port

    turn_on(tmp_path, ["pytest"], [])
    run_git(tmp_path, "init", "-q")
    save(tmp_path, "brief", BRIEF)
    remember_project(tmp_path)
    start.app.state.port = find_free_port(8950)
    server = uvicorn.Server(uvicorn.Config(start.app, port=start.app.state.port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    desktop.wait_until(lambda: server.started)
    try:
        with open_browser() as browser:
            page, errors = browser.new_page(), []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{start.app.state.port}")
            page.get_by_text("Test Hack").wait_for()
            assert page.locator("h1").inner_text() == "Your projects"
            page.get_by_role("button", name="New project").click()
            assert page.get_by_role("button", name="Join my team").is_visible()
            page.get_by_role("button", name="New hackathon").click()
            page.set_viewport_size({"width": 1280, "height": 400})
            page.route("**/api/start/new", lambda route: route.fulfill(status=400, json={"detail": "This name is taken."}))
            page.get_by_label("What is it called?").fill("Kiro")
            page.get_by_role("button", name="Start this hackathon").click()
            page.get_by_text("This name is taken.").wait_for()
            assert 0 <= page.get_by_text("This name is taken.").bounding_box()["y"] < 400, "nobody saw it, because it stood outside of the window"
            names = {
                "https://kiro-hack.devpost.com/rules": "Kiro Hack", "https://lablab.ai/event/night-of-agents": "Night Of Agents", "www.kiro.dev/hackathon": "Kiro",
                "https://events.mlh.io/events/123-menu-hacks": "123 Menu Hacks", "Kiro 2.0": "Kiro 2.0",
            }
            for typed, name in names.items():
                page.locator("#new-name").fill(typed)
                page.locator("#new-name").blur()
                assert page.locator("#new-name").input_value() == name
            sent, address = [], f"http://127.0.0.1:{start.app.state.port}/?start=1"
            page.route("**/api/start/new", lambda route: sent.append(route.request.post_data_json["name"]) or route.fulfill(json={"address": address}))
            page.locator("#new-name").fill("https://kiro-hack.devpost.com/rules")
            page.keyboard.press("Enter")
            page.wait_for_url(f"{address}&link=https%3A%2F%2Fkiro-hack.devpost.com%2Frules")
            assert sent == ["Kiro Hack"], "Enter right after the link works too"
            page.get_by_role("button", name=f"Open: {tmp_path.name}", exact=True).click()
            page.locator("#hack-name", has_text="Test Hack").wait_for()
            page.goto(f"{page.url.split('#')[0].split('&')[0]}&link=https%3A%2F%2Fkiro.dev%2Frules")
            page.locator("#hack-name", has_text="Test Hack").wait_for()
            assert page.locator("#links").input_value() == "https://kiro.dev/rules"
            page.get_by_role("link", name="Projects", exact=True).click()
            page.get_by_role("button", name="Go back to it").wait_for()
            assert errors == []
    finally:
        server.should_exit = True


def test_a_link_is_no_name(start, tmp_path):
    """Many people have only a link. It became a private repository called https-kiro-hack.devpost.com."""
    for link in ("https://kiro-hack.devpost.com", "www.kiro.dev/hack", "kiro.dev/hack"):
        with pytest.raises(ValueError, match="paste the link on the next page"):
            desktop.start_hackathon(link, "", False, "", 1)
