"""The agent's real terminal inside the page. A small program stands in for Claude Code, in a real terminal of Windows."""
import os
import subprocess
import sys
import time

import pytest
from starlette.websockets import WebSocketDisconnect

from allnighter import agent_window, terminal
from allnighter.board import claim, get, put, read_board, say_active
from allnighter.team_sync import fetch_everything, save_for_team
from tests.test_hackathon import TASK, prepare
from tests.test_plan_page import answer, open_app, press, project, real_page, see, wait_for, worker  # noqa: F401 (fixtures)
from tests.test_team import add_login, api, both_in_team, no_background  # noqa: F401 (fixtures)

pytest.importorskip("winpty")
OURS = {"origin": "http://127.0.0.1", "host": "127.0.0.1"}

# It says what it gets, and starts a program of its own, as agents do.
STAND_IN = """
import subprocess, sys
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
print(f"ready {child.pid} नमस्ते <b>&", sys.argv[1:], flush=True)
for line in sys.stdin:
    print("heard", line.strip(), flush=True)
"""


def is_running(number):
    return str(number) in subprocess.run(["tasklist", "/NH", "/FI", f"PID eq {number}"], capture_output=True, text=True).stdout


@pytest.fixture
def agent(tmp_path, monkeypatch):
    """Claude Code is this program now."""
    script = tmp_path / "stand_in.py"
    script.write_text(STAND_IN, encoding="utf-8")
    program = tmp_path / "claude.cmd"
    program.write_text(f'@"{sys.executable}" -X utf8 "{script}" %*\r\n')
    monkeypatch.setattr(agent_window.shutil, "which", lambda name: str(program))


@pytest.fixture
def app(project, worker, agent):  # noqa: F811
    app = open_app(project, worker)
    yield app
    app.app.state.stop_others()


def read_until(socket, words):
    text = ""
    while words not in text:
        text += socket.receive_json()["text"]
    return text


def open_terminal(app, **data):
    return press(app, "open", agent="claude", here=True, **data)["terminal"]


def test_a_person_can_talk_to_the_agent_inside_the_page(app):
    with app.websocket_connect(f"/terminal/{open_terminal(app)}?rows=30&cols=100", headers=OURS) as socket:
        assert "नमस्ते <b>&" in read_until(socket, "&")
        socket.send_json({"rows": 20, "cols": 60})
        socket.send_json({"type": "hello\r"})
        read_until(socket, "heard hello")


@pytest.mark.parametrize("headers", [
    {"origin": "https://evil.example"}, {"origin": "http://127.0.0.1:9999"}, {"origin": "null"}, {}, {"origin": "http://evil.example", "host": "evil.example"},
])
def test_no_other_website_can_type_into_a_terminal(app, headers):
    """A terminal can do everything that the person can. Browsers always say which page asks."""
    name = open_terminal(app)
    with pytest.raises(WebSocketDisconnect), app.websocket_connect(f"/terminal/{name}?rows=30&cols=100", headers={"host": "127.0.0.1", **headers}) as socket:
        socket.receive_json()


def test_the_page_can_start_nothing_but_the_agents(app):
    for data in ({"agent": "cmd.exe"}, {"agent": "calc", "command": "calc"}, {}):
        press(app, "open", 400, here=True, **data)
    with pytest.raises(WebSocketDisconnect), app.websocket_connect("/terminal/claude?rows=30&cols=100", headers=OURS) as socket:
        socket.receive_json()
    assert see(app)["terminals"] == []


def test_ending_a_terminal_ends_everything_that_it_started(app):
    name = open_terminal(app)
    with app.websocket_connect(f"/terminal/{name}?rows=30&cols=100", headers=OURS) as socket:
        child = int(read_until(socket, "&").partition("ready ")[2].split()[0])
        assert is_running(child)
        press(app, "terminal/end", id=name)
        with pytest.raises(WebSocketDisconnect):
            while True:
                socket.receive_json()
    wait_for(lambda: not is_running(child))
    assert see(app)["terminals"] == []


def test_closing_the_app_ends_the_terminals(app):
    with app.websocket_connect(f"/terminal/{open_terminal(app)}?rows=30&cols=100", headers=OURS) as socket:
        child = int(read_until(socket, "&").partition("ready ")[2].split()[0])
    app.app.state.stop_others()
    wait_for(lambda: not is_running(child))


def test_a_page_that_is_loaded_again_gets_the_last_screen(app):
    name = open_terminal(app)
    with app.websocket_connect(f"/terminal/{name}?rows=30&cols=100", headers=OURS) as socket:
        assert socket.receive_json()["again"] is False
        socket.send_json({"type": "first\r"})
        read_until(socket, "heard first")
    [shown] = see(app)["terminals"]
    assert (shown["id"], shown["agent"]) == (name, "claude")
    with app.websocket_connect(f"/terminal/{name}?rows=30&cols=100", headers=OURS) as socket:
        screen = socket.receive_json()
        assert screen["again"] and "heard first" in screen["text"], "the page must not answer old questions of the program"
        socket.send_json({"type": "second\r"})
        read_until(socket, "heard second")


def test_a_terminal_that_nobody_looks_at_ends_only_when_it_is_quiet(app, monkeypatch):
    """A tab was closed. An agent that still works goes on, and one that waits for an answer doesn't stay for ever."""
    monkeypatch.setattr(terminal, "KEEP", 1.5)
    with app.websocket_connect(f"/terminal/{open_terminal(app)}?rows=30&cols=100", headers=OURS) as socket:
        child = int(read_until(socket, "&").partition("ready ")[2].split()[0])
        time.sleep(2)
        assert is_running(child), "somebody is looking"
    wait_for(lambda: not is_running(child))


def test_a_step_is_free_again_when_its_terminal_ends(app, project):  # noqa: F811
    prepare(project, TASK)
    claim(project, "claim/rank", "me/codex", 2700)
    name = open_terminal(app, together=True)
    step = find_claim(project)
    press(app, "terminal/end", id=name)
    wait_for(lambda: not get(project, step))
    assert get(project, "claim/rank") == "me/codex", "and nobody else's"


def test_ending_a_conversation_does_not_free_the_step_of_a_job(app, project, worker):  # noqa: F811
    name = open_terminal(app)
    worker.log.write_text("", encoding="utf-8")
    worker.job = {"name": "step", "started": time.time(), "ended": None, "result": ""}
    claim(project, "claim/rank", "me/claude", 2700)
    press(app, "terminal/end", id=name)
    wait_for(lambda: see(app)["terminals"] == [])
    time.sleep(0.3)
    assert get(project, "claim/rank") == "me/claude"


def find_claim(project):  # noqa: F811
    return next(key for key, value in read_board(project).items() if key.startswith("claim/") and value == "me/claude")


def test_without_the_library_the_agent_opens_in_its_own_window(app, monkeypatch):
    windows = []
    monkeypatch.setattr(agent_window, "open_window", lambda command, folder: windows.append(command))
    press(app, "open", agent="claude")  # the person wants it that way
    monkeypatch.setitem(sys.modules, "winpty", None)
    assert open_terminal(app) == "" and len(windows) == 2


@pytest.mark.skipif(os.name != "nt", reason="needs a terminal of Windows")
def test_the_terminal_in_a_real_browser(project, agent, real_page):  # noqa: F811
    """Type, reload the page, and go on."""
    page = real_page
    page.go("agents")
    page.locator("#agents").get_by_role("button", name="Open Claude Code", exact=True).first.click()
    screen = page.locator("#terminal-screen .xterm-rows")
    page.locator(".xterm-rows", has_text="ready").wait_for()
    page.keyboard.type("hello there")
    page.keyboard.press("Enter")
    page.locator(".xterm-rows", has_text="heard hello there").wait_for()
    page.reload()
    page.locator(".xterm-rows", has_text="heard hello there").wait_for()
    page.locator("#terminal-screen").click()
    page.keyboard.type("again")
    page.keyboard.press("Enter")
    page.locator(".xterm-rows", has_text="heard again").wait_for()
    assert "नमस्ते" in screen.inner_text() and page.locator("#terminal-screen b").count() == 0
    page.keyboard.press("F6")
    assert page.evaluate("document.activeElement.id") == "terminal-hide", "people who use the keyboard can leave it"
    page.keyboard.press("Enter")
    page.locator("#terminal").wait_for(state="hidden")
    page.get_by_role("button", name="Show Claude Code").click()
    page.locator(".xterm-rows", has_text="heard again").wait_for()
    page.get_by_role("button", name="End it").click()
    assert "End this terminal?" in answer(page, "End it")
    page.locator("#terminal").wait_for(state="hidden")
    page.locator("#terminal-show").wait_for(state="hidden")


def test_ending_the_terminal_of_work_that_we_took_over_frees_it(both_in_team, agent, monkeypatch):  # noqa: F811
    """Teammates went on reading that we were at work, and nobody could go on with it."""
    krish, asha = both_in_team
    shared = []
    monkeypatch.setattr(agent_window, "share", shared.append)
    put(krish, "task/t1", {"title": "Add email login", "done_when": "it works", "kind": "feature", "status": "open", "files": [], "order": 1})
    number = add_login(krish)
    save_for_team(krish)
    fetch_everything(asha)
    app = open_app(asha)
    name = open_terminal(app, person="krish", continue_task=number)
    folder = next(iter(asha.parent.glob("asha-krish-*")))
    say_active(folder, "asha", "claude+taken", "Goes on with work that had stopped")
    plan = see(app)
    assert plan["terminals"][0]["folder"] == str(folder) and not [item for item in plan["waiting"] if "folder" in item], "it's open, so it doesn't wait"
    assert get(asha, "claim/t1") == "asha/claude+taken"
    press(app, "terminal/end", id=name)
    wait_for(lambda: not get(asha, "claim/t1") and not get(folder, "claim/t1") and not get(folder, "active/asha/claude+taken"))
    wait_for(lambda: {folder, asha} == {*shared})
    assert [item for item in see(app)["waiting"] if "folder" in item]
    app.app.state.stop_others()
