"""How careful the agents are with tokens, the list of their sessions, and what they do in plain words."""
import time

import pytest

from allnighter import agents, judge
from allnighter.activity import list_doings, say_plainly
from allnighter.board import get, put, read_board
from allnighter.cli import main
from allnighter.hack_commands import make_step_text
from allnighter.hackathon import choose_step, is_stuck, save
from allnighter.models import get_choice
from allnighter.pace import PACES, get_pace
from allnighter.sessions import count_today, describe_sessions, find_midnight, note_session, read_sessions, sessions_path
from allnighter.testing import find_looks
from tests.test_hackathon import TASK, list_work, project  # noqa: F401 (a fixture)
from tests.test_testing import BUG, FOUND, built, do_round, finish_everything  # noqa: F401 (a fixture)


def look_again(project, built, version):  # noqa: F811
    finish_everything(project)
    built["code"] = version
    put(project, "check", {"code_version": version, "problems": []})
    return find_looks(read_board(project), version)


def test_only_who_found_something_serious_looks_again(project, built):  # noqa: F811
    do_round(project, BUG)
    assert look_again(project, built, "v2") == ["user"], "the attacker and the reader of the code found nothing"
    save(project, "test", {**FOUND, "bugs": [BUG]})
    assert get(project, "test")["round"] == 2 and look_again(project, built, "v3") == [], "two rounds are enough"


def test_after_new_work_one_tester_looks(project, built):  # noqa: F811
    do_round(project)
    save(project, "tasks", [{**TASK, "title": "A new page"}])
    assert look_again(project, built, "v2") == ["user"]
    save(project, "test", FOUND)
    assert look_again(project, built, "v3") == []
    put(project, "pace", "saver")
    save(project, "tasks", [{**TASK, "title": "One more page"}])
    assert look_again(project, built, "v4") == []


def test_small_repairs_share_a_session(project, built):  # noqa: F811
    small = [{**BUG, "severity": "small", "title": f"Small bug {number}"} for number in range(4)]
    save(project, "test", {**FOUND, "bugs": small})
    text = make_step_text(project, "claude")
    assert "AFTER THAT, IN THIS SESSION" in text and [f"Small bug {number}" in text for number in range(4)] == [True, True, True, False]
    put(project, "pace", "thorough")
    assert "AFTER THAT" not in make_step_text(project, "claude")


def test_a_serious_bug_gets_a_session_of_its_own(project, built):  # noqa: F811
    save(project, "test", {**FOUND, "bugs": [BUG, {**BUG, "severity": "small", "title": "Small"}]})
    assert "AFTER THAT" not in make_step_text(project, "claude")


def test_testers_add_fewer_wishes(project, built):  # noqa: F811
    save(project, "test", {**FOUND, "bugs": [{**BUG, "severity": "better", "title": f"Wish {number}"} for number in range(3)]})
    assert sum(task["severity"] == "better" for task in list_work(project) if task.get("found_by")) == 1


@pytest.mark.parametrize("pace, stuck", [("saver", True), ("balanced", False), ("thorough", False)])
def test_when_improving_stops(pace, stuck):
    history = [{"total": 50, "time": 1}, {"total": 51, "time": 2}]
    assert is_stuck({"history": history, "pace": pace}) is stuck
    assert is_stuck({"history": history * 3, "pace": pace}), "all of them stop at some time"


def test_a_smaller_model_only_if_the_team_wants_it_and_nobody_chose(monkeypatch):
    monkeypatch.setattr("allnighter.models.read_choices", lambda: {})
    assert get_choice("claude", "work", "build") == {} and get_choice("claude", "work", "build", "saver") == {"model": "sonnet"}
    monkeypatch.setattr("allnighter.models.read_choices", lambda: {"claude": {"work": {"model": "opus"}}})
    assert get_choice("claude", "work", "build", "saver") == {"model": "opus"}


def test_the_team_chooses_in_the_terminal(project, monkeypatch, capsys):  # noqa: F811
    monkeypatch.chdir(project)
    main(["pace", "saver"])
    assert get_pace(read_board(project)) is PACES["saver"] and "Save tokens" in capsys.readouterr().out
    assert get_pace({"pace": "nonsense"}) is PACES["balanced"]


# ---------- The list of sessions ----------

def test_the_page_sees_where_the_tokens_went(project):  # noqa: F811
    note_session(project, "build", "claude", 50_000, 12, "The login", "It works")
    note_session(project, "test", "claude", 30_000, 5, result="nothing")
    note_session(project, "build", "claude", 20_000, 3, result="failed")
    with open(sessions_path(project), "a") as file:
        file.write('{"time": 5, "cut o')
    shown = describe_sessions(project)
    assert (shown["today"], shown["total"], shown["wasted"], shown["count"]) == (100_000, 100_000, 50_000, 3)
    assert [(step["step"], step["tokens"], step["sessions"], step["wasted"]) for step in shown["steps"]] == [("build", 70_000, 2, 20_000), ("test", 30_000, 1, 30_000)]
    assert shown["newest"][0]["result"] == "failed" and shown["days"][-1]["tokens"] == 100_000 and len(shown["days"]) == 14


def test_a_day_ends_at_midnight(project, monkeypatch):  # noqa: F811
    note_session(project, "build", "claude", 10)
    assert count_today(project) == 10 and len(read_sessions(project)) == 1
    tomorrow = find_midnight(days=1) + 1
    monkeypatch.setattr("allnighter.sessions.time.time", lambda: tomorrow)
    assert count_today(project) == 0


def test_no_key_gets_into_the_list(project):  # noqa: F811
    note_session(project, "talk", "claude", 1, title="use ghp_" + "a1B2" * 9, said="ok")
    assert "ghp_a1B2" not in sessions_path(project).read_text(encoding="utf-8")


# ---------- Plain words ----------

@pytest.mark.parametrize("line, words", [
    ("> npm test", "Runs the tests"), ("> cd app && npm run build", "Builds the project"), ("> cat > scripts/test-card.ts <<'E' /** films */ import {", "Writes scripts/test-card.ts"),
    ("> allnighter next claude", "Gets its next step"), ('> C:\\x\\allnighter.exe done 12 "ok"', "Marks the task as done"), ('> git -C x commit -m "test: npm test"', "Saves its work as a commit"),
    ("> npm run e2e -- --shard ⇒ Run the browser tests", "Run the browser tests"), ("> grep -rn login src", "Reads the code"), ("Edit C:\\a\\b\\src\\app.py", "Edits src/app.py"),
    ("WebSearch hackathon winners 2025", "Searches the web for hackathon winners 2025"), ("I read the task first.", "I read the task first."), ("> ./deploy.sh now", "Runs a command: deploy.sh"), ("Edit", "Edit"),
])
def test_nobody_has_to_read_bash(line, words):
    assert say_plainly(line) == words


def test_the_agents_own_words_for_a_command_are_kept():
    part = {"type": "tool_use", "name": "Bash", "input": {"command": "x=$(mktemp -d)\n" + "echo long;" * 90, "description": "Prepare a folder"}}
    printed = agents.describe_part(part)
    assert len(printed) < 300 and say_plainly(printed) == "Prepare a folder"
    assert list_doings(["Round 1: build", "> npm test", "> npm test", "", printed]) == ["Runs the tests", "Prepare a folder"]
