"""The switch Autopilot: when it starts the agents, when it waits, and that it never goes round in circles."""
import time
from types import SimpleNamespace

import pytest

from allnighter import autopilot, hack_commands, pilot, web
from allnighter.board import get, put, read_board
from allnighter.cli import main
from allnighter.hack_commands import make_step_text
from allnighter.hackathon import choose_own_step, finish_task, read_tasks, save, share_out_tasks, skip_step, take_next
from allnighter.pilot import Pilot, read_pilot, turn_off, turn_on
from allnighter.sessions import note_session
from tests.test_hackathon import BRIEF, PROPOSED, TASK, WINNERS, attack, prepare
from tests.test_plan_page import FakeWorker, open_app, press, project, see  # noqa: F401 (a fixture)


@pytest.fixture(autouse=True)
def only_claude(monkeypatch):
    monkeypatch.setattr(hack_commands, "list_installed_agents", lambda: ["claude"])


@pytest.fixture
def flight(project, monkeypatch):  # noqa: F811
    """A project with an open task, and Autopilot on. end() ends its run."""
    prepare(project, {**TASK, "person": "me"}, {**TASK, "title": "Another page", "person": "asha"})
    now = {"time": time.time()}
    monkeypatch.setattr(pilot.time, "time", lambda: now["time"])

    class Worker(FakeWorker):
        def start(self, name, commands, if_unfinished=None):
            self.started = commands
            self.log.parent.mkdir(exist_ok=True)
            self.log.write_text("Round 1: build\nSeveral tries in a row changed nothing.\n")
            self.job = {"name": name, "started": now["time"], "ended": None, "result": ""}

        def end(self, result="finished"):
            self.started = None
            self.job.update(ended=now["time"], result=result)

    worker = Worker(project)
    turn_on(project)
    flight = Pilot(project, worker)
    flight.now = now
    return flight


def test_it_starts_by_itself_and_stops_for_good(flight, project):  # noqa: F811
    flight.look()
    assert flight.worker.started == [["run", "--auto", "--hours", "24", "--max-tokens", "3000000"]] and flight.state == "working"
    flight.worker.end()
    turn_off(project)
    flight.now["time"] += 10 ** 6
    flight.look()
    assert (flight.worker.started, flight.state) == (None, "off")


def test_a_run_without_a_result_is_not_repeated_at_once(flight, project):  # noqa: F811
    """This is how tokens were wasted: the same step again and again, with the same end."""
    starts = []
    flight.look()
    for _ in range(int(24 * 3600 / 300)):  # a day, one look every five minutes
        if flight.worker.started:
            starts.append(flight.now["time"])
            flight.worker.end()
        flight.now["time"] += 300
        flight.look()
    pauses = [round((after - before) / 60) for before, after in zip(starts, starts[1:])]
    assert pauses[:4] == [30, 60, 120, 240] and max(pauses) <= 241 and len(starts) < 11


def test_something_new_ends_the_pause(flight, project):  # noqa: F811
    flight.look()
    flight.worker.end()
    flight.now["time"] += 5
    flight.look()
    assert flight.state == "paused" and "tries again" in flight.text and "changed nothing" in flight.text
    put(project, "note/x", {"text": "a note is no reason", "time": 1})
    flight.look()
    assert flight.worker.started is None
    save(project, "tasks", [{**TASK, "title": "A wish of a person"}])
    flight.look()
    assert flight.worker.started


def test_after_a_crash_it_tries_again_soon(flight):
    flight.look()
    flight.worker.end("failed")
    flight.look()
    assert flight.worker.started is None
    flight.now["time"] += 61
    flight.look()
    assert flight.worker.started


def test_the_limit_counts_for_one_day(flight, project):  # noqa: F811
    turn_on(project, tokens=100_000)
    note_session(project, "build", "claude", 60_000)
    flight.look()
    assert flight.worker.started[0][-1] == "40000", "only what is left today"
    flight.worker.end()
    note_session(project, "build", "claude", 39_000)
    flight.look()
    assert flight.state == "limit" and "midnight" in flight.text and flight.worker.started is None


def test_it_waits_for_the_chat_and_for_what_a_person_started(flight):
    flight.look(is_talking=True)
    assert flight.worker.started is None and "chat" in flight.text
    flight.worker.start("check", [["check"]])
    flight.look()
    assert flight.worker.started == [["check"]] and flight.state == "waiting"


def test_nobody_has_to_choose_the_idea_but_everybody_can(project, monkeypatch):  # noqa: F811
    save(project, "brief", BRIEF)
    skip_step(project, "adopt")  # the folder has code already
    save(project, "winners", WINNERS)
    save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "NightNurse"}])
    attack(project, **{PROPOSED["name"]: 50, "NightNurse": 70})
    put(project, "answered", 1)
    turn_on(project)
    flight, start = Pilot(project, FakeWorker(project)), time.time()
    flight.look()
    assert flight.state == "waiting" and "NightNurse" in flight.text and "idea" not in read_board(project)
    monkeypatch.setattr(pilot.time, "time", lambda: start + pilot.DECIDES_AFTER + 5)
    put(project, "vote/me", PROPOSED["name"])
    flight.look()
    assert get(project, "idea")["name"] == PROPOSED["name"], "a vote counts more than the council"


def test_autopilot_never_decides_for_a_team_without_votes():
    board = {"ideas": [{"name": "A"}, {"name": "B"}], "council": {"A": {"total": 90}, "B": {"total": 10}}}
    team = {"asha": {}, "ravi": {}}
    assert pilot.find_favourite(board, {"asha": {}}) == "A" and pilot.find_favourite(board, team) == ""
    assert pilot.find_favourite({**board, "vote/asha": "B"}, team) == "B"
    assert pilot.find_favourite({**board, "vote/asha": "B", "vote/ravi": "A"}, team) == "", "a tie is for people"
    assert pilot.find_favourite({**board, "council": {"A": {"total": 90, "human": 20}, "B": {"total": 10, "human": 20}}}, {}) == "", "nobody builds what a judge forgets"


def test_only_my_tasks(project):  # noqa: F811
    prepare(project, {**TASK, "person": "asha"}, {**TASK, "title": "Mine", "person": "me"})
    assert take_next(project, "me", "claude", mine=True)[1]["title"] == "Mine"
    assert "Mine" in make_step_text(project, "claude", mine=True)
    mine = next(task_id for task_id, task in read_tasks(read_board(project)).items() if task["title"] == "Mine")
    finish_task(project, mine, "works")
    version = "v1"
    assert choose_own_step(read_board(project), version, "me") == "check", "what was built has to work"
    put(project, "check", {"code_version": version, "problems": []})
    assert choose_own_step(read_board(project), version, "me") == "done", "the tasks of others stay theirs"


def test_only_my_tasks_goes_through_the_whole_run(project, monkeypatch):  # noqa: F811
    prepare(project, *({**TASK, "title": title, "person": person} for title, person in (("One", "me"), ("Hers", "asha"), ("Two", "me"))))
    did = []

    def work(project, agent, skip, step, name, mine=False):
        _, task, _ = take_next(project, "me", agent, skip=skip, mine=mine)
        did.append(task["title"])
        finish_task(project, task["id"], "works")
        return {"tokens": 5, "answer": "ok", "failed": False, "out_of_usage": False}

    monkeypatch.setattr(autopilot, "run_agent", work)
    monkeypatch.setattr(autopilot, "run_checks", lambda project: put(project, "check", {"code_version": autopilot.get_code_version(project), "problems": []}) or {})
    monkeypatch.setattr(autopilot, "describe_checks", lambda _: "fine")
    turn_on(project, "mine")
    said = autopilot.run(project, ["claude"], "me", 50, 1, 10 ** 6, auto=True, mine=True)
    assert did == ["One", "Two"] and said == "All tasks with your name are done."


def test_an_automatic_run_ends_where_a_person_is_needed(project):  # noqa: F811
    """Otherwise it holds the project while it waits, and the chat can't change anything."""
    started = time.time()
    turn_on(project)
    assert "Give me the hackathon's page" in autopilot.run(project, ["claude"], "me", 500, 24, 10 ** 6, auto=True)
    assert time.time() - started < 10


def test_the_page_switches_it(project):  # noqa: F811
    prepare(project, TASK)
    worker = FakeWorker(project)
    app = open_app(project, worker)
    assert see(app)["autopilot"]["on"] is False
    press(app, "autopilot", on=True, scope="mine", tokens=500_000, decides=False)
    shown = see(app)["autopilot"]
    assert (shown["on"], shown["scope"], shown["tokens"], shown["decides"], shown["state"]) == (True, "mine", 500_000, False, "waiting")
    press(app, "autopilot", 400, on=True, scope="everything")
    worker.job = {"name": "autopilot", "started": time.time(), "ended": None, "result": ""}
    (project / ".allnighter" / "job.log").write_text("> npm test\n")
    assert see(app)["job"]["doing"] == "Runs the tests"
    press(app, "stop")
    assert read_pilot(project)["on"] is False and worker.job["result"] == "stopped", "Stop means stop, and not only until the next look"


def test_whoever_turns_it_off_can_let_the_agent_finish(project, monkeypatch):  # noqa: F811
    prepare(project, TASK, {**TASK, "title": "Two"})
    worker = FakeWorker(project)
    app, did = open_app(project, worker), []

    def work(project, agent, *_):
        _, task, _ = take_next(project, "me", agent)
        did.append(task["title"])
        worker.job = {"name": "autopilot", "started": time.time(), "ended": None, "result": ""}
        press(app, "autopilot", on=False, finish=True)
        finish_task(project, task["id"], "works")
        return {"tokens": 5, "answer": "ok", "failed": False, "out_of_usage": False}

    monkeypatch.setattr(autopilot, "run_agent", work)
    turn_on(project)
    assert "turned off" in autopilot.run(project, ["claude"], "me", 50, 1, 10 ** 6, auto=True)
    assert len(did) == 1 and worker.job["result"] == "", "its step was not cut off"


def test_the_switch_survives_other_settings(project):  # noqa: F811
    turn_on(project, "win", 1_000_000)
    web.set_role(project, "claude", "builder")
    assert read_pilot(project)["on"] and read_pilot(project)["scope"] == "win"


def test_an_agent_can_switch_it_on_but_not_raise_the_limit(project, monkeypatch, capsys):  # noqa: F811
    monkeypatch.chdir(project)
    monkeypatch.setenv("ALLNIGHTER_AGENT", "claude")
    main(["autopilot", "on", "--mine", "--tokens", "9000000"])
    assert read_pilot(project)["scope"] == "mine" and read_pilot(project)["tokens"] == pilot.TOKENS
    monkeypatch.delenv("ALLNIGHTER_AGENT")
    monkeypatch.delenv("CLAUDECODE", raising=False)
    main(["autopilot", "on", "--tokens", "9000000"])
    assert read_pilot(project)["tokens"] == 9_000_000


def test_a_teammate_who_stops_the_race_is_heard(flight, project):  # noqa: F811
    turn_on(project, "win")
    flight.look()
    assert "--first" in flight.worker.started[0]
    flight.worker.end()
    put(project, "goal", {"rank": 1, "by": "asha", "time": 1})
    put(project, "goal", None)
    flight.now["time"] = time.time() + 10 ** 5
    flight.look()
    assert flight.worker.started and "--first" not in flight.worker.started[0]


def test_tasks_are_shared_out_evenly(project):  # noqa: F811
    prepare(project, {**TASK, "person": "asha"}, *({**TASK, "title": f"Task {number}"} for number in range(3)), {**TASK, "title": "By hand", "by_hand": True})
    assert share_out_tasks(project, ["asha", "ravi"]) == 5, "the three free ones, and two that only people can do"
    tasks = read_tasks(read_board(project)).values()
    people = [task.get("person", "") for task in tasks if not task.get("by_hand")]
    assert sorted(people) == ["asha", "asha", "ravi", "ravi"]
    assert share_out_tasks(project, ["asha", "ravi"]) == 0


def test_autopilot_makes_room_for_what_a_person_lines_up(flight, project):  # noqa: F811
    app = open_app(project, flight.worker)
    flight.look()
    assert "Autopilot finishes its step first" in press(app, "start", what="check")["said"]
    assert "comes first" in autopilot.run(project, ["claude"], "me", 500, 24, 10 ** 6, auto=True)
    flight.worker.end()
    flight.look()
    assert flight.worker.started is None and "lined up" in flight.text
    flight.worker.on_end()
    assert flight.worker.started == [["check"]] and see(app)["line"]["waiting"] == []
    flight.worker.end()
    flight.look()
    assert flight.worker.started[0][:2] == ["run", "--auto"], "it goes on at once, without a pause"
    assert read_pilot(project)["gives_way"] is False


def test_stop_also_stops_what_waits_behind_autopilot(flight, project):  # noqa: F811
    app = open_app(project, flight.worker)
    flight.look()
    press(app, "start", what="check")
    press(app, "stop")
    flight.worker.is_paused = True  # what the real stop() does
    flight.worker.end("stopped"), flight.worker.on_end()
    assert flight.worker.started is None and see(app)["line"]["is_paused"] and not read_pilot(project)["on"]


def test_switched_on_again_in_a_terminal_it_starts_at_once(project, monkeypatch):
    """Somebody switched it off and on again, and it said "It tries again at 21:24" for half an hour."""
    worker = SimpleNamespace(job=None, waiting=[], is_paused=False)
    pilot.turn_on(project)
    ours = pilot.Pilot(project, worker)
    ours.wake = ours.soon = time.time() + 1800
    ours.look()
    assert ours.wake > time.time(), "nothing has changed"
    monkeypatch.setattr(pilot, "find_due", lambda *_: ("", "nothing"))
    pilot.turn_off(project)
    ours.look()
    time.sleep(0.01)
    pilot.turn_on(project)
    ours.look()
    assert ours.wake == ours.soon == 0
