"""What a person starts while something runs waits its turn, and starts by itself."""
import threading
import time

import pytest

from allnighter.board import claim, get, read_board
from allnighter.hackathon import list_open_tasks, take_next
from allnighter.jobs import Worker
from tests.test_hackathon import TASK, prepare, project  # noqa: F401 (fixture)
from tests.test_plan_page import only_claude_is_installed, open_app, press, real_page, see, wait_for, worker  # noqa: F401 (fixtures)


class SlowWorker(Worker):
    """Each job runs until the test ends it."""

    def __init__(self, project):
        super().__init__(project)
        self.begun, self.gates = [], []

    def start(self, name, commands, if_unfinished=None):
        self.log.write_text("", encoding="utf-8")
        assert not self.job or self.job["ended"]
        self.job = {"name": name, "started": time.time(), "ended": None, "result": ""}
        self.begun.append(commands)
        self.gates.append(threading.Event())

    def end(self, result="finished"):
        self.job.update(ended=time.time(), result=result)
        self.on_end()


@pytest.fixture
def slow(project):  # noqa: F811
    prepare(project, *[{**TASK, "title": f"Task {number}", "first": number == 1} for number in (1, 2, 3)])
    return SlowWorker(project)


def id_of(project, title):  # noqa: F811
    return next(key.removeprefix("task/") for key, task in read_board(project).items() if key.startswith("task/") and task["title"] == title)


def names(app):
    return [(item["what"], item["title"]) for item in see(app)["line"]["waiting"]]


def test_everything_runs_in_the_order_it_was_started(project, slow):  # noqa: F811
    app, chosen = open_app(project, slow), id_of(project, "Task 3")
    assert press(app, "start", what="build", agent="claude")["said"] == ""
    assert "waits its turn" in press(app, "start", what="loop", hours=3, tokens=3_000_000)["said"]
    press(app, "start", what="build", agent="claude", task=chosen)
    press(app, "start", what="build", agent="claude"), press(app, "start", what="build", agent="claude")
    assert names(app) == [("loop", ""), ("build", "Task 3"), ("build", ""), ("build", "")] and len(slow.begun) == 1
    for data in ({"what": "loop", "hours": 3, "tokens": 3_000_000}, {"what": "build", "agent": "claude", "task": chosen}):
        assert "waits already" in press(app, "start", 400, **data)["detail"]
    slow.end("failed")  # one that didn't work doesn't hold up the others
    assert slow.begun[1][0][:3] == ["run", "--hours", "3.0"] or slow.begun[1][0][:3] == ["run", "--hours", "3"]
    slow.end()
    assert slow.begun[2] == [["run", "--rounds", "1", "--build", "--task", chosen, "--agents", "claude"]]
    press(app, "line/leave", id=see(app)["line"]["waiting"][0]["id"])
    slow.end(), slow.end()
    assert len(slow.begun) == 4 and names(app) == []


def test_the_task_panel_and_list_share_one_queue_entry(project, slow):
    app, chosen = open_app(project, slow), id_of(project, "Task 1")
    press(app, "start", what="check")
    press(app, "start", what="task", agent="claude", id=chosen)
    assert names(app) == [("task", "Task 1")]
    assert "waits already" in press(app, "start", 400, what="task", agent="claude", id=chosen)["detail"]
    assert "waits already" in press(app, "start", 400, what="build", agent="claude", task=chosen)["detail"]
    slow.end()
    assert slow.begun[1] == [["run", "--rounds", "1", "--mine", "--task", chosen, "--agents", "claude"]]


def test_stop_holds_the_line_until_the_person_goes_on(project, slow):  # noqa: F811
    app = open_app(project, slow)
    press(app, "start", what="check"), press(app, "start", what="rank")
    slow.is_paused = True  # what stop() does first
    slow.end("stopped")
    assert len(slow.begun) == 1 and see(app)["line"]["is_paused"]
    press(app, "line/go")
    assert slow.begun[1] == [["rank"]] and not see(app)["line"]["waiting"]


def test_a_real_job_is_followed_by_the_next_and_not_after_stop(project):  # noqa: F811
    real = Worker(project)
    ended = []
    real.on_end = lambda: ended.append(real.job["result"])
    real.start("check", [["note", "first"]])
    wait_for(lambda: ended == ["finished"])
    assert not real.is_paused
    real.stop()
    assert real.is_paused


def test_a_task_that_is_done_or_taken_meanwhile_is_left_out(project, slow):  # noqa: F811
    app, second, third = open_app(project, slow), id_of(project, "Task 2"), id_of(project, "Task 3")
    press(app, "start", what="check")
    press(app, "start", what="build", agent="claude", task=second), press(app, "start", what="build", agent="claude", task=third), press(app, "start", what="rank")
    press(app, "task/change", id=second, status="done", result="x")
    claim(project, f"claim/{third}", "krish/claude", 600)
    slow.end()
    assert slow.begun[1] == [["rank"]]
    left = see(app)["line"]["left_out"]
    assert left["title"] == "Task 3" and "krish/claude is on it already" in left["why"]
    assert "isn't open" in press(app, "start", 400, what="build", agent="claude", task="nothing")["detail"]


def test_the_line_waits_for_an_agent_in_the_chat(project, slow, monkeypatch):  # noqa: F811
    from allnighter import plan_page

    app = open_app(project, slow)
    press(app, "start", what="check"), press(app, "start", what="rank")
    busy = [True]

    def need_no_talk(*_):
        if busy[0]:
            raise plan_page.Wait("chat")

    monkeypatch.setattr(plan_page, "need_no_talk", need_no_talk)
    slow.end()
    assert len(slow.begun) == 1 and len(see(app)["line"]["waiting"]) == 1
    busy[0] = False
    slow.on_end()  # the chat's agent calls it when it ends
    assert slow.begun[1] == [["rank"]]


def test_the_agent_gets_the_chosen_task_first(project, slow, monkeypatch):  # noqa: F811
    chosen = id_of(project, "Task 3")
    assert list_open_tasks(read_board(project), "me")[0]["title"] == "Task 1"
    monkeypatch.setenv("ALLNIGHTER_TASK", chosen)
    assert [task["title"] for task in list_open_tasks(read_board(project), "me")] == ["Task 3", "Task 1", "Task 2"]
    step, task, owner = take_next(project, "me", "claude", skip=("evidence", "name", "video", "reread", "paper"))
    assert (step, task["title"], owner) == ("build", "Task 3", None) or (step, task["title"], owner) == ("build", "Task 3", "")
    assert get(project, f"claim/{chosen}") == "me/claude"


def test_the_page_puts_things_in_line_with_one_click(project, monkeypatch, tmp_path_factory):  # noqa: F811
    pytest.importorskip("playwright")
    import os

    from allnighter.browser import open_browser
    from allnighter.web import create_app
    from tests.test_shared_keys import serve_app

    prepare(project, *[{**TASK, "title": title, "first": number == 0} for number, title in enumerate(("Emma sees the answer in two taps", "GitHub runs our tests on every push", "Judges can open the code"))])
    slow = SlowWorker(project)
    with open_browser() as browser, serve_app(create_app(project, slow)) as address:
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(8000)
        page.goto(f"{address}/#/build")
        row = page.locator("#task-list li.task", has_text="GitHub runs our tests")
        row.get_by_role("button", name="Build", exact=True).click()
        page.get_by_role("dialog").get_by_role("button", name="Start anyway", exact=True).click()
        page.locator("#job-stop").wait_for()
        assert slow.begun[0][0][3:5] == ["--mine", "--task"]
        page.locator("#task-list li.task", has_text="Judges can open").get_by_role("button", name="Put in line").click()
        page.get_by_role("dialog").get_by_role("button", name="Start anyway", exact=True).click()
        page.get_by_role("button", name="1 waiting").click()
        page.locator("#turns-list", has_text="Build: Judges can open the code").wait_for()
        page.locator("#task-list li.task", has_text="Judges can open").get_by_text("Waits its turn on this laptop").wait_for()
        page.locator("#task-list li.task", has_text="Emma sees").get_by_role("button", name="Put in line").click()
        page.locator("#turns-list li", has_text="Build: Emma sees").wait_for()
        assert page.locator("#turns-list li").count() == 2
        if folder := os.environ.get("PICTURES"):
            page.screenshot(path=f"{folder}/line-wide.png")
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(300)
            page.screenshot(path=f"{folder}/line-phone.png")
        slow.is_paused = True
        slow.end("stopped")
        page.get_by_role("button", name="Go on with these").click()
        page.locator("#turns-list", has_text="Build: Judges").wait_for(state="detached")
        assert len(slow.begun) == 2
        page.locator("#turns-list li", has_text="Build: Emma sees").get_by_role("button", name="Remove").click()
        page.wait_for_function("document.querySelector('#turns').hidden")
