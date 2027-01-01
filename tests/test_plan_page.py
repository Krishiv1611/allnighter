"""The hackathon's plan on the page: its data, its buttons, the work it starts, and two teammates who use it together."""
import json
import sqlite3
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest
import uvicorn
from fastapi.testclient import TestClient

from allnighter import checks, hack_commands, plan_page, web
from allnighter.board import claim, get, put, read_board, read_rows, say_active
from allnighter.hackathon import add_tasks, add_note, read_begin, save, take_next
from allnighter.jobs import Worker
from allnighter.rival_lists import CLOSED, read_file
from allnighter.settings import read_settings
from allnighter.setup_project import turn_on
from allnighter.tasks import RUN_PROMPT
from allnighter.team_sync import fetch_everything, save_for_team
from allnighter.web import create_app
from tests.helpers import record
from tests.test_hackathon import BRIEF, PROPOSED, TASK, WINNERS, attack, prepare
from tests.test_team import api, both_in_team, sync  # noqa: F401 (fixtures)

IDEAS = [PROPOSED, {**PROPOSED, "name": "NightNurse"}]


@pytest.fixture
def project(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "app.py").write_text("x = 1\n")
    turn_on(tmp_path, ["pytest"], [])
    return tmp_path


class FakeWorker(Worker):
    """Remembers what would run."""
    started = None

    def start(self, name, commands, if_unfinished=None):
        self.started, self.if_unfinished = commands, if_unfinished


@pytest.fixture
def worker(project):
    return FakeWorker(project)


@pytest.fixture(autouse=True)
def only_claude_is_installed(monkeypatch):
    for module in (plan_page, hack_commands):
        monkeypatch.setattr(module, "list_installed_agents", lambda: ["claude"])


def open_app(project, worker=None):
    return TestClient(create_app(project, worker), base_url="http://127.0.0.1", headers={"X-Allnighter": "1"})


def press(app, action, expect=200, **data):
    answer = app.post(f"/api/plan/{action}", json=data)
    assert answer.status_code == expect, answer.text
    return answer.json()


def answer(page, button):
    """Press this button in the page's own small window, and return what the window said."""
    window = page.get_by_role("dialog")
    said = window.inner_text()
    window.get_by_role("button", name=button, exact=True).click()
    window.wait_for(state="hidden")
    return said


def see(app):
    """What the page gets, without what the rules ask of people from the first hour."""
    plan = app.get("/api/plan").json()
    plan["tasks"] = [task for task in plan["tasks"] if task["kind"] != "submit"]
    plan["waiting"] = [item for item in plan["waiting"] if "Open the form" not in item["text"]]
    return plan


# ---------- What the page shows ----------

def test_the_page_starts_with_reading_the_hackathon(project):
    plan = see(open_app(project))
    assert (plan["step"], plan["part"], plan["brief"], plan["has_team"]) == ("read", "read", None, False)
    assert [agent["here"] for agent in plan["agents"]] == [True, False, False]


def test_a_problem_belongs_to_the_step_it_repeats(project):
    prepare(project, {**TASK})
    app = open_app(project)
    press(app, "task/change", id=see(app)["tasks"][0]["id"], status="done")
    assert see(app)["step"] == "check"
    put(project, "check", {"code_version": plan_page.get_code_version(project), "passed": [], "problems": ["it broke"], "skipped": []})
    assert (see(app)["step"], see(app)["part"]) == ("fix", "check")


def test_the_page_shows_who_works_on_what(project):
    prepare(project, TASK)
    app = open_app(project)
    task_id = see(app)["tasks"][0]["id"]
    claim(project, f"claim/{task_id}", "krish/codex", 60)
    assert see(app)["tasks"][0]["holder"] == "krish/codex"


def test_the_page_says_who_did_it(both_in_team, monkeypatch):  # noqa: F811
    """It showed "me the check found: ..." and "The video is on me's laptop"."""
    monkeypatch.setattr(plan_page, "share", lambda project: None)
    krish, _ = both_in_team
    put(krish, "check", {"code_version": "x", "passed": [], "problems": ["it broke"], "skipped": []})
    put(krish, "video", {"seconds": 60, "time": 1, "file": ".allnighter/video/final.mp4", "code_version": "x"})
    plan = see(open_app(krish))
    assert [(event["person"], event["text"]) for event in plan["events"]] == [("krish", "ran the check, and it found: it broke")]
    assert plan["video"]["person"] == "krish"


def test_an_old_file_is_not_shown_as_the_teams_video(project):
    """After another idea, or a newer video by a teammate, the page said "undefined seconds" beside an old file."""
    (project / ".allnighter" / "video").mkdir()
    (project / ".allnighter" / "video" / "final.mp4").write_bytes(b"old")
    app = open_app(project)
    assert "video" not in see(app)["pictures"]
    put(project, "video", {"seconds": 60, "time": 1, "file": ".allnighter/video/final.mp4", "code_version": "x"})
    assert "video" in see(app)["pictures"]


def test_news_that_arrive_while_the_page_is_made_do_no_harm(project, monkeypatch):
    """The page read the board twice. If a note came in between, it said "Not connected"."""
    def read_and_receive(project):
        rows = read_rows(project)
        put(project, "note/late", {"text": "Use blue", "time": 5})
        put(project, "task/late", {**TASK, "status": "open", "order": 5})
        return rows

    monkeypatch.setattr(plan_page, "read_rows", read_and_receive)
    app = open_app(project)
    assert see(app)["notes"] == [] and see(app)["notes"][0]["text"] == "Use blue"


# ---------- The buttons ----------

def test_the_team_votes_and_then_chooses(project):
    save(project, "brief", BRIEF)
    save(project, "ideas", IDEAS)
    app = open_app(project)
    press(app, "vote", name="NightNurse")
    assert see(app)["votes"] == {"me": "NightNurse"}
    assert "No proposed idea" in press(app, "choose", 400, name="Something else")["detail"]
    assert "NightNurse" in see(app)["unchecked"] and "looked for somebody who would pay" in press(app, "choose", 400, name="NightNurse")["detail"]
    attack(project, NightNurse=60)
    press(app, "choose", name="NightNurse")
    assert get(project, "idea")["name"] == "NightNurse"


def test_tasks_can_be_added_given_finished_and_dropped(project):
    prepare(project)
    app = open_app(project)
    press(app, "task", title="Login", done_when="It works", kind="feature")
    task = see(app)["tasks"][0]
    press(app, "task/change", id=task["id"], person="asha", agent="codex")
    press(app, "task/change", id=task["id"], status="done", result="Checked")
    changed = see(app)["tasks"][0]
    assert (changed["person"], changed["agent"], changed["status"], changed["title"]) == ("asha", "codex", "done", "Login")
    press(app, "task/change", id=task["id"], status="dropped")
    assert see(app)["tasks"] == []


def test_a_dropped_task_can_come_back(project):
    prepare(project, TASK)
    app = open_app(project)
    task_id = see(app)["tasks"][0]["id"]
    assert see(app)["dropped"] == []
    press(app, "task/change", id=task_id, status="dropped", result="Dropped by you")
    assert see(app)["tasks"] == [] and [(task["id"], task["result"]) for task in see(app)["dropped"]] == [(task_id, "Dropped by you")]
    press(app, "task/change", id=task_id, status="open", result="")
    assert (see(app)["tasks"][0]["status"], see(app)["tasks"][0]["result"], see(app)["dropped"]) == ("open", "", [])
    put(project, f"task/{task_id}", {**get(project, f"task/{task_id}"), "idea": "An earlier idea"})
    press(app, "task/change", id=task_id, status="dropped")
    assert see(app)["dropped"] == [], "nobody wants the tasks of an idea that we left"


def test_a_person_starts_this_very_task(project, worker):
    """"Build the next task" does what the plan needs first, for example a repair. This button does what it stands on."""
    prepare(project, {**TASK, "title": "Mine", "first": False, "person": "me"}, {**TASK, "title": "That one", "first": False, "agent": "codex"}, {**TASK, "title": "Mine too", "first": False, "person": "me"})
    put(project, "check", {"problems": ["The tests fail"], "passed": [], "skipped": [], "code_version": "x", "time": 1})
    app = open_app(project, worker)
    before_order = {task["id"]: task["order"] for task in see(app)["tasks"]}
    ids = {task["title"]: task["id"] for task in see(app)["tasks"]}
    press(app, "start", what="task", id=ids["That one"], agent="claude")
    assert worker.started == [["run", "--rounds", "1", "--mine", "--task", ids["That one"], "--agents", "claude"]]
    assert {task["id"]: task["order"] for task in see(app)["tasks"]} == before_order, "the order of the other tasks stays the same"
    assert take_next(project, "me", "claude", mine=True)[1]["title"] == "Mine", "order is untouched; --task picks That one"
    worker.started = None
    assert "is on another task: Mine" in press(app, "start", 400, what="task", id=ids["That one"], agent="claude")["detail"]
    press(app, "free", name=ids["Mine"])
    claim(project, f"claim/{ids['Mine']}", "asha/codex", 60)
    assert "asha/codex is on it" in press(app, "start", 400, what="task", id=ids["Mine"], agent="claude")["detail"]
    press(app, "task/change", id=ids["Mine too"], by_hand=True)
    assert "isn't open for an agent" in press(app, "start", 400, what="task", id=ids["Mine too"], agent="claude")["detail"]
    assert worker.started is None


def test_a_teammates_free_task_changes_owner_and_starts(project, worker):
    prepare(project, {**TASK, "title": "First", "first": False, "person": "asha"}, {**TASK, "title": "Second", "first": False, "person": "me"})
    app = open_app(project, worker)
    ids = {task["title"]: task["id"] for task in see(app)["tasks"]}
    before_order = {task["id"]: task["order"] for task in see(app)["tasks"]}
    press(app, "start", what="task", id=ids["First"], agent="claude")
    assert get(project, f"task/{ids['First']}")["person"] == "me"
    assert worker.started == [["run", "--rounds", "1", "--mine", "--task", ids["First"], "--agents", "claude"]]
    assert {task["id"]: task["order"] for task in see(app)["tasks"]} == before_order
    assert any("took over: First (from asha)" in event["text"] for event in see(app)["events"])


def test_a_chosen_task_can_start_before_the_main_path_without_reordering(project, worker):
    prepare(project, {**TASK, "title": "The heart", "first": True, "person": "me"}, {**TASK, "title": "Later", "first": False})
    app = open_app(project, worker)
    before_order = {task["id"]: task["order"] for task in see(app)["tasks"]}
    later = next(task for task in see(app)["tasks"] if task["title"] == "Later")
    press(app, "start", what="task", id=later["id"], agent="claude")
    assert worker.started == [["run", "--rounds", "1", "--mine", "--task", later["id"], "--agents", "claude"]]
    assert {task["id"]: task["order"] for task in see(app)["tasks"]} == before_order


def test_a_person_can_take_a_task_from_the_agents_and_give_it_back(project):
    prepare(project, TASK)
    app = open_app(project)
    task_id = see(app)["tasks"][0]["id"]
    press(app, "task/change", id=task_id, by_hand=True)
    assert see(app)["waiting"][0]["text"].startswith("Main path")
    press(app, "task/change", id=task_id, by_hand=False)
    assert see(app)["waiting"] == []


def test_a_person_can_free_what_a_crashed_agent_holds(project):
    prepare(project, TASK)
    app = open_app(project)
    task_id = see(app)["tasks"][0]["id"]
    claim(project, f"claim/{task_id}", "krish/codex", 60)
    press(app, "free", name=task_id)
    assert see(app)["tasks"][0]["holder"] == ""
    assert claim(project, f"claim/{task_id}", "me/claude", 60) == "me/claude"


@pytest.mark.parametrize("name", ["test-user", "explore-1", "a1b2c3", "video"])
def test_an_agent_that_has_stopped_gives_back_whatever_it_did(project, name):
    """The page knows the step "test" or "build", but the lock belongs to one look or to one task. So the button did nothing for these steps."""
    app = open_app(project)
    claim(project, f"claim/{name}", "asha/claude", 60)
    claim(project, "claim/rank", "asha/antigravity", 60)
    press(app, "free", holder="asha/claude", name="build")
    assert (get(project, f"claim/{name}"), get(project, "claim/rank")) == ("", "asha/antigravity")
    assert "Nobody is doing this" in press(app, "free", 400, holder="asha/claude")["detail"]


def test_a_step_can_be_skipped_on_the_page(project):
    save(project, "brief", BRIEF)
    app = open_app(project)
    press(app, "skip", step="adopt")
    assert (see(app)["step"], see(app)["can_skip"]) == ("hunt", True)
    press(app, "skip", step="hunt")
    press(app, "skip", step="research")
    assert (see(app)["step"], see(app)["can_skip"]) == ("explore", True)
    press(app, "skip", step="explore")
    assert (see(app)["step"], see(app)["can_skip"]) == ("idea", False)


def test_a_person_confirms_a_claim_that_python_cannot_check(project):
    prepare(project)
    app = open_app(project)
    (project / "parents.md").write_text("Two parents used it at dinner.")
    press(app, "evidence", claim="Two parents used it", proof="parents.md")
    item = see(app)["evidence"][0]
    assert not item["verified"] and any("Two parents used it" in item["text"] and item["page"] == "proof" for item in see(app)["waiting"])
    press(app, "evidence/confirm", id=item["id"])
    assert see(app)["evidence"][0]["verified"] and see(app)["waiting"] == []


def test_the_deadline_can_move(project):
    save(project, "brief", BRIEF)
    app = open_app(project)
    press(app, "deadline", deadline="2099-02-01T17:00:00+05:30")
    assert see(app)["brief"]["deadline"] == "2099-02-01T17:00:00+05:30"


@pytest.mark.parametrize("action, data", [
    ("free", {"name": "nothing"}), ("skip", {"step": "read"}), ("skip", {}), ("evidence/confirm", {"id": "nothing"}),
    ("deadline", {"deadline": "tomorrow"}), ("deadline", {"deadline": "2001-01-01T00:00:00+00:00"}),
    ("task", {"title": "Login", "kind": "feature"}), ("task", {"title": "Login", "done_when": "x", "kind": "magic"}),
    ("task/change", {"id": "nothing", "status": "done"}), ("note", {"text": "  "}), ("note", {"text": 5}), ("note", {"text": "x" * 8001}),
    ("role", {"name": "two words", "text": "x"}), ("start", {"what": "rm -rf"}), ("start", {}),
    ("start", {"what": "step", "agent": "codex"}), ("start", {"what": "step", "agent": "claude; rm"}),
    ("start", {"what": "loop", "hours": 1000}), ("start", {"what": "loop", "tokens": "many"}),
    ("start", {"what": "scan", "link": "C:/secret.txt"}), ("start", {"what": "scan", "link": "--help"}),
    ("read", {"agent": "claude", "links": "file:///etc/passwd"}), ("read", {"agent": "claude", "links": "--help"}), ("read", {"agent": "claude"}),
])
def test_wrong_input_is_explained_and_starts_nothing(project, worker, action, data):
    prepare(project)
    assert press(open_app(project, worker), action, 400, **data)["detail"]
    assert worker.started is None


def test_a_new_deadline_does_not_move_the_start(project):
    """The page sends the time in UTC. The rules said only "30 January", which means midnight where the hackathon is."""
    day = time.strftime("%Y-%m-%d", time.localtime(time.time() - 3 * 24 * 3600))
    save(project, "brief", {**BRIEF, "begins": day, "deadline": "2099-01-31T17:00:00+05:30"})
    start = read_begin(get(project, "brief"))
    press(open_app(project), "deadline", deadline="2099-02-01T11:30:00.000Z")
    brief = get(project, "brief")
    assert (brief["deadline"], read_begin(brief)) == ("2099-02-01T17:00:00+05:30", start)


def test_wrong_numbers_are_explained(project, worker):
    prepare(project, TASK)
    app = open_app(project, worker)
    for what in ("loop", "first"):
        assert "as a number" in press(app, "start", 400, what=what, hours="many", tokens="")["detail"]
        press(app, "start", what=what, hours="2", tokens="1e6")
        assert worker.started[0][-1] == "1000000"


def test_the_page_shows_what_the_testers_and_the_jury_found(project):
    look = {"time": 1, "agent": "codex", "summary": "It crashes.", "tried": ["empty: it crashed"], "found": 2, "serious": 1}
    put(project, "test", {"round": 1, "looks": {"code": look, "user": look}, "time": 1, "code_version": "v", "serious": 2, "again": False})
    put(project, "jury", {**look, "code_version": "v", "round": 1})
    plan = open_app(project).get("/api/plan").json()
    assert [item["name"] for item in plan["test"]["looks"]] == ["Used it like a real user", "Read its code and its tests"]
    assert plan["jury"]["summary"] == "It crashes." and plan["repository"] == ""


def test_the_page_names_the_repository(project, monkeypatch):
    names = []
    monkeypatch.setattr(plan_page, "set_name", lambda _, name: names.append(name) or "asha/night-owls is on GitHub now.")
    assert press(open_app(project), "repository", name=" Night Owls ")["said"].startswith("asha/night-owls") and names == ["Night Owls"]


def test_another_agent_hunts_if_the_chosen_one_cannot_use_github(project, worker, monkeypatch):
    monkeypatch.setattr(plan_page, "list_agents", lambda _: ["claude", "codex"])
    press(open_app(project, worker), "start", what="hunt", agent="codex")
    assert worker.started == [["run", "--hunt"]]


@pytest.mark.parametrize("data, commands", [
    ({"what": "step", "agent": "claude"}, [["run", "--rounds", "1", "--agents", "claude"]]),
    ({"what": "loop", "hours": "2.5", "tokens": "90000"}, [["run", "--hours", "2.5", "--max-tokens", "90000"]]),
    ({"what": "check"}, [["check"]]), ({"what": "scan"}, [["scan"]]),
    ({"what": "test"}, [["run", "--test"]]),
    ({"what": "hunt", "agent": "claude"}, [["run", "--hunt", "--agents", "claude"]]),
    ({"what": "scan", "link": "https://hacks.example/showcase"}, [["scan", "--from", "https://hacks.example/showcase"]]),
])
def test_only_fixed_commands_are_started(project, worker, data, commands):
    press(open_app(project, worker), "start", **data)
    assert worker.started == commands


def test_a_page_that_refuses_programs_can_be_pasted(project, worker):
    press(open_app(project, worker), "read", agent="claude", links="https://hack.example\nhttps://hack.example/rules", pasted="Deadline: Sunday")
    pasted = project / ".allnighter" / "pasted.txt"
    assert worker.started == [["read", "https://hack.example", "https://hack.example/rules", str(pasted)], ["run", "--rounds", "1", "--agents", "claude"]]
    assert pasted.read_text() == "Deadline: Sunday"


def test_only_our_own_pictures_can_be_opened(project):
    app = open_app(project)
    (project / ".allnighter" / "check").mkdir()
    (project / ".allnighter" / "check" / "phone.png").write_bytes(b"picture")
    assert app.get("/api/file/phone").content == b"picture"
    for name in ("video", "settings.json", "..%2Fsettings.json", "..%2F..%2Fapp.py"):
        assert app.get(f"/api/file/{name}").status_code == 404


@pytest.mark.parametrize("action", ["start", "stop", "read", "choose", "role", "task/change"])
def test_other_websites_cannot_use_the_plan(project, worker, action):
    stranger = TestClient(create_app(project, worker), base_url="http://127.0.0.1")
    assert stranger.post(f"/api/plan/{action}", json={"what": "check"}).status_code == 403
    assert worker.started is None


def test_pushing_is_on_until_somebody_turns_it_off(project):
    prepare(project)
    app = open_app(project)
    assert see(app)["pushes"]
    press(app, "push", on=False)
    assert not see(app)["pushes"]
    press(app, "push", on=True)
    assert see(app)["pushes"]


@pytest.mark.parametrize("answer, final, state", [
    ("", None, "missing"),
    ("yes, it is live", {}, "said"),  # only words, which nobody can open
    ("https://youtu.be/x", None, "said"),
    ("https://youtu.be/x", {}, "opened"),
    ("Here: https://youtu.be/x. And https://a.example", {}, "said"),  # one of them was never opened
    ("https://youtu.be/x", {"code_version": "older"}, "said"),
    ("https://youtu.be/y", {"problems": ["https://youtu.be/y isn't a video on YouTube"]}, "broken"),
    ("http://localhost:3000", {"problems": ["http://localhost:3000 only works on this laptop. Put it online"]}, "broken"),
])
def test_an_answer_gets_a_tick_only_if_its_link_opened(answer, final, state):
    board = {"brief": {"must": ["video"]}, "submission": {"must": {"video": answer}}}
    if final is not None:
        board["final"] = {"code_version": "v1", "problems": [], "opened": ["https://youtu.be/x"], **final}
    [shown] = plan_page.describe_answers(board, "v1")
    assert (shown["name"], shown["answer"], shown["state"]) == ("video", answer, state)


def test_the_page_says_when_nothing_was_tested(project):
    app = open_app(project)
    (project / ".allnighter" / "settings.json").write_text("{}")
    checks.run_checks(project)
    assert see(app)["check"]["tested"] is False and see(app)["check"]["skipped"]
    (project / ".allnighter" / "settings.json").write_text(json.dumps({"test_commands": ["git --version"]}))
    checks.run_checks(project)
    assert see(app)["check"]["tested"] is True


# ---------- Long work ----------

def wait_for(condition, seconds=20):
    end = time.time() + seconds
    while not condition():
        assert time.time() < end, "It took too long."
        time.sleep(0.05)


def test_work_runs_in_order_and_stops_after_a_failure(project):
    worker = Worker(project)
    worker.start("read", [["note", "first"], ["choose", "no such idea"], ["note", "never"]])
    wait_for(lambda: worker.describe()["ended"])
    assert worker.describe()["result"] == "failed"
    assert "No proposed idea is called" in "\n".join(worker.describe()["lines"])
    assert [note["text"] for key, note in read_board(project).items() if key.startswith("note/")] == ["first"]


def test_a_wish_that_was_stopped_does_not_stay_the_next_step(project):
    """A stopped search for rivals began again with every round, for the whole team."""
    prepare(project, TASK)
    put(project, "hunt", {"time": 5})
    worker = FakeWorker(project)
    press(open_app(project, worker), "start", what="hunt", agent="claude")
    put(project, "hunt", "again")  # what this command does first
    real = Worker(project)
    real.start("hunt", [["choose", "no such idea"]], worker.if_unfinished)
    wait_for(lambda: get(project, "hunt") == {"time": 5})
    assert real.describe()["result"] == "failed" and see(open_app(project))["step"] == "build"


def test_only_one_job_runs_and_it_can_be_stopped(project):
    worker = Worker(project)
    alive = project / "alive.txt"
    code = "import time\nwhile True: open('alive.txt', 'a').write('x'); time.sleep(0.05)"
    worker.start("loop", [["evidence", "run", "runs on", "--hours", "1", "--", sys.executable, "-c", code], ["note", "never"]])
    wait_for(alive.exists)
    with pytest.raises(ValueError, match="already running"):
        worker.start("check", [["check"]])
    claim(project, "claim/build", "me/claude", 60)
    say_active(project, "me", "claude")
    worker.stop()
    wait_for(lambda: worker.describe()["ended"])
    assert worker.describe()["result"] == "stopped"
    assert get(project, "claim/build") == ""  # nobody waits for a stopped agent
    assert not get(project, "active/me/claude")  # and it isn't shown as busy
    size = alive.stat().st_size
    time.sleep(0.4)
    assert alive.stat().st_size == size  # also the program that our program had started
    assert not any(key.startswith("note/") for key in read_board(project))


def test_the_page_names_what_runs_and_not_what_comes_next(project):
    prepare(project, TASK)
    put(project, "proof_plan", None)
    worker = FakeWorker(project)
    app = open_app(project, worker)
    assert see(app)["step"] == "evidence"
    task_id = next(key for key in read_board(project) if key.startswith("task/") and get(project, key)["kind"] == "feature").removeprefix("task/")
    worker.job = {"name": "step", "started": time.time(), "ended": None, "result": ""}
    worker.log.write_text("", encoding="utf-8")
    claim(project, f"claim/{task_id}", "me/claude", 60)
    plan = see(app)
    assert (plan["step"], plan["holder"], plan["job"]["step"]) == ("build", "", "build")


def test_building_can_start_while_a_plan_for_proof_is_missing(project, worker):
    prepare(project, TASK)
    put(project, "proof_plan", None)
    press(open_app(project, worker), "start", what="build", agent="claude")
    assert worker.started == [["run", "--rounds", "1", "--build", "--agents", "claude"]]


def test_a_long_message_arrives_complete_and_a_longer_one_is_refused(project, monkeypatch):
    """The page cut a pasted plan at 4,000 characters without a word."""
    monkeypatch.setattr(plan_page, "Worker", FakeWorker)
    app, text = open_app(project), "Our plan. " * 2000 + "The end."
    assert "31,000 characters, and at most 30,000 fit here. Save it as a file" in press(app, "talk", 400, text="x" * 31_000, agent="claude")["detail"]
    press(app, "talk", text=text, agent="claude")
    assert next(value for key, value in read_board(project).items() if key.startswith("talk/"))["text"] == text
    page = app.get("/").text
    for field in ("talk-text", "topic", "finding"):
        assert "maxlength" not in page.partition(f'id="{field}"')[2].partition(">")[0], "the browser would cut it silently"


def test_two_members_do_not_search_for_rivals_at_once(both_in_team, repositories):  # noqa: F811
    krish, asha = both_in_team
    prepare(krish, TASK)
    claim(krish, "claim/hunt", "krish/claude", 60)
    sync(krish, repositories)
    sync(asha, repositories)
    worker = FakeWorker(asha)
    assert "krish's agent is searching right now" in press(open_app(asha, worker), "start", 400, what="hunt", agent="claude")["detail"]
    assert worker.started is None


def test_proof_needs_words_and_a_place(project):
    app = open_app(project)
    for claim, proof in ((" ", "README.md"), ("It works", " ")):
        assert "what it shows" in press(app, "evidence", 400, claim=claim, proof=proof)["detail"]
    assert see(app)["evidence"] == []


def test_a_problem_with_a_file_is_explained(project, monkeypatch):
    def fail(*_):
        raise PermissionError(13, "Another program uses this file")

    monkeypatch.setattr(plan_page, "open_from_page", fail)
    assert "Another program uses this file" in press(open_app(project), "open", 400, agent="claude")["detail"]


def test_what_was_stopped_is_not_shown_as_busy_and_the_rest_still_is(project):
    """A stopped search stood on every teammate's page for 12 more minutes, and stopping a step hid the searches that went on."""
    lanes = ("claude", "claude+scout-1a", "claude+chat", "claude+research-2b")
    for beside, ended in (("", lanes[:2]), ("chat", lanes[2:3]), ("research", lanes[3:])):
        for lane in lanes:
            put(project, f"active/me/{lane}", False)
            say_active(project, "me", lane, "something")
        worker = Worker(project, "job.log", beside)
        worker.job = {"name": "x", "started": 0, "ended": None, "result": ""}
        worker.stop()
        assert [lane for lane in lanes if not get(project, f"active/me/{lane}")] == [*ended], beside


def test_who_does_two_things_at_once_loses_only_the_stopped_one(project):
    """What Python does itself always has the same holder. One press freed the video too, which was still being made."""
    app = open_app(project)
    for name in ("rank", "video"):
        claim(project, f"claim/{name}", "asha/allnighter", 60)
    press(app, "free", holder="asha/allnighter", name="rank")
    assert not get(project, "claim/rank") and get(project, "claim/video") == "asha/allnighter"


def test_closing_the_app_also_stops_the_agents_in_the_chat_and_the_research(project, monkeypatch):
    """They went on in the background for up to 45 minutes, used tokens and changed the project, and nobody saw it."""
    stopped = []
    monkeypatch.setattr(plan_page, "Worker", FakeWorker)

    def stop(self):
        stopped.append(self.beside)
        raise sqlite3.OperationalError("database is locked")  # and still the next one has to stop

    monkeypatch.setattr(FakeWorker, "stop", stop)
    monkeypatch.setattr(web, "share", lambda project: None)
    server = web.make_server(project, 8799)
    app = TestClient(server.config.app, base_url="http://127.0.0.1", headers={"X-Allnighter": "1"})
    press(app, "talk", text="Make it blue", agent="claude")
    press(app, "research", topic="Who judges?", agent="claude")
    monkeypatch.setattr(server, "run", lambda: None)
    monkeypatch.setattr(web, "keep_in_sync", lambda *_: None)
    web.run_server(project, server)
    assert sorted(stopped) == ["chat", "research"]
    message, = [value for key, value in read_board(project).items() if key.startswith("talk/")]
    assert message["failed"], "and later nobody waits for this answer"


def test_a_busy_database_does_not_end_the_exchange_with_the_team(project, monkeypatch):
    """The thread that fetches ended for good, and the page looked as if everything was fine."""
    server, seen = SimpleNamespace(should_exit=False, worker=None, pilot=None), []

    def fetch(project):
        seen.append(1)
        server.should_exit = len(seen) == 2
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(web, "fetch_everything", fetch)
    for name, seconds in (("SYNC_EVERY", 0), ("TEAM_EVERY", 0)):
        monkeypatch.setattr(web, name, seconds)
    web.keep_in_sync(project, server)
    assert len(seen) == 2


# ---------- Two teammates, each with their own page ----------

def test_two_teammates_see_the_same_plan(both_in_team, repositories, monkeypatch):  # noqa: F811
    monkeypatch.setattr(plan_page, "share", lambda project: sync(project, repositories))
    krish, asha = both_in_team
    krishs_page, ashas_page = open_app(krish), open_app(asha)
    save(krish, "brief", BRIEF)
    save(krish, "ideas", IDEAS)
    attack(krish, SafePlate=60, NightNurse=60)
    press(krishs_page, "vote", name="SafePlate")
    sync(asha, repositories)
    press(ashas_page, "vote", name="NightNurse")
    press(ashas_page, "choose", name="SafePlate")
    press(ashas_page, "role", name="tester", text="break it.", can_edit=False)
    sync(krish, repositories)

    ours, theirs = see(krishs_page), see(ashas_page)
    assert ours["votes"] == theirs["votes"] == {"krish": "SafePlate", "asha": "NightNurse"}
    assert ours["idea"] == theirs["idea"] and ours["idea"]["approved_by"] == "asha"
    assert "tester" in [role["name"] for role in ours["roles"]]
    assert (ours["me"], theirs["me"]) == ("krish", "asha")


# ---------- The real page, in a real browser ----------

def test_the_page_gets_what_the_research_found(project):
    save(project, "winners", WINNERS)
    put(project, "rivals", [{"name": f"team{number}/app", "stars": 3} for number in range(70)])
    plan = see(open_app(project))
    assert plan["winners"]["lessons"] == ["b"] and plan["rivals"] == 70
    assert len(plan["rival_list"]) == 60 and plan["rival_list"][0]["name"] == "team0/app" and plan["coverage"]
    assert len(open_app(project).get("/api/rivals").json()) == 70


def test_the_page_shows_sponsors_what_everybody_builds_and_all_ideas(project):
    sponsors = [{"tool": "Maps", "counts": "no"}, {"tool": "Gemini API", "counts": "criterion", "why": "Impact", "credits": "25 dollars"}]
    save(project, "brief", {**BRIEF, "sponsors": sponsors})
    put(project, "api/Gemini API", {"url": "https://api.example", "variable": "MODEL_BASE_URL", "limit": 200})
    put(project, "used/asha/Gemini API", {"paid": 12, "saved": 80, "tokens": 900})
    put(project, "used/ravi/Gemini API", {"paid": 3, "saved": 0, "tokens": 100})
    put(project, "field", {"kinds": [{"what": "Chat", "count": 31}], "gaps": [], "strongest": [], "of": 100})
    put(project, "longlist", [{**PROPOSED, "total": 61.0, "from": "people", "said": []}])
    plan = see(open_app(project))
    assert [(item["tool"], item["share"]) for item in plan["sponsors"]] == [("Gemini API", 0.6), ("Maps", 0)]
    assert (plan["credits"][0]["paid"], plan["credits"][0]["saved"], plan["credits"][0]["allowed"]) == (15, 80, 100)
    assert plan["field"]["kinds"][0]["count"] == 31
    assert plan["longlist"] == [{"name": "SafePlate", "one_line": PROPOSED["one_line"], "user": "a parent", "total": 61.0, "from": "people"}]


def test_a_person_hands_over_an_idea_and_starts_another_hackathon(project):
    app = open_app(project)
    press(app, "adopt", text="An app that reads menus")
    save(project, "brief", BRIEF)
    assert (see(app)["step"], see(app)["part"], see(app)["handover"]["text"]) == ("adopt", "idea", "An app that reads menus")
    assert "The code stays" in press(app, "fresh")["said"]
    assert see(app)["step"] == "read" and see(app)["handover"] is None
    assert "no hackathon yet" in press(app, "fresh", 400)["detail"]


def test_a_copied_gallery_arrives_without_its_code(project, worker):
    pytest.importorskip("playwright")
    from allnighter.browser import open_browser

    save(project, "brief", BRIEF)
    put(project, "rivals", [])
    put(project, "scanned", {"problems": {"https://x.devpost.com/project-gallery": CLOSED}})
    port = web.find_free_port(9180)
    server = uvicorn.Server(uvicorn.Config(create_app(project, worker), port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    wait_for(lambda: server.started)
    copied = """<script>window.bad = 1</script><a href="https://devpost.com/software/owl" onclick="window.bad = 1"><img src=x onerror="window.bad = 1">
        <h5> Owl &amp; Co </h5><p>Helps <i>nurses</i></p></a>"""
    try:
        with open_browser() as browser:
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{port}/#/research")
            page.get_by_role("button", name="Paste the list").click()
            page.get_by_label("Open the gallery, press Ctrl+A").fill("Owl & Co")  # it's open already, because the list is closed
            page.evaluate("""html => {
                const data = new DataTransfer();
                data.setData("text/html", html);
                document.getElementById("list-pasted").dispatchEvent(new ClipboardEvent("paste", { clipboardData: data }));
            }""", copied)
            page.get_by_role("button", name="Add these entries").click()
            page.get_by_text("Reading the list now.").wait_for()
            assert page.evaluate("window.bad") is None
    finally:
        server.should_exit = True
    path = project / ".allnighter" / "pasted-list.html"
    assert worker.started == [["scan", "--from", str(path)]]
    assert path.read_text(encoding="utf-8") == '<a href="https://devpost.com/software/owl"><b>Owl &amp; Co</b><b>Helps</b><b>nurses</b></a>'


def test_a_person_finds_the_prepared_messages_in_every_kind_of_task(project, monkeypatch):
    monkeypatch.setattr(web, "list_agents", lambda _: ["claude"])
    pytest.importorskip("playwright")
    from allnighter.browser import open_browser

    save(project, "brief", BRIEF)
    put(project, "idea", IDEAS[0])
    by_hand = {**TASK, "by_hand": True, "person": "me"}
    add_tasks(project, [{**by_hand, "title": "Send messages", "ready": "15 messages are ready"}, {**by_hand, "title": "Ask 5 cooks", "kind": "evidence", "proof_kind": "users", "ready": "5 pairs are ready"}, {**by_hand, "title": "Nothing yet"}])
    port = web.find_free_port(8970)
    server = uvicorn.Server(uvicorn.Config(create_app(project), port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    wait_for(lambda: server.started)
    try:
        with open_browser() as browser:
            page, errors = browser.new_page(), []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{port}/#/build")
            for title, ready, main_button, prepare in (
                ("Send messages", "15 messages are ready", "Copy the text", "Let an agent prepare more"), ("Ask 5 cooks", "5 pairs are ready", "Record the proof", "Let an agent prepare more"),
                ("Nothing yet", "", "Mark as done", "Let an agent prepare it"),
            ):
                page.locator(".task button", has_text=title).first.click()
                page.locator("#task-act", has_text=main_button).wait_for()
                assert page.locator("#task-act").count() == 1 and page.get_by_role("button", name=prepare).is_visible()
                assert not ready or page.locator("pre", has_text=ready).is_visible() and page.get_by_role("button", name="Copy the text").is_visible()
            assert not errors
    finally:
        server.should_exit = True


def test_a_person_can_click_from_the_idea_to_a_finished_task(project, monkeypatch):
    # The role menu belongs to installed agents. Keep the test independent of the laptop.
    monkeypatch.setattr(web, "list_agents", lambda _: ["claude", "codex"])
    pytest.importorskip("playwright")
    from allnighter.browser import open_browser

    save(project, "brief", BRIEF)
    save(project, "winners", WINNERS)
    put(project, "rivals", [])
    save(project, "ideas", [{**PROPOSED, "one_line": "<img src=x onerror=alert(1)>"}, IDEAS[1]])
    attack(project, SafePlate=60, NightNurse=60)
    port = web.find_free_port(8970)
    server = uvicorn.Server(uvicorn.Config(create_app(project), port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    wait_for(lambda: server.started)
    try:
        with open_browser() as browser:
            page, errors = browser.new_page(), []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{port}")

            def go_to(name):
                tab = page.evaluate("name => getTab(name)?.pages[0] || ''", name)
                if not tab:
                    page.locator("#me").click()
                    page.locator(f'#open-menu a[href="#/{name}"]').click()
                    return
                page.locator(f'#pages a[data-tab="{tab}"]').click()
                if not page.url.endswith(f"#/{name}"):
                    page.locator(f'#subpages a[href="#/{name}"]').click()

            go_to("team")
            page.get_by_role("button", name="Add a teammate").click()
            page.get_by_label("Their name on GitHub").fill("asha")
            page.get_by_role("button", name="Add to the team").click()
            page.locator("#people li", has_text="asha").get_by_text("On your list").wait_for()
            go_to("tonight")
            page.get_by_role("button", name="More for this step").click()  # the home page leads to the current step
            page.get_by_role("link", name="Open Idea").click()
            page.get_by_text("<img src=x onerror=alert(1)>").wait_for()  # shown as text, never run
            idea = page.locator(".idea", has_text="NightNurse")
            idea.get_by_role("button", name="Vote").click()
            idea.locator(".voters", has_text="You").wait_for()
            idea.get_by_role("button", name="Choose this").click()
            answer(page, "Choose this")
            page.locator("#chosen").wait_for()
            page.locator("#doubts li", has_text="Not sure: no price found").get_by_text("No task yet").wait_for()
            page.get_by_label("More on the page Idea").click()
            page.get_by_role("button", name="Build another idea instead").click()
            page.get_by_role("button", name="Build this instead").first.click()
            answer(page, "Build SafePlate")
            page.locator("#page-idea h1", has_text="SafePlate").wait_for()
            go_to("build")
            page.get_by_role("heading", name="Split the work").wait_for()

            page.get_by_role("button", name="New task").click()
            page.get_by_label("What to do").fill("Login")
            page.get_by_label("How anyone can see that it's done").fill("It works")
            page.get_by_role("button", name="Add task").click()
            page.locator(".task button", has_text="Login").click()
            page.locator("#task-agent").click()
            page.locator("#open-menu").get_by_role("button", name="Antigravity").click()
            wait_for(lambda: any(task.get("agent") == "antigravity" for key, task in read_board(project).items() if key.startswith("task/")))
            page.get_by_label("More about this task").click()
            page.get_by_role("button", name="Mark as done").click()
            page.locator("#tasks-done .count", has_text="1").wait_for()

            go_to("team")
            page.get_by_label("More for asha").click()
            page.get_by_role("button", name="Remove from the team").click()
            answer(page, "Remove asha")
            assert "asha isn't in the team any more" in answer(page, "Close")
            page.get_by_label("More for asha").wait_for(state="detached")
            page.get_by_role("button", name="I play alone").click()
            assert "Claude Code" in answer(page, "Play alone")
            page.get_by_role("button", name="Work with a team").click()
            page.get_by_role("button", name="I play alone").wait_for()
            page.get_by_role("button", name="Add a decision").click()
            page.get_by_label("What did you decide?").fill("Use Postgres")
            page.keyboard.press("Enter")
            page.locator("#notes").get_by_text("Use Postgres").wait_for()
            for name in ("rules", "research", "check", "proof", "rank", "video", "submit", "tonight", "agents"):
                go_to(name)
                page.locator(f"#page-{name} h1").wait_for()
            page.get_by_label("More on the page Agents").click()
            page.get_by_role("button", name="Make a role of your own").click()
            page.get_by_label("Name, in one word").fill("tester")
            page.get_by_label("What it does").fill("break it.")
            page.get_by_label("It may edit files").uncheck()
            page.get_by_role("button", name="Save role").click()
            page.locator("#role-dialog").wait_for(state="hidden")
            page.wait_for_function("laptop?.roles.some(role => role.name === 'tester')")
            page.get_by_label("More for Codex").click()
            page.get_by_role("button", name="Work as tester").click()
            wait_for(lambda: '"codex": "tester"' in (project / ".allnighter" / "settings.json").read_text())
            assert errors == []
    finally:
        server.should_exit = True


@pytest.fixture
def real_page(project, worker):
    """The page in a real browser. A test replaces what the server answers with real_page.route(...)."""
    pytest.importorskip("playwright")
    from allnighter.browser import open_browser

    prepare(project, TASK)
    put(project, "submission", {"text": "Our answers", "must": {}})
    server = uvicorn.Server(uvicorn.Config(create_app(project, worker), port=0, log_level="error"))  # any free port, because these tests run side by side
    threading.Thread(target=server.run, daemon=True).start()
    wait_for(lambda: server.started)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        with open_browser() as browser:
            page = browser.new_page()
            page.go = lambda name: page.goto(f"http://127.0.0.1:{port}/#/{name}")
            yield page
    finally:
        server.should_exit = True


def add_teammates(page, clash="", wish=""):
    """The server's answer, as if two teammates were here."""
    now = time.time()
    more = {"files": [], "more": 0, "by_hand": False, "task": "", "agent": "claude", "goal": "Save two allergies", "last": "", "saved": now - 125, "seen": now, "shares": True}
    mates = [
        {**more, "name": "asha", "state": "working", "text": "Claude Code: build", "files": ["menu.py", "<b>न.py"], "more": 2, "last": "edited menu.py"},
        {**more, "name": "ravi", "state": "stopped", "text": "Claude Code stopped at its usage limit: Save \"two\" allergies & more", "task": "7"},
    ]
    person = {"agents": [], "version": "", "work": [], "doing": "", "seen": now, "status": "away", "tokens": {}}
    work = [{"agent": "claude", "step": "build", "title": "Read a photo of a menu", "what": "", "since": now - 60, "beside": False}]

    def answer(route):
        plan = route.fetch().json()
        plan["people"] += [{**person, "name": "asha", "work": work, "status": "working"}, {**person, "name": "ravi"}]
        plan["together"] = {"teammates": mates, "clashes": [{"text": clash, "wish": wish, "saved": now - 125}] if clash else [], "news": now - 900, "shares": True}
        plan["tasks"][0]["holder"] = "asha/claude"
        plan["has_team"] = True
        route.fulfill(json=plan)

    page.route("**/api/plan", answer)


def test_every_page_shows_what_teammates_do_and_where_we_clash(real_page):
    page, sent = real_page, []
    add_teammates(page, "asha and you changed the same lines of menu.py: line 5.")
    page.route("**/api/plan/open", lambda route: sent.append(route.request.post_data_json) or route.fulfill(json={}))
    for name in ("build", "video"):
        page.go(name)
        page.locator("#clashes li").wait_for()
        assert "live" not in page.locator("#together").inner_text().lower(), "news from another laptop is always a little old"
        assert page.locator("#clashes").inner_text() == "asha and you changed the same lines of menu.py: line 5. 2 min ago"
        assert "No contact with GitHub for 15 min" in page.locator("#together-old").inner_text()
    page.go("tonight")
    asha, ravi = page.locator("#mates li").nth(1), page.locator("#mates li").nth(2)
    asha.locator("summary").click()
    page.evaluate("refresh()")
    seen = asha.inner_text()
    assert all(words in seen for words in ("asha", "Claude Code: Read a photo of a menu, for", "Their agent edited menu.py.", "menu.py, <b>न.py and 2 more", "2 min ago")), "files are text, never HTML, and it stays open"
    page.go("build")
    assert "asha's Claude Code is on it. It edited menu.py 2 min ago" in page.locator("#task-list").inner_text()
    page.go("tonight")
    assert "Save \"two\" allergies & more" in ravi.inner_text() and asha.get_by_role("button").count() == 0
    ravi.get_by_role("button", name="Go on with it").click()
    assert "Go on with ravi's work: Save two allergies?" in answer(page, "Go on with it")
    page.wait_for_timeout(300)  # the browser's requests arrive only while the page is asked something
    assert sent == [{"agent": "claude", "person": "ravi", "continue_task": "7", "here": True}]


def test_a_person_tells_the_team_what_they_do_by_hand_and_can_stop_sharing(project, real_page):
    page = real_page
    add_teammates(page)
    page.go("tonight")
    page.get_by_role("button", name="Set your status").click()
    page.get_by_label("I'm working on").fill("The login <page>")
    page.get_by_role("button", name="Tell the team").click()
    page.locator("#mates").get_by_text("By hand: The login <page>").wait_for()
    page.get_by_role("button", name="Change your status").click()
    page.get_by_role("button", name="I'm done with it").click()
    page.get_by_role("button", name="Set your status").wait_for()
    page.go("settings")
    page.get_by_label("My teammates see what I ask my agents").uncheck()
    wait_for(lambda: read_settings(project)["quiet"])


def test_alone_the_strip_stays_away(real_page):
    page = real_page
    page.go("build")
    page.locator("#task-list li").first.wait_for()
    assert not page.locator("#together").is_visible()


def test_the_page_says_when_a_button_did_not_work(real_page):
    """The menu showed the new role although it wasn't saved, "Copy all answers" did nothing, and a form said "Unexpected token"."""
    page = real_page
    page.route("**/api/role", lambda route: route.fulfill(status=500, body="Internal Server Error"))
    page.route("**/api/plan/note", lambda route: route.abort())
    page.go("agents")
    menu = page.get_by_label("More for Claude Code")
    menu.click()
    page.get_by_role("button", name="Work as reviewer").click()
    assert "went wrong inside Allnighter" in answer(page, "Close")
    menu.click()
    assert "(chosen)" in page.get_by_role("button", name="Work as builder").inner_text()
    page.keyboard.press("Escape")
    page.go("team")
    page.get_by_role("button", name="Add a decision").click()
    page.get_by_label("What did you decide?").fill("Use blue")
    page.get_by_role("button", name="Save decision").click()
    page.get_by_text("Allnighter doesn't answer. Is it still open?").wait_for()

    page.keyboard.press("Escape")
    page.go("submit")
    page.evaluate("() => { navigator.clipboard.writeText = () => Promise.reject(new Error('no')); }")
    page.get_by_role("button", name="Copy all answers").click()
    page.get_by_text("The text is selected now, so press Ctrl+C.").wait_for()
    assert page.evaluate("getSelection().toString()") == "Our answers"

    page.route("**/api/plan", lambda route: route.fulfill(status=500, body="Internal Server Error"))
    page.get_by_text("Something on this page went wrong").wait_for()
    page.route("**/api/plan", lambda route: route.abort())
    page.get_by_text("Not connected").wait_for()


def test_two_quick_presses_of_enter_are_one_message(project, real_page, monkeypatch):
    """Two agents got the same wish, and both of them built it."""
    monkeypatch.setattr("allnighter.plan_page.Worker", FakeWorker)
    page = real_page
    page.go("build")
    page.locator("#talk-open").click()
    page.get_by_label("What do you want?").fill("Add an export")
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    page.locator("#talk-list .said").first.wait_for()
    assert page.evaluate("document.activeElement.id") == "talk-text", "so that the person can go on writing"
    assert len([key for key in read_board(project) if key.startswith("talk/")]) == 1


def test_the_reason_of_a_failure_is_readable_and_says_what_to_do(project, worker, real_page, monkeypatch):
    """The bar cut the only sentence that mattered: "Claude Code didn't finish: You've hit your session li..." """
    reason = "Claude Code didn't finish: You've hit your session limit. It resets at 3:30 am in your own time zone, and until then no other request of this account works either."
    worker.log.write_text(f"{reason}\n", encoding="utf-8")
    worker.job = {"name": "step", "started": time.time(), "ended": time.time(), "result": "failed"}
    page = real_page
    page.go("build")
    last = page.locator("#job-last")
    last.wait_for()
    assert last.inner_text() == f"{reason} Try again when the limit is over, or let a teammate's agent do it.", "there is no other agent on this laptop"
    assert last.evaluate("line => line.scrollWidth <= line.clientWidth && line.scrollHeight <= line.clientHeight"), "nothing is cut off"
    monkeypatch.setattr(hack_commands, "list_installed_agents", lambda: ["claude", "antigravity"])
    page.reload()
    last.wait_for()
    assert last.inner_text() == f"{reason} Choose another agent, or try again when the limit is over."


def test_nothing_lies_on_the_buttons_of_what_runs_now(project, worker, real_page):
    worker.log.write_text("It works\n", encoding="utf-8")
    worker.job = {"name": "step", "started": time.time(), "ended": None, "result": ""}
    page = real_page
    for width, height in ((1280, 800), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        page.go("build")
        page.locator("#job-stop").wait_for()
        page.wait_for_timeout(300)
        stop, talk = page.locator("#job-stop").bounding_box(), page.locator("#talk-open").bounding_box()
        assert talk["y"] + talk["height"] <= stop["y"]

    worker.log.write_text("It works\n" * 60, encoding="utf-8")
    page.set_viewport_size({"width": 1280, "height": 720})
    page.reload()
    page.get_by_label("More about what runs").click()
    page.get_by_role("button", name="Show everything it printed").click()
    page.locator("#job-log", has_text="It works").wait_for()
    page.locator("#talk-open").click()
    page.wait_for_timeout(300)
    send, stop = page.get_by_role("button", name="Send", exact=True).bounding_box(), page.locator("#job-stop").bounding_box()
    assert send["y"] + send["height"] <= stop["y"], "with the whole log open, Send lay on Stop"


def test_several_pages_of_a_gallery_arrive_also_after_a_refused_try(project, worker, real_page):
    """Only the last page arrived with its links. And if something else ran, the second try sent no links at all."""
    page = real_page
    page.go("research")
    page.get_by_label("More on the page Research").click()
    page.get_by_role("button", name="Add a list of entries").click()
    page.locator("#list-paste summary").click()
    box = page.locator("#list-pasted")
    for name in ("owl", "fox"):
        box.press_sequentially(name)
        page.evaluate("""name => {
            const data = new DataTransfer();
            data.setData("text/html", `<a href="https://devpost.com/software/${name}">${name}</a>`);
            document.getElementById("list-pasted").dispatchEvent(new ClipboardEvent("paste", { clipboardData: data }));
        }""", name)
    page.route("**/api/plan/start", lambda route: route.fulfill(status=400, json={"detail": "Something is already running."}))
    page.get_by_role("button", name="Add these entries").click()
    page.get_by_text("Something is already running.").wait_for()
    page.unroute("**/api/plan/start")
    page.get_by_role("button", name="Add these entries").click()
    page.get_by_text("Reading the list now.").wait_for()
    path = project / ".allnighter" / "pasted-list.html"
    text = path.read_text(encoding="utf-8")
    assert "software/owl" in text and "software/fox" in text

    def paste(kind, text, replaces=False):
        """What the browser does with Ctrl+V."""
        page.evaluate("""([kind, text, replaces]) => {
            const data = new DataTransfer(), box = document.getElementById("list-pasted");
            data.setData(kind, text);
            box.setSelectionRange(replaces ? 0 : box.value.length, box.value.length);
            box.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data }));
            box.setRangeText(text, box.selectionStart, box.selectionEnd, "end");
        }""", [kind, text, replaces])

    worker.job = None
    page.go("research")
    wait_for(lambda: page.locator("#list-pasted").input_value() == "")
    page.evaluate("refresh()")
    page.get_by_label("More on the page Research").click()
    page.get_by_role("button", name="Add a list of entries").click()
    page.locator("#list-paste").evaluate("list => { list.open = true; }")
    paste("text/html", '<a href="https://devpost.com/software/wrong">Wrong page</a>')
    paste("text/html", '<a href="https://devpost.com/software/bee">Bee</a>', replaces=True)
    paste("text/plain", "\nAnt | https://devpost.com/software/ant | counts <b>steps</b>\nno link here")
    page.get_by_role("button", name="Add these entries").click()
    wait_for(lambda: "software/bee" in path.read_text(encoding="utf-8"))
    text = path.read_text(encoding="utf-8")
    assert "wrong" not in text, "a page that was replaced isn't sent"
    assert [(entry["name"], entry["description"]) for entry in read_file(text)] == [("Bee", ""), ("Ant", "counts <b>steps</b>")], "text after a page counts too"


# ---------- Several members at once ----------

def test_research_goes_on_beside_everything_else(project, worker, monkeypatch):
    searches = []
    monkeypatch.setattr(plan_page, "Worker", lambda project, log, beside: searches.append(FakeWorker(project, log, beside)) or searches[-1])
    monkeypatch.setattr(FakeWorker, "start", lambda self, name, commands: self.log.write_text("", encoding="utf-8") and None or setattr(self, "started", commands) or setattr(self, "job", {"name": name, "started": 1, "ended": None, "result": ""}))
    prepare(project, TASK)
    app = open_app(project, worker)
    press(app, "start", what="step", agent="claude")
    press(app, "research", topic="--version", agent="claude")
    assert searches[0].started == [["research", "--agents", "claude", "--", "--version"]] and searches[0].beside == "research", "a question is never read as an option"
    assert "Write what you want to know" in press(app, "research", 400, topic=" ", agent="claude")["detail"]
    for _ in range(2):
        press(app, "research", topic="Who judges?", agent="claude")
    assert "3 agents look into something already" in press(app, "research", 400, topic="One more", agent="claude")["detail"]
    assert [search["topic"] for search in see(app)["searches"]] == ["--version", "Who judges?", "Who judges?"]
    searches[0].job.update(ended=2, result="failed")
    searches[0].log.write_text("The research didn't work: usage limit reached", encoding="utf-8")
    failed = see(app)["searches"][0]
    assert "usage limit" in failed["problem"]
    press(app, "research/stop", id=failed["id"])
    assert len(see(app)["searches"]) == 2


def test_findings_become_a_better_plan(project, worker):
    prepare(project, TASK)
    app = open_app(project, worker)
    press(app, "finding", text="The jury's lead runs a school for the deaf")
    finding, = see(app)["findings"]
    assert finding["verdict"] is None and see(app)["events"][0]["text"].startswith("found out: The jury's lead")
    press(app, "replan", agent="claude")
    assert worker.started == [["run", "--plan", "--agents", "claude"]]
    worker.job = {"name": "first", "started": 1, "ended": None, "result": ""}  # the agents work alone already
    worker.log.write_text("", encoding="utf-8")
    assert "next step" in press(app, "replan", agent="claude")["said"] and see(app)["step"] == "improve"
    press(app, "finding/decide", id=finding["id"], verdict="reject", why="Not true any more")
    assert see(app)["findings"][0]["verdict"]["why"] == "Not true any more" and see(app)["step"] != "improve"
    assert press(app, "finding/decide", 400, id="nope", verdict="use", why="x")


def test_first_place_is_a_button_for_everybody(project, worker):
    app = open_app(project, worker)
    assert see(app)["goal"] is None
    prepare(project, TASK)
    press(app, "start", what="first", hours="6", tokens="3000000")
    assert worker.started == [["run", "--first", "--hours", "6.0", "--max-tokens", "3000000"]]
    assert "at most 48 hours" in press(app, "start", 400, what="first", hours="60", tokens="1")["detail"]
    put(project, "goal", {"by": "asha", "time": 5})
    goal = see(app)["goal"]
    assert (goal["by"], goal["state"]) == ("asha", "climbing") and "AI's estimate" in goal["text"]
    press(app, "first/join", on=True, hours="2", tokens="500000")
    assert see(app)["join"] == {"hours": 2.0, "tokens": 500000, "joined": 0}
    press(app, "first/join", on=False)
    press(app, "first/stop")
    assert see(app)["join"] == {} and see(app)["goal"] is None


def test_the_team_says_yes_to_a_name(project, worker):
    prepare(project, TASK)
    app = open_app(project, worker)
    put(project, "names", [{"name": "Menu Owl", "why": "short"}])
    assert any("Agree on a name" in item["text"] for item in see(app)["waiting"])
    assert "The product is called Menu Owl" in press(app, "name", name="Menu Owl")["said"]
    plan = see(app)
    assert (plan["title"], plan["named"]) == ("Menu Owl", {"me": "Menu Owl"}) and not any("Agree on a name" in item["text"] for item in plan["waiting"])


def test_the_page_shows_what_a_teammate_does_and_what_is_left_for_us(project, worker):
    prepare(project, {**TASK, "files": ["a.py"]}, {**TASK, "title": "Export", "files": ["b.py"]})
    put(project, "person/asha", {"agents": ["claude"], "version": "0.5.0"})
    put(project, "claim/evidence", "asha/claude")
    say_active(project, "asha", "claude", "Choosing the proof")
    say_active(project, "asha", "antigravity+research-1a", "Research: Which dataset is free?")
    plan = see(open_app(project, worker))
    asha = next(person for person in plan["people"] if person["name"] == "asha")
    assert [(work["agent"], work["what"], work["beside"]) for work in asha["work"]] == [("claude", "Choosing the proof", False), ("antigravity", "Research: Which dataset is free?", True)]
    assert plan["old"] == ["asha"] and plan["step"] not in ("evidence", "done") and not plan["holder"]


def test_the_news_name_who_did_it_and_what_the_team_decided(both_in_team):  # noqa: F811
    """A check also saves what a person has to do, and the page took that for the name of whoever ran it."""
    krish, asha = both_in_team
    put(asha, "check", {"code_version": "v", "problems": ["Missing license"], "person": ["Put the project online"]})
    add_note(asha, "The API changed: /menu gives a list now")
    save_for_team(asha)
    fetch_everything(krish)
    events = [(event["person"], event["text"], event["page"]) for event in see(open_app(krish))["events"]]
    assert ("asha", "ran the check, and it found: Missing license", "check") in events
    assert ("asha", "decided: The API changed: /menu gives a list now", "team") in events


def test_a_conversation_is_offered_only_if_an_agent_began_one(project, worker):
    app = open_app(project, worker)
    worker.log.write_text("couldn't read it", encoding="utf-8")
    worker.job = {"name": "read", "started": time.time() - 5, "ended": time.time(), "result": "failed"}
    assert see(app)["job"]["can_ask"] is False
    record(project, "prompt", RUN_PROMPT + " it")
    del worker.job["can_ask"]  # it is looked up once for each job
    assert see(app)["job"]["can_ask"] is True


@pytest.mark.parametrize("typed, link", [("kiro.dev/hack", "https://kiro.dev/hack"), ("www.kiro.dev", "https://www.kiro.dev"), (" http://kiro.dev ", "http://kiro.dev")])
def test_a_link_may_lack_its_beginning(project, worker, typed, link):
    press(open_app(project, worker), "read", agent="claude", links=typed)
    assert worker.started[0] == ["read", link]


def test_the_news_say_which_step_was_finished(both_in_team):  # noqa: F811
    """A repair ended and was pushed, and "Just happened" didn't know it."""
    krish, asha = both_in_team
    put(asha, "did/asha/fix", {"agent": "claude", "said": "The login works again"})
    save_for_team(asha)
    fetch_everything(krish)
    assert ("asha", "finished: The hackathon's step 'fix'", "check") in [(event["person"], event["text"], event["page"]) for event in see(open_app(krish))["events"]]


def test_the_page_knows_which_task_a_teammate_left(project, worker, monkeypatch):
    prepare(project, {**TASK, "title": "Read a photo & " + "a very long menu " * 8})
    task = next(iter(see(open_app(project, worker))["tasks"]))
    mate = {"name": "meera", "task": "7", "goal": plan_page.one_line(task["title"].replace("&", " "), 100), "state": "stopped"}
    monkeypatch.setattr(plan_page, "describe_together", lambda *_: {"teammates": [mate, {**mate, "task": "", "name": "ravi"}], "clashes": [], "news": None, "shares": True})
    plan = see(open_app(project, worker))
    assert [mate["planned"] for mate in plan["together"]["teammates"]] == [task["id"], ""] and plan["next_task"] == task["id"]


def test_putting_it_online_asks_first_and_names_the_keys(project, worker, real_page, monkeypatch):
    monkeypatch.setattr(plan_page, "describe_hosting", lambda _: {"host": "vercel", "name": "Vercel", "keys": ["MENU_KEY"]})
    put(project, "demo", {"start": "x", "url": "http://localhost:3000", "steps": []})
    real_page.go("check")
    real_page.click("#host")
    assert "MENU_KEY" in real_page.inner_text("dialog[open]")
    real_page.click("dialog[open] >> text=Cancel")
    real_page.wait_for_selector("#host:enabled")
    assert worker.started is None
    real_page.click("#host")
    real_page.click("dialog[open] button.main")
    wait_for(lambda: worker.started)
    assert worker.started == [["host", "--yes", "--keys=MENU_KEY"]]


def test_the_page_shows_what_the_leaders_have(project, real_page):
    from tests.test_leaders import RANKING, SEEN

    row = {"total": 60.0, "scores": {}, "best": "x"}
    put(project, "ranking", {**RANKING, "total": 60.0, "lowest": 60, "highest": 60, "found": 1, "code_version": "v", "gaps": [], "judges_said": [], "missing": [], "table": [{**row, "name": "asha/menu"}, {**row, "name": "us"}]})
    put(project, "leaders_have", {"time": time.time(), "items": SEEN})
    real_page.go("rank")
    real_page.locator("#leaders-block summary").click()
    real_page.wait_for_selector("#leaders li")
    text = real_page.inner_text("#leaders")
    assert "We take it" in text and "A sample menu without an account" in text and "Not for us" in text
    real_page.locator("#leaders").screenshot(path=project / "leaders.png")


def test_the_page_shows_the_place_with_and_without_the_video(project, real_page):
    criteria = [{"name": "Impact", "weight": 50, "means": ""}, {"name": "Presentation", "weight": 50, "means": "The video shows it"}]
    put(project, "brief", {**get(project, "brief"), "criteria": criteria})
    table = [{"name": "asha/menu", "total": 75.0, "best": "x", "scores": {"Impact": 6, "Presentation": 9}}, {"name": "us", "total": 45.0, "best": "y", "scores": {"Impact": 8, "Presentation": 1}}]
    ranking = {"time": 100, "rank": 2, "of": 2, "total": 45.0, "lowest": 45, "highest": 45, "found": 1, "code_version": "v", "gaps": [], "judges_said": [], "missing": [], "leaders": [], "table": table}
    put(project, "ranking", ranking)
    real_page.go("rank")
    real_page.get_by_text("All 2 projects").click()
    real_page.locator("#page-rank h1", has_text="1st of 2").wait_for()
    assert "The video doesn't count yet. The code changed since then." in real_page.inner_text("#page-rank .lead")
    real_page.get_by_text("How sure this is").click()
    assert "80 of 100" in real_page.inner_text("#rank-text") and "place 2 with 45 points" in real_page.inner_text("#rank-text")
    assert "(you)" in real_page.inner_text("#rivals tr:first-child")
    put(project, "video", {"file": "video.mp4", "seconds": 60, "time": time.time()})
    real_page.reload()
    real_page.locator("#page-rank h1", has_text="2nd of 2").wait_for()
    assert "video" not in real_page.inner_text("#page-rank .lead")
    real_page.get_by_text("How sure this is").click()
    assert "Without the video: place 1 with 80 points" in real_page.inner_text("#rank-text")


def test_each_point_of_the_entry_stands_where_somebody_can_settle_it(project, real_page):
    """The page was one list of 21 rows, most of them "Missing", with nothing to press."""
    rules = ["A public repository", "Every member is at least 18", "No copyrighted music", "Never share keys", "Demo video of 3 minutes or less", "Submit the form before Friday"]
    put(project, "brief", {**get(project, "brief"), "must": rules})
    page = real_page
    page.go("submit")
    box = lambda title: page.locator("#met section", has=page.get_by_role("heading", name=title, exact=True))
    count = lambda text: page.locator("#page-submit h1", has_text=text).wait_for()
    count("1 of 7 ready")  # five rules, the form, which is written here, and the visitor. The last press isn't a point
    assert "A public repository" in box("For the agents").inner_text() and "Demo video" in box("At the very end").inner_text()

    box("For you").locator("li", has_text="at least 18").get_by_role("button", name="Confirm").click()
    count("2 of 7 ready")
    page.locator("#toast button").click()
    count("1 of 7 ready")
    box("For you").locator("li", has_text="2 rules forbid something").get_by_role("button", name="Read them").click()
    assert "Never share keys" in page.get_by_role("dialog").inner_text()
    page.get_by_role("button", name="Yes, all of them").click()
    count("3 of 7 ready")

    page.get_by_role("button", name="More about: Demo video").click()
    page.get_by_role("button", name="We don't need it").click()
    page.get_by_label("Why you don't need it").fill("Only finalists")
    page.get_by_role("button", name="Leave it out").click()
    count("4 of 7 ready")
    page.get_by_text("Show the 4 finished points").click()
    assert "You left it out: Only finalists" in page.locator("#entry-done").inner_text()
    page.get_by_role("button", name="More about: No copyrighted music").click()
    page.get_by_role("button", name="Open again").click()
    count("3 of 7 ready")


def test_the_horizon_shows_the_time_and_the_work(project, real_page):
    page = real_page
    page.go("tonight")
    page.wait_for_function("plan")
    look = lambda change: page.evaluate("(change) => { const next = structuredClone(plan), now = Date.now() / 1000; Object.assign(next.brief, { started: now - 3600, deadline_time: now + 3600 }); Object.assign(next, change); showEverything(next); const sky = document.getElementById('horizon'); return [Math.round(100 * sky.style.getPropertyValue('--now')), sky.dataset.running]; }", change)
    assert look({"job": None}) == [50, "false"]
    assert look({"job": {"name": "check", "started": 1, "ended": None, "log": [], "lines": [], "steps": [], "doing": ""}}) == [50, "true"]
    page.evaluate("() => { const next = structuredClone(plan); next.brief = null; next.step = 'read'; showEverything(next); }")
    assert page.locator("#horizon").is_hidden(), "without a deadline there is no sun"


def test_the_switch_for_reminders_stays_as_a_person_sets_it(project, real_page):
    page = real_page
    page.go("settings")
    page.wait_for_function("plan")
    switch = page.get_by_label("Remind me of what only I can do")
    assert switch.is_checked()
    with page.expect_response("**/plan/remind"):
        switch.uncheck()
    page.reload()
    page.wait_for_function("!document.body.classList.contains('loading') && !document.getElementById('reminds').checked")


def test_a_gap_without_a_task_can_get_one(project, real_page, monkeypatch):
    monkeypatch.setattr("allnighter.plan_page.Worker", FakeWorker)
    table = [{"name": "asha/menu", "total": 80.0, "best": "x", "scores": {"Impact": 8}}, {"name": "us", "total": 50.0, "best": "y", "scores": {"Impact": 5}}]
    put(project, "ranking", {
        "time": 100, "rank": 2, "of": 2, "total": 50.0, "lowest": 50, "highest": 50, "found": 1, "code_version": "v", "judges_said": [], "missing": [], "leaders": [], "table": table,
        "gaps": [{"criterion": "Impact", "weight": 60, "ours": 5.0, "best": 8.0}],
    })
    page = real_page
    page.go("rank")
    assert "+18.0 pts" in page.locator("#gaps li").inner_text()
    page.get_by_role("button", name="Plan something for this").click()
    page.locator("#gaps", has_text="An agent plans a task for this").wait_for()
    [asked] = [value["text"] for key, value in read_board(project).items() if key.startswith("talk/")]
    assert 'wins points for "Impact"' in asked
