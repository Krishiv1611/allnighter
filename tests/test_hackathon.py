"""The board, the brief, the time and the choice of the next step."""
import json
import time

import pytest

from allnighter import board as shared
from allnighter.code_version import run_git
from allnighter.git_tools import EMPTY_FOLDER
from allnighter.hack_commands import describe_missing_work, make_step_text
from allnighter.hackathon import (
    HOUR, WORK_LASTS, add_note, change_deadline, check_brief, choose_step, describe_status, finish_task, get_phase, is_stuck,
    list_open_tasks, make_board_note, read_tasks, save, take_next,
)
from allnighter.team_save import make_commit
from tests.helpers import read_note, run_hook

BRIEF = {
    "name": "Test Hack", "deadline": "2099-01-31T17:00:00+05:30", "must": ["public repository"], "frontend": True,
    "criteria": [{"name": "Impact", "weight": 60}, {"name": "Quality", "weight": 40}],
}
IDEA = {
    "name": "SafePlate", "one_line": "Parents see what is safe to eat.", "user": "a parent", "main_path": "paste a menu",
    "features": ["Menu check"], "different": "any menu", "evidence": ["5 parents"], "approved_by": "Asha",
}
PROPOSED = {**IDEA, "hours": 10, "risk": "menus as photos", "scores": {"Impact": 8, "Quality": 6}}
TASK = {"title": "Main path", "done_when": "it works", "kind": "feature"}


@pytest.fixture
def project(tmp_path):
    (tmp_path / ".allnighter").mkdir()
    (tmp_path / ".allnighter" / "settings.json").write_text("{}")
    (tmp_path / "app.py").write_text("x = 1\n")
    return tmp_path


def prepare(project, *tasks):
    save(project, "brief", BRIEF)
    save(project, "winners", {"projects": [{"name": "a"}], "lessons": ["b"]})
    shared.put(project, "rivals", [])
    save(project, "idea", IDEA)
    if tasks:
        save(project, "tasks", list(tasks))


# ---------- The board ----------

def test_the_newest_value_wins(project):
    shared.put(project, "a", 1)
    shared.put(project, "a", {"b": 2})
    assert shared.read_board(project) == {"a": {"b": 2}}


def test_secrets_never_reach_the_board(project):
    shared.put(project, "note/1", {"text": ["key is sk-abcdefghijklmnopqrstuvwxyz"]})
    assert "sk-abc" not in str(shared.read_board(project))


def test_only_one_agent_gets_a_claim_until_it_ends(project):
    assert shared.claim(project, "claim/x", "me/claude", 60) == "me/claude"
    assert shared.claim(project, "claim/x", "me/codex", 60) == "me/claude"
    assert shared.claim(project, "claim/x", "me/codex", 0) == "me/codex"


# ---------- The brief ----------

@pytest.mark.parametrize("change, words", [
    ({"deadline": "31 January"}, "Write the deadline like this"),
    ({"deadline": "2099-01-31T17:00:00"}, "time zone"),
    ({"criteria": [{"name": "Impact", "weight": 0}]}, "above 0"),
    ({"must": []}, "Missing: must"),
    ({"frontend": "yes"}, "true or false"),
    ({"deadline": "2020-01-31T17:00:00+05:30"}, "in the past"),
    ({"criteria": ["Impact"]}, "must be a list like this"),
    ({"must": "a video"}, "must be a list like this"),
])
def test_a_wrong_brief_is_explained(change, words):
    with pytest.raises(ValueError, match=words):
        check_brief({**BRIEF, **change})


def test_an_idea_must_be_narrow(project):
    with pytest.raises(ValueError, match="At most 6"):
        save(project, "idea", {**IDEA, "features": list("abcdefg")})


@pytest.mark.parametrize("answer, words", [
    (None, "public repository"), ("TODO", "public repository"), ("later.", "public repository"), ("video.mp4", "There is no file"),
])
def test_a_submission_must_answer_every_requirement(project, answer, words):
    save(project, "brief", BRIEF)
    with pytest.raises(ValueError, match=words):
        save(project, "submission", {"must": {"something else": "x", "public repository": answer}})


def test_every_teammate_gets_the_text_of_the_submission(project):
    save(project, "brief", BRIEF)
    answer = {"must": {"public repository": "https://github.com/us/app"}}
    with pytest.raises(ValueError, match="submission.md"):
        save(project, "submission", answer)
    (project / ".allnighter" / "submission.md").write_text("Our story")
    save(project, "submission", answer)
    assert shared.get(project, "submission")["text"] == "Our story"


@pytest.mark.parametrize("change, words", [
    ({"user": "Everyone"}, "one specific user"), ({"hours": None}, "Missing: hours"), ({"scores": {"Impact": 9}}, "also score Quality"),
])
def test_a_vague_idea_is_refused(project, change, words):
    save(project, "brief", BRIEF)
    with pytest.raises(ValueError, match=words):
        save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other", **change}])


def test_a_new_deadline_does_not_start_the_hackathon_again(project):
    save(project, "brief", BRIEF)
    shared.put(project, "brief", {**shared.get(project, "brief"), "started": time.time() - 42 * HOUR})
    before = shared.get(project, "brief")["started"]
    soon = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + 7 * HOUR))
    save(project, "brief", {**BRIEF, "deadline": soon})
    assert shared.get(project, "brief")["started"] == before and get_phase(shared.get(project, "brief")) == "finish"
    change_deadline(project, soon.replace("+00:00", "Z"))
    assert shared.get(project, "brief")["started"] == before


@pytest.mark.parametrize("hours, expected", [(1, "build"), (30, "build"), (31, "finish"), (36, "over")])
def test_features_freeze_before_the_end(hours, expected):
    assert get_phase({"started": 0, "deadline_time": 36 * HOUR}, now=hours * HOUR) == expected


# ---------- The next step ----------

def test_the_steps_come_in_order(project):
    def step():
        return choose_step(shared.read_board(project), "v1")

    assert step() == "read"
    save(project, "brief", BRIEF)
    assert step() == "research"
    shared.put(project, "rivals", [])
    save(project, "winners", {"projects": [{"name": "a"}], "lessons": ["b"]})
    assert step() == "idea"
    save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other"}])
    assert step() == "council"
    shared.put(project, "council", {"SafePlate": {}, "Other": {}})
    assert step() == "choose"
    save(project, "idea", IDEA)
    assert step() == "plan"
    save(project, "tasks", [TASK])
    assert step() == "build"
    finish_task(project, list_open_tasks(shared.read_board(project))[0]["id"], "works")
    assert step() == "check"
    shared.put(project, "check", {"code_version": "v1", "problems": ["broken"]})
    assert step() == "fix"
    shared.put(project, "check", {"code_version": "v1", "problems": []})
    assert step() == "evidence"
    shared.put(project, "evidence/1", {"verified": False, "running": True})  # it can go on for hours
    assert step() == "rank"
    shared.put(project, "ranking", {"code_version": "v1", "rank": 3, "of": 3})
    assert step() == "improve"  # the last place is no success
    shared.put(project, "ranking", {"code_version": "v1", "rank": 2, "of": 30})
    assert step() == "video"
    shared.put(project, "video", {})
    assert step() == "submit"
    shared.put(project, "submission", {"must": {}})
    assert step() == "final"
    shared.put(project, "final", {"code_version": "v1", "problems": []})
    assert step() == "done"


def test_a_step_can_be_skipped_for_the_whole_team(project):
    prepare(project)
    shared.put(project, "task/1", {**TASK, "status": "done", "order": 1})
    shared.put(project, "check", {"code_version": "v1", "problems": []})
    shared.put(project, "skipped", ["evidence"])
    assert choose_step(shared.read_board(project), "v1") == "rank"
    assert choose_step(shared.read_board(project), "v1", skip={"rank"}) == "video"


def test_steps_that_others_build_on_cannot_be_skipped(project):
    save(project, "brief", BRIEF)
    assert choose_step({}, "v", ["read"]) == "read"
    assert choose_step({**shared.read_board(project), "rivals": [], "winners": {}}, "v", ["idea", "nonsense"]) == "idea"


def test_a_problem_that_stays_cannot_stop_the_project(project):
    prepare(project, TASK)
    finish_task(project, list_open_tasks(shared.read_board(project))[0]["id"], "works")
    check = {"code_version": "v1", "problems": ["npm test failed: 3 seconds"], "tries": {"npm test failed": 2}}
    shared.put(project, "check", check)
    assert choose_step(shared.read_board(project), "v1") == "fix"
    shared.put(project, "check", {**check, "tries": {"npm test failed": 3}})
    assert choose_step(shared.read_board(project), "v1") == "evidence"
    assert "Still broken after several tries: npm test failed" in describe_status(shared.read_board(project), "v1")


def test_what_only_a_person_can_do_never_blocks_the_agents(project):
    prepare(project, {**TASK, "title": "Put it online", "by_hand": True, "first": True}, {**TASK, "title": "for agents"})
    step, task, _ = take_next(project, "me", "claude")
    assert (step, task["title"]) == ("build", "for agents")
    assert "WAITING FOR THE USER" in make_step_text(project, "claude") and "Put it online" in make_step_text(project, "claude")


def test_a_finished_task_stays_finished_when_someone_edits_it(project):
    prepare(project, TASK)
    task_id, old = next((key, value) for key, value in shared.list_values(shared.read_board(project), "task").items())
    finish_task(project, task_id, "works", "krish")
    shared.put(project, f"task/{task_id}", {**old, "person": "asha"})  # a teammate who hasn't heard of it yet
    assert read_tasks(shared.read_board(project))[task_id]["status"] == "done"
    with pytest.raises(ValueError, match="already done"):
        finish_task(project, task_id, "again")


def test_a_task_needs_a_real_result(project):
    prepare(project, TASK)
    with pytest.raises(ValueError, match="how you checked it"):
        finish_task(project, list_open_tasks(shared.read_board(project))[0]["id"], "  ")


def test_new_code_must_be_checked_again(project):
    prepare(project, TASK)
    finish_task(project, list_open_tasks(shared.read_board(project))[0]["id"], "works")
    shared.put(project, "check", {"code_version": "old", "problems": []})
    assert choose_step(shared.read_board(project), "new") == "check"


def test_improving_stops_when_the_score_no_longer_rises():
    assert not is_stuck({"history": [{"total": 50}, {"total": 60}, {"total": 60}]})
    assert is_stuck({"history": [{"total": 60}, {"total": 60.5}, {"total": 59}, {"total": 61}]})
    assert not is_stuck({"history": [{"total": 60}, {"total": 60}, {"total": 59}, {"total": 65}]})


def test_the_main_path_comes_before_everything_else(project):
    prepare(project, {**TASK, "title": "later", "agent": "claude"}, {**TASK, "title": "main", "first": True, "agent": "codex"})
    assert [task["title"] for task in list_open_tasks(shared.read_board(project), "me", "claude")] == ["main"]


def test_agents_get_their_own_tasks_first_and_then_help_others(project):
    prepare(project, {**TASK, "title": "for codex", "agent": "codex"}, {**TASK, "title": "for claude", "agent": "claude"})
    assert take_next(project, "me", "claude")[1]["title"] == "for claude"
    assert take_next(project, "me", "codex")[1]["title"] == "for codex"
    step, task, owner = take_next(project, "me", "antigravity")
    assert (step, task) == ("build", None) and owner


def test_an_agent_that_stopped_can_be_replaced(project):
    prepare(project, TASK)
    take_next(project, "krish", "claude")
    assert take_next(project, "asha", "codex")[2] == "krish/claude"
    assert "next codex --take" in make_step_text(project, "codex")
    assert take_next(project, "asha", "codex", take=True)[1]["title"] == "Main path"


def test_a_claim_stays_while_its_agent_works(project):
    shared.put(project, "claim/idea", "me/claude")
    shared.renew(project, "me/claude", after=60, lasts=WORK_LASTS)
    first = shared.read_rows(project)["claim/idea"]["time"]
    time.sleep(0.02)
    shared.renew(project, "me/codex", after=0, lasts=WORK_LASTS)  # somebody else's claim
    assert shared.read_rows(project)["claim/idea"]["time"] == first
    shared.renew(project, "me/claude", after=0, lasts=WORK_LASTS)
    assert shared.read_rows(project)["claim/idea"]["time"] > first


def test_a_freeze_leaves_only_fixes_and_the_main_path(project):
    prepare(project, TASK, {**TASK, "title": "bug", "kind": "fix"}, {**TASK, "title": "5 parents", "kind": "evidence"})
    brief = shared.get(project, "brief")
    shared.put(project, "brief", {**brief, "started": time.time() - 99 * HOUR, "deadline_time": time.time() + HOUR})
    assert [task["title"] for task in list_open_tasks(shared.read_board(project))] == ["bug"]
    save(project, "tasks", [{**TASK, "title": "main", "first": True}])
    assert [task["title"] for task in list_open_tasks(shared.read_board(project))] == ["main"]


def test_a_step_holds_only_what_the_agent_needs(project):
    prepare(project, {**TASK, "first": True})
    text = make_step_text(project, "claude")
    assert "STEP: Do this one task." in text and "Main path" in text and "Judges will see this interface" in text
    assert "STEP: Read the hackathon." not in text
    assert "Files: app.py" in text and '"ai_role"' not in text
    assert len(text) < 5000  # about 1,250 tokens
    assert "is doing the step 'build' right now" in make_step_text(project, "codex")


# ---------- What agents hear ----------

def test_a_decision_reaches_every_agent_once(project):
    save(project, "brief", BRIEF)
    add_note(project, "The API lives at /api")
    message = {"session_id": "s1", "prompt": "hello"}
    first = read_note(run_hook(project, "codex", "UserPromptSubmit", message))
    assert "The API lives at /api" in first and "next codex" in first
    assert read_note(run_hook(project, "codex", "UserPromptSubmit", {**message, "prompt": "again"})) == ""
    add_note(project, "Use Postgres")
    assert "Use Postgres" in read_note(run_hook(project, "codex", "UserPromptSubmit", {**message, "prompt": "more"}))


def test_a_project_without_a_hackathon_hears_nothing_new(project):
    assert make_board_note(project, "claude") == ""


# ---------- Three laptops, one project ----------

def test_a_clock_that_runs_ahead_cannot_win_twice(project, monkeypatch):
    run_git(project, "init", "-q")
    row = {"key": "idea", "value": "theirs", "person": "me", "time": time.time() + HOUR}
    commit = make_commit(project, "asha", EMPTY_FOLDER, "Allnighter board\n\n" + json.dumps([row]))
    run_git(project, "update-ref", "refs/allnighter-team-board/asha/12345678", commit)
    shared.receive_board(project, "krish")
    assert shared.get(project, "idea") == "theirs"
    time.sleep(0.02)  # Windows' clock moves in steps
    shared.put(project, "idea", "ours")
    shared.receive_board(project, "krish")
    assert shared.get(project, "idea") == "ours"


def test_an_agent_hears_which_code_of_its_team_is_missing(project):
    def commit(text):
        (project / "app.py").write_text(text)
        run_git(project, "add", "app.py")
        run_git(project, "-c", "user.name=A", "-c", "user.email=a@example.com", "commit", "-qm", text)
        return run_git(project, "rev-parse", "HEAD").strip()

    run_git(project, "init", "-q")
    first, second = commit("one"), commit("two")
    task = {"title": "Login", "status": "done", "by": "asha", "commit": second}
    assert describe_missing_work(project, {"task/1": task}, "krish") == ""  # we have it already
    run_git(project, "reset", "-q", "--hard", first)
    assert f"git merge {second[:12]}" in describe_missing_work(project, {"task/1": task}, "krish")
    assert describe_missing_work(project, {"task/1": task}, "asha") == ""  # her own work
    assert "hasn't arrived" in describe_missing_work(project, {"task/1": {**task, "commit": "a" * 40}}, "krish")


@pytest.mark.parametrize("winners", [
    {"projects": ["a"], "lessons": ["b"]},  # each winner needs its own fields
    {"projects": [{"name": "a"}], "lessons": "One sentence"},
    {"projects": [{"name": "a"}], "lessons": ["b"], "open": "One sentence"},
])
def test_winners_are_saved_as_lists_so_that_the_app_can_show_them(project, winners):
    with pytest.raises(ValueError, match="must be a list"):
        save(project, "winners", winners)
