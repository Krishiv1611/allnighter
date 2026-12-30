"""The button "Go for first place": it starts, goes on, and ends."""
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from allnighter import autopilot, first_place, hackathon
from allnighter.board import add_number, get, put, read_board, say_active
from allnighter.hackathon import add_tasks, choose_step, count_idle_rounds, read_tasks, skip_step
from allnighter.research import save_finding
from allnighter.settings import read_settings
from tests.test_evidence_and_checks import loop, run_stand_in  # noqa: F401 (fixture)
from tests.test_hackathon import TASK, TESTED, prepare, project  # noqa: F401 (fixture)
from tests.test_locks import sync
from tests.test_team import api, both_in_team, no_background  # noqa: F401 (fixtures)


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    """No real agent may start here, and nobody waits."""
    monkeypatch.setattr(autopilot, "find_angles", lambda *_: [])
    monkeypatch.setattr(autopilot, "LOOK_AGAIN", 0.01)
    for module in (autopilot, hackathon):
        monkeypatch.setattr(module, "get_code_version", lambda _: "v1")


def rank(project, place, total, sure=False):
    entry = {"time": time.time(), "rank": place, "of": 9, "total": total}
    put(project, "ranking", {**entry, "code_version": "v1", "sure": sure, "gaps": [], "missing": [], "judges_said": []})
    put(project, "history", [*get(project, "history", []), entry])


def get_ready(project):
    """Everything is built, tested and written, so that only the rank is left."""
    if not get(project, "brief"):  # the loop's fixture did this already
        prepare(project, TASK)
    task_id = next(task_id for task_id, task in read_tasks(read_board(project)).items() if task["title"] == TASK["title"])
    put(project, f"result/{task_id}", {"status": "done", "result": "ok", "time": time.time()})
    for key, value in {"check": {"code_version": "v1", "problems": [], "passed": [], "skipped": []}, "test": TESTED, "video": {"time": 1, "code_version": "v1"},
                       "submission": {"text": "x", "must": {"public repository": "https://github.com/a/b"}, "time": 1}, "final": {"code_version": "v1", "problems": []}, "jury": {"code_version": "v1", "round": 9, "serious": 0, "time": 1}}.items():
        put(project, key, value)
    for step in ("eyes", "evidence", "jury", "test"):
        skip_step(project, step)


def test_it_improves_until_every_score_says_that_we_lead(project, loop, monkeypatch):
    get_ready(project)
    goal = first_place.start_goal(project, "me")
    rank(project, 3, 50)
    assert choose_step(read_board(project), "v1") == "improve", "place 3 is enough only without this button"
    rank(project, 1, 90)
    assert choose_step(read_board(project), "v1") == "improve", "one lucky score isn't a lead"
    rank(project, 1, 90, sure=True)
    looks = []
    monkeypatch.setattr(autopilot, "fetch_everything", lambda _: looks.append(1) or (len(looks) == 3 and first_place.stop_goal(project)))
    assert "for the whole team" in loop["run"](goal=goal)
    assert not loop["names"] and len(looks) >= 3, "while we lead, it only watches, and that costs nothing"
    assert first_place.describe_goal(read_board(project)) is None


def test_the_video_waits_until_nothing_is_left_to_improve(project):
    """It was made after three flat rankings, and then the building went on for three more."""
    get_ready(project)
    put(project, "pace", "thorough")  # the other choices end it earlier
    first_place.start_goal(project, "me")

    def see():
        return choose_step({key: value for key, value in read_board(project).items() if key not in ("video", "submission")}, "v1")

    for _ in range(5):
        rank(project, 4, 70)
        assert see() == "improve"
    for _ in range(2):
        rank(project, 4, 70)
    assert see() == "video", "six flat rankings end it"


def test_a_rival_that_overtakes_us_wakes_it_up(project, loop, monkeypatch):
    get_ready(project)
    goal = first_place.start_goal(project, "me")
    rank(project, 1, 90, sure=True)
    monkeypatch.setattr(autopilot, "fetch_everything", lambda _: rank(project, 2, 80))

    def improve(name):
        add_tasks(project, [{**TASK, "title": "Beat them"}])
        first_place.stop_goal(project)
        return {"tokens": 1, "answer": "ok", "failed": False, "out_of_usage": False}

    loop["agent"] = improve
    loop["run"](goal=goal)
    assert loop["title"] and loop["names"] == ["claude"] and get(project, "improved") > goal


def test_it_does_not_burn_tokens_when_nothing_helps_any_more(project):
    get_ready(project)
    first_place.start_goal(project, "me")
    rank(project, 4, 70)
    for _ in range(6):
        rank(project, 4, 60)
    board = read_board(project)
    assert count_idle_rounds(board) == 6 and choose_step(board, "v1") == "done"
    assert first_place.describe_goal(board)["state"] == "stuck" and "needs a person" in first_place.describe_goal(board)["text"]


def test_the_limits_count_the_chat_and_the_scouts_too(project, loop):
    get_ready(project)
    goal = first_place.start_goal(project, "me")
    rank(project, 1, 90, sure=True)
    add_number(project, "usage/me/claude", 5000)
    threading.Timer(0.3, add_number, [project, "usage/me/antigravity", 1500]).start()
    assert "token limit is reached: 1,500" in loop["run"](goal=goal), "what was used before doesn't count"


def test_numbers_of_agents_that_count_at_once_all_arrive(project):
    counting = [threading.Thread(target=lambda: [add_number(project, "usage/me/claude", 1) for _ in range(20)]) for _ in range(5)]
    [thread.start() for thread in counting], [thread.join() for thread in counting]
    assert get(project, "usage/me/claude") == 100


def test_a_teammate_with_the_old_version_has_to_update_first(both_in_team):
    krish, asha = both_in_team
    for folder in both_in_team:
        prepare(folder, TASK)
    put(asha, "person/asha", {"agents": ["claude"]})  # up to 0.5, nobody told their version
    say_active(asha, "asha", "app")
    sync(krish, asha)
    with pytest.raises(ValueError, match="asha must install the new Allnighter first"):
        first_place.start_goal(krish, "krish")
    put(asha, "person/asha", {"agents": ["claude"], "version": "0.10.0"})
    sync(asha, krish)
    assert first_place.start_goal(krish, "krish")


def test_nobodys_agents_start_without_their_own_yes(both_in_team):
    krish, asha = both_in_team
    for folder in both_in_team:
        prepare(folder, TASK)
    started = []
    worker = SimpleNamespace(job=None, start=lambda name, commands: started.append(commands))
    goal = first_place.start_goal(krish, "krish")
    sync(krish, asha)
    first_place.join_goal(asha, worker)
    assert not started, "krish can't spend asha's tokens"
    first_place.join_by_itself(asha, True, 2, 100_000)
    first_place.join_goal(asha, worker)
    first_place.join_goal(asha, worker)
    assert started == [[["run", "--first", "--hours", "2", "--max-tokens", "100000"]]], "once, so a stopped run doesn't begin again with new limits"
    assert read_settings(asha)["join"]["joined"] == goal and "join" not in str(read_board(asha)), "it stays on asha's laptop"
    first_place.stop_goal(asha)
    sync(asha, krish)
    assert get(krish, "goal") is None, "everybody can stop it for all"
    with pytest.raises(ValueError, match="at most 48 hours"):
        first_place.join_by_itself(asha, True, 100, 1)


def test_another_agent_does_research_while_the_first_one_builds(project, monkeypatch, capsys):
    prepare(project, TASK)
    commands, real = [], autopilot.subprocess.Popen

    def start(command, **options):
        if "research" not in command:
            return real(command, **options)  # Windows ends programs with one of its own
        commands.append(command)
        if len(commands) == 1:
            save_finding(project, "What do parents say?", {"summary": "Parents trust a list"}, "me", "antigravity", "users")
        return real([sys.executable, "-c", "pass" if len(commands) == 1 else "import time; time.sleep(60)"], **options)

    monkeypatch.setattr(autopilot.subprocess, "Popen", start)
    monkeypatch.setattr(autopilot, "find_angles", lambda *_: ["users"])
    night = SimpleNamespace(goal=1, builders=["claude", "antigravity"], working="claude", resting={}, person="me")
    began = time.time()
    with autopilot.scouting(project, night):
        while len(commands) < 2 and time.time() - began < 20:
            time.sleep(0.05)
    assert "Found out beside it: Parents trust a list" in capsys.readouterr().out
    assert commands[0][-2:] == ["--agents", "antigravity"], "never the one that builds"
    assert time.time() - began < 25, "and it ends together with the run"


def test_a_laptop_that_slept_gives_up_what_a_teammate_took(project, monkeypatch):
    monkeypatch.setattr(autopilot, "SLEPT", 0.1)  # so every look seems to come after a long sleep
    monkeypatch.setattr(autopilot, "fetch_everything", lambda _: None)
    monkeypatch.setattr(autopilot, "STEP_TIMEOUT", 1)
    put(project, "claim/abc", "me/claude")
    result, _ = run_stand_in(project, monkeypatch, "time.sleep(2.5); print(json.dumps({'result': 'ok'}))")
    assert result["answer"] == "ok" and result["slept"] > 1, "sleeping isn't the agent's fault, so it gets its time back"
    monkeypatch.setattr(autopilot, "is_lost", lambda _, name: name == "abc")
    began = time.time()
    result, _ = run_stand_in(project, monkeypatch, "time.sleep(30)")
    assert time.time() - began < 15 and result["failed"]


def test_an_agent_stops_when_a_teammate_took_its_step_over(project, monkeypatch):
    """Both went on, and changed the same code. The laptop doesn't have to sleep for that."""
    monkeypatch.setattr(autopilot, "LOOK_FOR_OWNER", 0.3)
    put(project, "claim/abc", "me/claude")
    monkeypatch.setattr(autopilot, "is_lost", lambda _, name: name == "abc")
    began = time.time()
    result, _ = run_stand_in(project, monkeypatch, "time.sleep(30)")
    assert time.time() - began < 15 and result["taken"] and "teammate took this over" in result["answer"]
