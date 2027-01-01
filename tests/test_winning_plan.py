"""Targeted tests for KRISHIV-PLAN Parts B1-B4, C1-C3, D2, and E1."""
import contextlib
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

from allnighter.board import get, put, read_board
from allnighter.cli import main
from allnighter.hackathon import (
    NOISE, add_note, add_tasks, ask_about_idea, close_doubt_if_resolved, confirm_for_me, edit_task,
    find_waiting, gap_points, has_flat_rankings, list_gap_points, list_open_tasks,
    make_board_note, read_tasks, share_out_tasks,
)
from allnighter.reminders import daily_agent_hint, maybe_notify, set_remind_me, should_remind, show_notification
from allnighter.settings import read_settings
from allnighter.waiting_line import describe_line, line_file, load_line, start_or_wait
from tests.test_hackathon import BRIEF, TASK, prepare, project  # noqa: F401
from tests.test_waiting_line import SlowWorker

if sys.platform == "win32":
    import winreg


# ---------- B1: minutes, sharing, default dates, everyone ----------

def test_b1_share_out_balances_people_tasks_by_minutes_and_keeps_names(project):
    prepare(project)
    ids = add_tasks(project, [
        {**TASK, "title": "Long human", "by_hand": True, "minutes": 60},
        {**TASK, "title": "Medium A", "by_hand": True, "minutes": 30},
        {**TASK, "title": "Medium B", "by_hand": True, "minutes": 30},
        {**TASK, "title": "Default mins", "by_hand": True},  # defaults to 15
        {**TASK, "title": "Already owned", "by_hand": True, "minutes": 45, "person": "ravi"},
    ])
    share_out_tasks(project, ["me", "asha", "ravi"])
    tasks = read_tasks(read_board(project))
    assert tasks[ids[4]]["person"] == "ravi", "chosen name never changed"
    assert all(tasks[tid].get("until") for tid in ids), "default until date set"
    loads = {"me": 0, "asha": 0, "ravi": 0}
    for tid in ids:
        t = tasks[tid]
        loads[t["person"]] += t.get("minutes", 15)
    assert max(loads.values()) - min(loads.values()) <= 15


def test_b1_everyone_task_waits_for_last_confirmation(project):
    prepare(project)
    tid = add_tasks(project, [{**TASK, "title": "Register everyone", "by_hand": True, "everyone": True}])[0]
    assert confirm_for_me(project, tid, "me", ["me", "asha", "ravi"]) == ["asha", "ravi"]
    assert read_tasks(read_board(project))[tid]["status"] == "open"
    assert confirm_for_me(project, tid, "asha", ["me", "asha", "ravi"]) == ["ravi"]
    assert read_tasks(read_board(project))[tid]["status"] == "open"
    assert confirm_for_me(project, tid, "ravi", ["me", "asha", "ravi"]) == []
    assert read_tasks(read_board(project))[tid]["status"] == "done"


# ---------- B2: structured waiting dicts ----------

def test_b2_waiting_returns_dicts_with_task_id_and_handles_done_when_in_title(project):
    prepare(project)
    tid = add_tasks(project, [{**TASK, "title": "Tricky. Done when: not split", "by_hand": True, "person": "asha", "minutes": 20}])[0]
    items = find_waiting(read_board(project), "v1")
    match = next(item for item in items if item["task"] == tid)
    assert match["page"] == "build"
    assert match["person"] == "asha"
    assert match["minutes"] == 20
    assert match["until"]


# ---------- B3: plan step forbids sending/signing up ----------

def test_b3_plan_step_forbids_sending_and_signing_up():
    from pathlib import Path
    text = (Path(__file__).parent.parent / "allnighter" / "steps" / "plan.md").read_text(encoding="utf-8")
    assert "Never send, post, sign up, or submit anything" in text
    assert '"ready"' in text and '"minutes"' in text


def test_agents_find_the_people_and_a_person_only_sends(project, monkeypatch):
    """The plan said "send 5 messages to people you know", and left the finding and the writing to the person."""
    steps = Path(__file__).parent.parent / "allnighter" / "steps"
    assert all("allnighter how people" in (steps / f"{name}.md").read_text(encoding="utf-8") for name in ("plan", "evidence", "talk"))
    assert "Never send anything yourself" in (steps / "people.md").read_text(encoding="utf-8")
    prepare(project)
    task_id = add_tasks(project, [{**TASK, "title": "Send 5 messages", "by_hand": True}])[0]
    monkeypatch.chdir(project)
    assert main(["task", task_id, "--ready", "Open .allnighter/messages.md. 15 messages are ready."]) == 0
    task = read_board(project)[f"task/{task_id}"]
    assert task["ready"].endswith("15 messages are ready.") and task["by_hand"] and task["title"] == "Send 5 messages"


# ---------- B4: reminders with fake clock ----------

def test_b4_reminders_respect_cooldown_quiet_hours_and_switch(project):
    day_time = datetime(2026, 12, 30, 14, 0).timestamp()
    night_time = datetime(2026, 12, 30, 23, 30).timestamp()
    urgent = [{"text": "Get API key. Done when: in .env", "person": "me", "first": True, "due": 0}]

    assert should_remind(urgent, day_time, last_sent=0, enabled=True)
    assert not should_remind(urgent, day_time + 60, last_sent=day_time, enabled=True), "cooldown"
    assert not should_remind(urgent, night_time, last_sent=0, enabled=True), "quiet at night"
    assert should_remind(urgent, night_time, last_sent=0, enabled=True, deadline=night_time + 3600), "deadline < 12h overrides quiet"
    assert not should_remind(urgent, day_time, last_sent=0, enabled=False), "switched off"

    assert not should_remind(urgent, day_time, last_sent=0, enabled=True, deadline=day_time - 60), "after the deadline nothing can be done"
    soon = [{"text": "Send the form", "due": day_time + 3600}]
    assert should_remind(soon, day_time) and not should_remind([{**soon[0], "due": day_time + 48 * 3600}], day_time)


def test_b4_a_real_task_reaches_the_person_who_has_it(project):
    """The list of what waits said nothing about dates or what is first, so no reminder ever came."""
    noon, sent = datetime(2026, 12, 30, 14, 0).timestamp(), []
    take = lambda *words: sent.append(words) or True
    prepare(project)
    later, own = add_tasks(project, [{**TASK, "title": "Ask two parents", "by_hand": True}, {**TASK, "title": "Get the key", "done_when": "it is in .env", "by_hand": True}])
    put(project, f"task/{own}", {**get(project, f"task/{own}"), "person": "asha", "due": noon + 3600})
    items = find_waiting(read_board(project), "v1")

    assert not maybe_notify(project, items, "ravi", now=noon, notifier=take), "it's asha's task, and nothing else is near"
    assert not maybe_notify(project, items, "asha", now=noon, notifier=lambda *_: False), "Windows didn't take it"
    assert maybe_notify(project, items, "asha", now=noon, address="http://127.0.0.1:8787", notifier=take)
    assert sent == [("Allnighter needs you", "Get the key", f"http://127.0.0.1:8787/#/build/{own}")]
    assert not maybe_notify(project, items, "asha", now=noon + 60, notifier=take)

    set_remind_me(project, False)
    assert not maybe_notify(project, items, "asha", now=noon + 5 * 3600, notifier=take) and read_settings(project)["remind_me"] is False


def test_b4_the_agent_says_it_once_a_day(project):
    noon, items = datetime(2026, 12, 30, 14, 0).timestamp(), [{"text": "Get the key. Done when: it is in .env", "person": "asha"}]
    assert daily_agent_hint(project, lambda: items, "ravi", now=noon) == ""
    assert "in one sentence" in (said := daily_agent_hint(project, lambda: items, "asha", now=noon)) and said.endswith("Get the key")
    assert daily_agent_hint(project, lambda: pytest.fail("this takes a moment, so only when it's time"), "asha", now=noon + 600) == ""


@pytest.mark.skipif(sys.platform != "win32", reason="notifications of Windows")
def test_b4_no_word_of_a_task_becomes_a_command(monkeypatch):
    """PowerShell reads a curly quote as a quote. A task called "Ask the guest’ + (...) + ’" ran as a command."""
    seen, title = {}, "Ask the guest’ + (Write-Output INJECTED) + ’ now $(calc) `\n \x07"
    monkeypatch.setattr(winreg, "CreateKey", lambda *_: contextlib.nullcontext())
    monkeypatch.setattr(winreg, "SetValueEx", lambda *_: None)
    monkeypatch.setattr(subprocess, "run", lambda command, env, **_: seen.update(command=command, env=env) or subprocess.CompletedProcess(command, 0))
    assert show_notification("Allnighter needs you", title, "http://127.0.0.1:8787/#/build/a1", app="AllnighterTest")
    assert "guest" not in " ".join(seen["command"]) and "a1" not in " ".join(seen["command"])
    assert seen["env"]["ALLNIGHTER_TEXT"] == title.replace("\x07", " ").replace("\n", " ")


# ---------- C1: gap points and task ordering ----------

def test_c1_gap_points_math_validation_and_priority(project):
    sample = [
        {"criterion": "Technical implementation", "weight": 25, "ours": 5.0, "best": 8.5},
        {"criterion": "Impact", "weight": 30, "ours": 6.0, "best": 8.0},
        {"criterion": "Presentation", "weight": 10, "ours": 4.0, "best": 8.0},
        {"criterion": "Innovation", "weight": 20, "ours": 7.0, "best": 8.5},
        {"criterion": "Accessibility", "weight": 15, "ours": 6.0, "best": 8.0},
    ]
    assert [gap_points(g) for g in sample] == [8.8, 6.0, 4.0, 3.0, 3.0]
    assert list_gap_points({"gaps": list(reversed(sample))})[0]["criterion"] == "Technical implementation"

    brief = {**BRIEF, "criteria": [{"name": "Technical implementation", "weight": 25, "means": "x", "quote": "x"}, {"name": "Impact", "weight": 30, "means": "x", "quote": "x"}]}
    put(project, "brief", {**brief, "deadline_time": time.time() + 48 * 3600, "started": time.time() - 3600})
    put(project, "ranking", {"gaps": sample[:2], "code_version": "v1", "time": 1, "rank": 5, "of": 10, "total": 60})
    with pytest.raises(ValueError, match="Unknown criterion"):
        add_tasks(project, [{**TASK, "title": "Bad", "criterion": "Nonexistent"}])

    with pytest.raises(ValueError, match="Unknown criterion"):
        edit_task(project, "new", title="Bad", done_when="x", criterion="Nonexistent")
    add_tasks(project, [
        {**TASK, "title": "No criterion", "first": False},
        {**TASK, "title": "Impact task", "criterion": "Impact", "first": False},
        {**TASK, "title": "Tech task", "criterion": "Technical implementation", "first": False},
    ])
    ordered = [t["title"] for t in list_open_tasks(read_board(project), "me")]
    assert ordered == ["Tech task", "Impact task", "No criterion"]


# ---------- C2: put it online once main path works ----------

def test_c2_online_item_appears_after_main_path_and_clears_with_link(project):
    prepare(project, {**TASK, "title": "Main", "first": True})
    assert not any("Put it online" in i["text"] for i in find_waiting(read_board(project), "v1"))

    tid = next(name for name, task in read_tasks(read_board(project)).items() if task["title"] == "Main")
    put(project, f"result/{tid}", {"status": "done", "result": "ok", "time": time.time()})
    assert find_waiting(read_board(project), "v1")[0]["text"] == "Put it online. Judges can't try it yet."

    put(project, "online", "https://example.github.io/app")
    assert not any("Put it online" in i["text"] for i in find_waiting(read_board(project), "v1"))

    put(project, "online", None)
    put(project, "brief", {**get(project, "brief"), "frontend": False})
    assert not any("Put it online" in i["text"] for i in find_waiting(read_board(project), "v1"))


# ---------- C3: flat comparisons and updating doubt question ----------

def test_c3_flat_comparisons_and_updated_idea_question(project):
    prepare(project)
    put(project, "history", [{"total": 55}, {"total": 57}, {"total": 58}])
    assert has_flat_rankings(read_board(project))
    put(project, "history", [{"total": 55}, {"total": 57}, {"total": 57 + NOISE + 2}])
    assert not has_flat_rankings(read_board(project))

    assert ask_about_idea(project, "place 27 of 32")
    assert ask_about_idea(project, "place 31 of 36")
    doubts = [t for t in read_tasks(read_board(project)).values() if t.get("doubt")]
    assert len(doubts) == 1 and "place 31 of 36" in doubts[0]["title"]
    assert close_doubt_if_resolved(project, doubts[0]["idea"])
    put(project, "task/d0", {**doubts[0], "title": "Decide if it is still right. The council thinks that judges forget it", "status": "open"})
    assert not close_doubt_if_resolved(project, doubts[0]["idea"]), "a better score doesn't answer the council"
    put(project, "task/d0", None)
    assert not any(t.get("doubt") and t["status"] == "open" for t in read_tasks(read_board(project)).values())


# ---------- D2: short decisions and author separation ----------

def test_d2_people_notes_complete_and_not_pushed_out_by_agents(project):
    prepare(project)
    long_person = "Use SQLite in local mode so judges run zero setup. " * 7  # ~360 chars
    assert 300 < len(long_person) < 500
    add_note(project, long_person, by="person")

    with pytest.raises(ValueError, match="at most 200 characters"):
        add_note(project, "a" * 201, by="agent")

    for i in range(12):
        add_note(project, f"Agent note {i}", by="agent")

    note = make_board_note(project, "claude")
    assert long_person in note, "person decision reaches agent complete and isn't pushed out"


# ---------- E1: waiting line survives restart ----------

def test_e1_waiting_line_persists_paused_drops_done_and_handles_corrupt(project):
    prepare(project, {**TASK, "title": "A"}, {**TASK, "title": "B"}, {**TASK, "title": "C"})
    ids = [tid for tid, t in read_tasks(read_board(project)).items() if not t.get("by_hand")]
    w1 = SlowWorker(project)
    w1.job = {"name": "check", "started": 1, "ended": None, "result": ""}
    for tid in ids:
        start_or_wait(project, w1, {"what": "task", "id": tid, "agent": "claude"}, lambda d: None)
    assert line_file(project).is_file()

    # Mark one task done before "restart"
    put(project, f"result/{ids[1]}", {"status": "done", "result": "done", "time": time.time()})
    w2 = SlowWorker(project)
    state = describe_line(project, w2, read_board(project))
    assert state["is_paused"] is True
    assert [item["task"] for item in state["waiting"]] == [ids[0], ids[2]]
    assert state["left_out"]["task"] == ids[1]

    # Corrupt file doesn't crash
    line_file(project).write_text("{broken json", encoding="utf-8")
    w3 = SlowWorker(project)
    load_line(project, w3)
    assert w3.waiting == []
