"""The board, the brief, the time and the choice of the next step."""
import time

import pytest

from allnighter import board as shared
from allnighter.hack_commands import make_step_text
from allnighter.hackathon import (
    HOUR, add_note, check_brief, choose_step, finish_task, get_phase, is_stuck, list_open_tasks, make_board_note, save, take_next,
)
from tests.helpers import read_note, run_hook

BRIEF = {
    "name": "Test Hack", "deadline": "2099-01-31T17:00:00+05:30", "must": ["public repository"], "frontend": True,
    "criteria": [{"name": "Impact", "weight": 60}, {"name": "Quality", "weight": 40}],
}
IDEA = {
    "name": "SafePlate", "one_line": "Parents see what is safe to eat.", "user": "a parent", "main_path": "paste a menu",
    "features": ["Menu check"], "different": "any menu", "evidence": ["5 parents"], "approved_by": "Asha",
}
TASK = {"title": "Main path", "done_when": "it works", "kind": "feature"}


@pytest.fixture
def project(tmp_path):
    (tmp_path / ".allnighter").mkdir()
    (tmp_path / ".allnighter" / "settings.json").write_text("{}")
    (tmp_path / "app.py").write_text("x = 1\n")
    return tmp_path


def prepare(project, *tasks):
    save(project, "brief", BRIEF)
    save(project, "winners", {"projects": ["a"], "lessons": ["b"]})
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
])
def test_a_wrong_brief_is_explained(change, words):
    with pytest.raises(ValueError, match=words):
        check_brief({**BRIEF, **change})


def test_an_idea_must_be_narrow(project):
    with pytest.raises(ValueError, match="At most 6"):
        save(project, "idea", {**IDEA, "features": list("abcdefg")})


def test_a_submission_must_answer_every_requirement(project):
    save(project, "brief", BRIEF)
    with pytest.raises(ValueError, match="public repository"):
        save(project, "submission", {"must": {"something else": "x"}})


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
    save(project, "winners", {"projects": ["a"], "lessons": ["b"]})
    assert step() == "idea"
    save(project, "idea", IDEA)
    assert step() == "plan"
    save(project, "tasks", [TASK])
    assert step() == "build"
    finish_task(project, list_open_tasks(shared.read_board(project))[0]["id"], "works")
    assert step() == "check"
    shared.put(project, "check", {"code_version": "v1", "problems": ["broken"]})
    assert step() == "fix"
    shared.put(project, "check", {"code_version": "v1", "problems": []})
    assert step() == "rank"
    shared.put(project, "ranking", {"code_version": "v1", "rank": 9})
    assert step() == "improve"
    shared.put(project, "ranking", {"code_version": "v1", "rank": 2})
    assert step() == "evidence"
    shared.put(project, "evidence/1", {"verified": True})
    assert step() == "video"
    shared.put(project, "video", {})
    assert step() == "submit"
    save(project, "submission", {"must": {"public repository": "https://..."}})
    assert step() == "done"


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


def test_a_freeze_leaves_only_fixes(project):
    prepare(project, TASK, {**TASK, "title": "bug", "kind": "fix"})
    brief = shared.get(project, "brief")
    shared.put(project, "brief", {**brief, "started": time.time() - 99 * HOUR, "deadline_time": time.time() + HOUR})
    assert [task["title"] for task in list_open_tasks(shared.read_board(project))] == ["bug"]


def test_a_step_holds_only_what_the_agent_needs(project):
    prepare(project, {**TASK, "first": True})
    text = make_step_text(project, "claude")
    assert "STEP: Do this one task." in text and "Main path" in text and "Judges will see this interface" in text
    assert "STEP: Read the hackathon." not in text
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
