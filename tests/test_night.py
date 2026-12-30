"""Simulated nights with a quick clock: what is done in the morning?"""
import time
from datetime import datetime, timezone

import pytest

from allnighter import autopilot, first_place
from allnighter.board import get, put, read_board
from allnighter.code_version import get_code_version
from allnighter.hackathon import HOUR, add_tasks, choose_idea, finish_task, list_due_steps, list_waiting, read_tasks, save, take_next
from tests.test_evidence_and_checks import clock  # noqa: F401
from tests.test_hackathon import BRIEF, PROPOSED, TASK, TESTED, WINNERS, prepare, project  # noqa: F401


def at(hours):
    return datetime.fromtimestamp(time.time() + hours * HOUR, timezone.utc).isoformat()


class World:
    """Agents that need time and tokens, and do their steps."""
    def __init__(self, project, monkeypatch, clock):
        self.project, self.clock, self.log, self.minutes, self.tokens, self.problems = project, clock, [], {}, {}, []
        self.before = lambda step, task: None
        self.begin = clock["now"]
        monkeypatch.setattr(autopilot, "run_agent", self.work)
        monkeypatch.setattr(autopilot, "run_checks", self.check)
        monkeypatch.setattr(autopilot, "run_final_check", self.final)
        monkeypatch.setattr(autopilot, "rank", self.rank)
        monkeypatch.setattr(autopilot, "describe_ranking", lambda _: "ranked")
        monkeypatch.setattr(autopilot, "find_angles", lambda *_: [])
        monkeypatch.setattr(autopilot, "can_answer", lambda _: True)
        monkeypatch.setattr(autopilot, "scan_if_old", lambda _: None)
        monkeypatch.setattr(autopilot, "look_with_fresh_eyes", lambda *_: (_ for _ in ()).throw(RuntimeError("no")))

    def say(self, what):
        self.log.append((round((self.clock["now"] - self.begin) / HOUR, 1), what))

    def check(self, project):
        self.clock["now"] += 60 * self.minutes.get("check", 5)
        self.say("check")
        rows = __import__("allnighter.board", fromlist=["x"]).read_rows(project)
        from allnighter.checks import count_tries
        result = {"time": time.time(), "code_version": get_code_version(project), "problems": self.problems, "passed": [], "skipped": [], "person": [], "pictures": False, "tries": count_tries(rows, self.problems)}
        put(project, "check", result)
        return result

    def final(self, project):
        self.clock["now"] += 300
        self.say("final")
        put(project, "final", {"time": time.time(), "code_version": get_code_version(project), "problems": [], "repairable": [], "tries": {}})
        return get(project, "final")

    def rank(self, project, agents):
        self.clock["now"] += 600
        self.say("rank")
        entry = {"time": time.time(), "rank": 3, "of": 9, "total": 50 + 6 * sum(what == "rank" for _, what in self.log), "code_version": get_code_version(project), "sure": False, "gaps": [], "missing": []}
        put(project, "ranking", entry)
        put(project, "history", [*get(project, "history", []), entry])

    def work(self, _, name, skip, step, title):
        project = self.project
        step, task, owner = take_next(project, "me", name, skip=skip)
        said = self.before(step, task)
        self.clock["now"] += 60 * (said or {}).pop("minutes", self.minutes.get(step, 25)) if said is not None else 60 * self.minutes.get(step, 25)
        self.say(f"{step}{': ' + task['title'] if task else ''}{' FAILED' if said else ''}")
        tokens = self.tokens.get(step, 250_000)
        if said:
            return {"tokens": tokens, "answer": "x", "failed": True, "out_of_usage": False, **said}
        if step == "build":
            (project / f"{task['id']}.py").write_text("x = 1\n")
            finish_task(project, task["id"], "works")
        elif step == "improve":
            add_tasks(project, [{**TASK, "title": f"Improvement {len(self.log)}"}])
        elif step == "plan":
            add_tasks(project, [{**TASK, "first": True}, {**TASK, "title": "Second"}])
        elif step == "evidence":
            put(project, "proof_plan", {"seen": [], "chosen": [], "others": []})
        elif step == "test":
            put(project, "test", {**TESTED, "looks": {look: {"agent": name} for look in TESTED["looks"]}, "time": time.time(), "begun": time.time()})
        elif step == "video":
            put(project, "video", {"time": time.time(), "code_version": get_code_version(project)})
        elif step == "submit":
            put(project, "submission", {"time": time.time(), "text": "x", "must": {"public repository": "https://github.com/a/b"}})
        elif step == "jury":
            put(project, "jury", {"code_version": get_code_version(project), "round": 1, "serious": 0, "time": time.time()})
        elif step == "fix":
            (project / "app.py").write_text(f"x = {len(self.log)}\n")
        return {"tokens": tokens, "answer": "ok", "out_of_usage": False}


@pytest.fixture
def world(project, monkeypatch, clock):  # noqa: F811
    return World(project, monkeypatch, clock)


def test_the_night_goes_on_after_a_person_chose_the_idea(project, world, monkeypatch):  # noqa: F811
    save(project, "brief", {**BRIEF, "deadline": at(30)})
    save(project, "winners", WINNERS)
    put(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other"}])
    put(project, "council", {"SafePlate": {"total": 70, "said": []}, "Other": {"total": 60, "said": []}})
    goal = first_place.start_goal(project, "me")
    begin = world.clock["now"]

    def fetch(_):  # a teammate chooses it on another laptop, 10 minutes later
        if world.clock["now"] - begin > 600 and not get(project, "idea"):
            choose_idea(project, "SafePlate", "asha")
    monkeypatch.setattr(autopilot, "fetch_everything", fetch)
    autopilot.run(project, ["claude"], "me", 500, 8, 3_000_000, goal)
    assert any("build" in what for _, what in world.log)


def test_a_night_for_first_place_leaves_something_for_video_and_form(project, world):  # noqa: F811
    prepare(project, TASK)
    put(project, "brief", {**get(project, "brief"), "started": time.time() - 14 * HOUR, "deadline_time": time.time() + 10 * HOUR})
    goal = first_place.start_goal(project, "me")
    begin = world.clock["now"]
    autopilot.run(project, ["claude"], "me", 500, 12, 3_000_000, goal)
    assert get(project, "submission") and get(project, "video")


def test_the_default_6_hours_end_before_the_last_call(project, world):  # noqa: F811
    prepare(project, TASK)
    put(project, "brief", {**get(project, "brief"), "started": time.time() - 14 * HOUR, "deadline_time": time.time() + 10 * HOUR})
    goal = first_place.start_goal(project, "me")
    world.tokens = {name: 1000 for name in ("build", "improve", "test", "fix")}
    begin = world.clock["now"]
    autopilot.run(project, ["claude"], "me", 500, 6, 3_000_000, goal)
    assert get(project, "submission") and get(project, "video")


def test_the_form_is_written_before_the_deadline_although_steps_are_slow(project, world):  # noqa: F811
    """24 hours, last call 2 hours before the end. The demo is broken and the first video doesn't get finished."""
    prepare(project, TASK)
    put(project, "brief", {**get(project, "brief"), "started": time.time() - 21.9 * HOUR, "deadline_time": time.time() + 2.1 * HOUR})
    [task_id] = [name for name, task in read_tasks(read_board(project)).items() if task["title"] == TASK["title"]]
    finish_task(project, task_id, "works")
    world.problems = ["Demo on a desktop: broken"]
    world.minutes = {"fix": 40, "check": 8}
    slow = lambda step, task: {"minutes": 45, "answer": "It didn't finish in 45 minutes."} if step == "video" else None  # noqa: E731
    world.before = slow
    autopilot.run(project, ["claude", "antigravity"], "me", 500, 8, 9_000_000)
    assert get(project, "submission")


def test_with_20_minutes_left_the_form_comes_first(project):  # noqa: F811
    prepare(project, TASK)
    put(project, "brief", {**get(project, "brief"), "started": time.time() - 23.7 * HOUR, "deadline_time": time.time() + 0.33 * HOUR})
    [task_id] = [name for name, task in read_tasks(read_board(project)).items() if task["title"] == TASK["title"]]
    finish_task(project, task_id, "works")
    assert next(list_due_steps(read_board(project), "v")) == "submit"


def test_one_task_that_always_crashes_the_agent_does_not_cost_the_night(project, world):  # noqa: F811
    prepare(project, *({**TASK, "title": title} for title in ("Poison", "B", "C", "D", "E")))
    world.before = lambda step, task: {"minutes": 3, "answer": "API Error: Claude Code is unable to respond to this request, which appears to violate our Usage Policy"} if task and task["title"] == "Poison" else None
    begin = world.clock["now"]
    autopilot.run(project, ["claude", "antigravity"], "me", 500, 8, 90_000_000)
    done = [task["title"] for task in read_tasks(read_board(project)).values() if task["status"] == "done"]
    assert {*"BCDE"} <= {*done}
    assert any("Poison" in text for text in list_waiting(read_board(project), "v")), "a person hears which task it was"


@pytest.mark.parametrize("days, tokens, words", [(4, 3_000_000, "hours are over"), (0.4, 400_000, "token limit")])
def test_it_waits_for_the_end_only_if_that_is_near_and_tokens_are_left(project, world, days, tokens, words):  # noqa: F811
    prepare(project, TASK)
    put(project, "brief", {**get(project, "brief"), "started": time.time() - 14 * HOUR, "deadline_time": time.time() + days * 24 * HOUR})
    begin = world.clock["now"]
    assert words in autopilot.run(project, ["claude"], "me", 5000, 2, tokens, first_place.start_goal(project, "me"))
    assert world.clock["now"] - begin < 3 * HOUR


def test_an_agent_knows_when_its_session_ends(tmp_path, monkeypatch):
    prompts = []
    monkeypatch.setattr(autopilot, "run_prompt", lambda project, agent, prompt, *_: prompts.append(prompt))
    monkeypatch.setattr(autopilot.time, "time", lambda: 1_800_000_000)
    autopilot.run_agent(tmp_path, "claude", set())
    end, last_call = (time.strftime("%H:%M", time.localtime(1_800_000_000 + minutes * 60)) for minutes in (45, 35))
    assert f"cut off at {end}" in prompts[0] and f"From {last_call} on" in prompts[0]
