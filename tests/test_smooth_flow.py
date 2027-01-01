"""The team came back with questions, prompts and repairs that were the app's own work. Each test here is one of those moments."""
import json
import time

import pytest

from allnighter import autopilot
from allnighter.board import get, put, read_board
from allnighter.hackathon import add_tasks, finish_task, list_open_tasks, read_tasks, choose_step
from tests.test_hackathon import BRIEF, TASK, prepare, project  # noqa: F401

HOUR = 3600
BIG_TEST = {**TASK, "title": "Compare us on 10 real examples", "kind": "evidence"}


def set_brief(project, gone):
    """gone: the share of the time that is over, in a hackathon of 20 days."""
    now, whole = time.time(), 20 * 24 * HOUR
    put(project, "brief", {**get(project, "brief"), "started": now - gone * whole, "begins": "", "deadline_time": now + (1 - gone) * whole})


# ---------- Tests help the building, and don't hold it up ----------

def test_features_come_before_big_tests_until_most_of_the_time_is_over(project):
    prepare(project)
    set_brief(project, 0.1)
    for key in [key for key in read_board(project) if key.startswith("task/")]:
        put(project, key, None)
    add_tasks(project, [BIG_TEST, {**TASK, "title": "A feature"}, {**BIG_TEST, "title": "Does anybody pay?", "settles": ["pays"]}])
    names = lambda: [task["title"] for task in list_open_tasks(read_board(project), "asha")]  # noqa: E731
    assert names() == ["Does anybody pay?", "A feature", BIG_TEST["title"]], "a doubt about the whole idea can't wait, a big test can"
    set_brief(project, 0.9)
    assert names().index(BIG_TEST["title"]) < names().index("A feature"), "nothing convinces judges like proof, so it doesn't wait for ever"


def test_bugs_are_looked_for_when_everything_is_built_and_before_it_is_measured(project):
    prepare(project)
    set_brief(project, 0.1)
    for key in [key for key in read_board(project) if key.startswith("task/")]:
        put(project, key, None)
    feature, _ = add_tasks(project, [{**TASK, "title": "A feature"}, BIG_TEST])
    put(project, "proof_plan", {"seen": [], "chosen": []})
    put(project, "check", {"code_version": "v1", "problems": ["Missing license"], "person": [], "time": time.time()})
    assert choose_step(read_board(project), "v1") == "build", "a missing license stops nobody"
    put(project, "check", {"code_version": "v1", "problems": ["The tests fail: 3 failed"], "person": [], "time": time.time()})
    assert choose_step(read_board(project), "v1") == "fix", "a broken product does"
    put(project, "check", {"code_version": "v1", "problems": [], "person": [], "time": time.time()})
    finish_task(project, feature, "It works, tried with three files")
    assert choose_step(read_board(project), "v1") == "test"
    put(project, "test", {"code_version": "v1", "looks": {name: {"time": time.time()} for name in ("user", "attacker", "code")}, "round": 1, "begun": 1, "time": time.time(), "serious": 0})
    assert choose_step(read_board(project), "v1") == "build" and [task["title"] for task in list_open_tasks(read_board(project))] == [BIG_TEST["title"]]


# ---------- The limit of a plan ----------

def say_limit(used, resets, status="allowed"):
    window = {"utilization": used, "resetsAt": resets, "status": status}
    return json.dumps({"type": "rate_limit_event", "rate_limit_info": {"status": status, "resetsAt": resets, "rateLimitType": "five_hour", "unifiedWindows": {"five_hour": window}}})


def test_an_agent_goes_on_when_its_limit_really_ends(project):
    soon = time.time() + 2 * HOUR
    autopilot.keep_limits(project, "claude", autopilot.read_limits(f'{say_limit(0.2, soon)}\nnot json "rate_limit_event"\n{say_limit(0.83, soon)}'))
    assert autopilot.load_limits(project)["claude"]["five_hour"]["used"] == 0.83 and not autopilot.find_reset(project, "claude")
    autopilot.keep_limits(project, "claude", autopilot.read_limits(say_limit(1, soon, "rejected")))
    assert autopilot.find_reset(project, "claude") == pytest.approx(soon + 60) and not autopilot.find_reset(project, "antigravity")
    autopilot.keep_limits(project, "claude", autopilot.read_limits(say_limit(1, time.time() - 5, "rejected")))
    assert autopilot.load_limits(project) == {}, "that window has ended"
    assert autopilot.read_limits('{"type": "rate_limit_event", "rate_limit_info": {"new": "words"}}') == {}
