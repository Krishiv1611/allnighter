"""`allnighter team`. Only GitHub's API is replaced; Git really pushes to local repositories."""
import json
import os
import re
import socket
import threading
import time
from contextlib import closing

import pytest

from allnighter import board, github, locks, team, team_sync
from allnighter.agents import read_message
from allnighter.briefing import describe_task
from allnighter.cli import main
from allnighter.git_tools import git
from allnighter.hack_commands import make_step_text
from allnighter.people import take_name
from allnighter.storage import read_events
from allnighter.tasks import NAMES_STEP, RUN_PROMPT, find_tasks
from allnighter.team_notes import make_team_changes_note, make_team_note
from allnighter.team_save import fetch_team, list_saves, save_work, send_work
from allnighter.team_sync import allnighter_file, read_state, save_for_team, write_json
from tests.helpers import look_at, record, run_hook, work_halfway
from tests.test_hackathon import TASK, prepare


class GitHub:
    """Answers like GitHub's API for one person."""

    def __init__(self):
        self.people = ["krish", "asha", "ravi"]
        self.me, self.is_owner = "krish", True
        self.team = None  # the private repository, once it exists
        self.invitations, self.calls = [], []

    def answer(self, project, *arguments, text=None):
        command = " ".join(arguments)
        self.calls.append(command)
        if command == "auth status":
            return ""
        if command == "api user":
            return json.dumps({"login": self.me})
        if command.startswith("repo view"):
            return json.dumps({"nameWithOwner": "krish/shop"})
        if command.startswith("repo create krish/shop-allnighter --private"):
            self.team = {"private": True, "permissions": {"admin": True}}
            return ""
        if "invitations" in command:
            if "PATCH" in command:
                self.team, self.invitations = {"private": True, "permissions": {"admin": False}}, []
                return ""
            return json.dumps(self.invitations)
        if "shop-allnighter/collaborators?" in command:
            return json.dumps([{"login": "krish", "permissions": {"push": True}}])
        if "shop/collaborators?" in command:
            return json.dumps([{"login": name, "permissions": {"push": True}} for name in self.people])
        if command == "api repos/krish/shop-allnighter":
            if self.team is None:
                raise ValueError("GitHub said: Not Found (HTTP 404)")
            return json.dumps(self.team)
        if command == "api repos/krish/shop":
            return json.dumps({"private": False, "permissions": {"admin": self.is_owner}})
        return ""


@pytest.fixture
def api(monkeypatch):
    fake = GitHub()
    monkeypatch.setattr(github, "run_gh", fake.answer)
    return fake


@pytest.fixture
def no_background(monkeypatch):
    monkeypatch.setattr(team, "start_saving", lambda project, now=False: None)
    monkeypatch.setattr(team, "fetch_team", lambda project, url: None)


def join(folder, repositories, me):
    write_json(allnighter_file(folder, "team.json"), {"repository": "krish/shop-allnighter", "url": repositories["team"], "me": me})


@pytest.fixture
def both_in_team(krish, asha, repositories, api):
    api.team = {"private": True, "permissions": {"admin": True}}
    join(krish, repositories, "krish")
    join(asha, repositories, "asha")
    return krish, asha


def add_login(krish):
    task = record(krish, "prompt", "Add email login", session="k1")
    record(krish, "plan", "1. hash\n2. route\n3. logout", session="k1")
    record(krish, "edit", "app.py", session="k1")
    record(krish, "command", "pytest", session="k1", passed=False, output="AssertionError: None")
    work_halfway(krish)
    return task


# ---------- Joining ----------

def test_what_we_did_before_the_team_stays_ours(krish, api, no_background):
    """Until then we are "me". Our vote and our chat were lost, and teammates read that they had chosen the idea themselves."""
    api.team = {"private": True, "permissions": {"admin": True}}
    board.put(krish, "vote/me", "MenuGuard")
    board.put(krish, "talk/me/1a", {"text": "Why?", "time": 1})
    board.put(krish, "usage/me/claude", 5)
    board.put(krish, "idea", {"name": "MenuGuard", "approved_by": "me"})
    board.put(krish, "finding/1", {"person": "me", "topic": "me"})
    team.start_team(krish, "krish", ["krish"], "krish/shop-allnighter", False)
    saved = board.read_board(krish)
    assert (saved["vote/krish"], saved["talk/krish/1a"]["text"], saved["usage/krish/claude"]) == ("MenuGuard", "Why?", 5)
    assert (saved["idea"]["approved_by"], saved["finding/1"]) == ("krish", {"person": "krish", "topic": "me"})
    assert not [key for key in saved if "/me" in key]


def test_a_job_of_the_page_never_asks_on_a_terminal(krish, monkeypatch):
    """It has no window. Windows calls its empty input a terminal all the same, so the button waited for an answer that nobody could type."""
    asked = []
    monkeypatch.setattr(github, "run_gh", lambda *_: (_ for _ in ()).throw(ValueError("You are not logged in")))
    monkeypatch.setattr(github.subprocess, "run", lambda *arguments, **_: asked.append(arguments))
    monkeypatch.setattr("sys.stdin", open(os.devnull))
    with pytest.raises(ValueError, match="Sign in to GitHub first"):
        github.sign_in(krish)
    assert not asked


def join_for_real(folder, repositories, monkeypatch, me):
    """Like the button on the page Team, but the team's repository is a folder of this test."""
    monkeypatch.setattr(team, "start_saving", lambda project, now=False: None)
    monkeypatch.setattr(team, "fetch_team", lambda project, url: fetch_team(project, repositories["team"]))
    team.start_team(folder, me, ["krish", "asha"], "krish/shop-allnighter", False)
    join(folder, repositories, me)


def test_whoever_joins_later_does_not_replace_the_teams_plan(krish, asha, repositories, api, monkeypatch, capsys):
    """The newest value counts. So a plan that somebody made alone, to try Allnighter, replaced the team's on every laptop."""
    api.team = {"private": True, "permissions": {"admin": True}}
    board.put(krish, "brief", {"name": "Hack 1"})
    board.put(krish, "idea", {"name": "MenuGuard"})
    board.put(krish, "member/ravi", {"in": False})
    join_for_real(krish, repositories, monkeypatch, "krish")
    sync(krish, repositories)
    assert board.read_board(krish)["idea"]["name"] == "MenuGuard"  # nobody was there before, so ours is the team's

    board.put(asha, "brief", {"name": "Tryout"})
    board.put(asha, "idea", {"name": "Test idea"})
    board.put(asha, "task/9", {"title": "Only a test"})
    board.put(asha, "finding/1", {"person": "me", "summary": "Parsers fail on photos"})
    board.put(asha, "about/me", "I know React")
    board.put(asha, "note/1", {"text": "Only use blue", "time": 1})
    (asha / ".allnighter" / "sources").mkdir()
    (asha / ".allnighter" / "sources" / "rules.txt").write_text("The rules of the tryout")
    join_for_real(asha, repositories, monkeypatch, "asha")
    for folder in (asha, krish, asha):
        sync(folder, repositories)
    for folder in (krish, asha):
        saved = board.read_board(folder)
        assert (saved["brief"]["name"], saved["idea"]["name"], saved["about/asha"]) == ("Hack 1", "MenuGuard", "I know React")
        assert "task/9" not in saved and saved["finding/1"]["person"] == "asha" and saved["member/ravi"] == {"in": False}
    old, = (asha / ".allnighter" / "old").glob("*/board.json")
    assert json.loads(old.read_text(encoding="utf-8"))["idea"]["name"] == "Test idea" and old.parent.name in capsys.readouterr().out
    assert (old.parent / "sources" / "rules.txt").exists() and not (asha / ".allnighter" / "sources").exists(), "our agents would read the rules of the tryout"
    assert "note/1" not in board.read_board(krish), "every agent follows notes"


def test_whoever_deleted_a_tryout_does_not_delete_the_teams_plan(krish, asha, repositories, api, monkeypatch):
    """ "Nothing" with a newer time won too, and the plan disappeared on every laptop."""
    api.team = {"private": True, "permissions": {"admin": True}}
    board.put(krish, "brief", {"name": "Hack 1"})
    join_for_real(krish, repositories, monkeypatch, "krish")
    sync(krish, repositories)
    for value in ({"name": "Tryout"}, None):
        board.put(asha, "brief", value)
    join_for_real(asha, repositories, monkeypatch, "asha")
    for folder in (asha, krish, asha):
        sync(folder, repositories)
    assert board.read_board(krish)["brief"] == board.read_board(asha)["brief"] == {"name": "Hack 1"}


def test_the_owner_can_leave_and_come_back(krish, asha, repositories, api, monkeypatch):
    """`team off` deletes our saves on GitHub, so it looked as if we were new. Our own values may neither vanish nor get a new time."""
    api.team = {"private": True, "permissions": {"admin": True}}
    board.put(krish, "idea", {"name": "MenuGuard", "approved_by": "me"})
    for folder, me in ((krish, "krish"), (asha, "asha")):
        join_for_real(folder, repositories, monkeypatch, me)
        sync(folder, repositories)
    board.add_number(krish, "usage/krish/claude", 1000)
    sync(krish, repositories)
    team.delete_my_saves(krish, repositories["team"], "krish")
    (krish / ".allnighter" / "team.json").unlink()
    (krish / ".allnighter" / "team_state.json").unlink()
    board.add_number(krish, "usage/me/claude", 7)
    before = board.read_rows(krish)["idea"]["time"]
    time.sleep(0.05)
    board.put(asha, "idea", {"name": "Better", "approved_by": "asha"})
    sync(asha, repositories)
    join_for_real(krish, repositories, monkeypatch, "krish")
    sync(krish, repositories)
    saved = board.read_board(krish)
    assert before and saved["idea"]["name"] == "Better" and saved["usage/krish/claude"] == 1007


def test_old_values_keep_their_time_and_other_peoples_stay_theirs(krish):
    now = time.time()
    board.put(krish, "idea", {"name": "MenuGuard", "approved_by": "me"})
    board.claim(krish, "claim/rank", "me/claude", 60)
    with closing(board.open_board(krish)) as connection:
        connection.execute("UPDATE board SET time = ?", (now - 3 * 24 * 3600,))
        connection.execute("INSERT INTO board VALUES ('vote/me', '\"NightNurse\"', 'asha', ?)", (now,))  # an old version of a teammate wrote this
        connection.commit()
    take_name(krish, "krish")
    rows = board.read_rows(krish)
    assert rows["idea"]["value"]["approved_by"] == "krish" and rows["idea"]["time"] < now - 24 * 3600
    assert locks.find_holder(rows, "rank") == "", "an agent that crashed three days ago does nothing"
    assert "vote/krish" not in rows


def test_a_plan_stays_if_the_team_has_none_yet(krish, asha, repositories, api, monkeypatch):
    api.team = {"private": True, "permissions": {"admin": True}}
    join_for_real(krish, repositories, monkeypatch, "krish")
    sync(krish, repositories)
    board.put(asha, "idea", {"name": "MenuGuard"})
    join_for_real(asha, repositories, monkeypatch, "asha")
    for folder in (asha, krish):
        sync(folder, repositories)
    assert board.read_board(krish)["idea"]["name"] == "MenuGuard"


def test_the_owner_creates_the_team_after_agreeing(krish, api, no_background, monkeypatch, capsys):
    monkeypatch.chdir(krish)
    monkeypatch.setattr("builtins.input", lambda question: "y")

    assert main(["team", "on"]) == 0

    output = capsys.readouterr().out
    assert "krish/shop-allnighter (private on GitHub)" in output and "People: krish, asha, ravi" in output
    assert any("actions/permissions" in call and "enabled=false" in call for call in api.calls)
    invited = [call for call in api.calls if "shop-allnighter/collaborators/" in call]
    assert len(invited) == 2 and not any("collaborators/krish" in call for call in invited)
    assert json.loads(allnighter_file(krish, "team.json").read_text())["me"] == "krish"


def test_being_alone_is_explained(krish, api, no_background, monkeypatch, capsys):
    api.people = ["krish"]
    monkeypatch.chdir(krish)
    monkeypatch.setattr("builtins.input", lambda question: "y")
    main(["team", "on"])
    assert "Add your teammates as collaborators on GitHub" in capsys.readouterr().out


def test_saying_no_changes_nothing(krish, api, no_background, monkeypatch, capsys):
    monkeypatch.chdir(krish)
    monkeypatch.setattr("builtins.input", lambda question: "n")
    assert main(["team", "on"]) == 0
    assert api.team is None and not allnighter_file(krish, "team.json").exists()


def test_a_teammate_only_runs_the_same_command(asha, api, no_background, monkeypatch):
    api.me, api.is_owner = "asha", False
    api.invitations = [{"id": 7, "repository": {"full_name": "krish/shop-allnighter"}}]
    monkeypatch.chdir(asha)
    monkeypatch.setattr("builtins.input", lambda question: "y")

    assert main(["team", "on"]) == 0
    assert json.loads(allnighter_file(asha, "team.json").read_text())["me"] == "asha"
    assert not any("repo create" in call for call in api.calls)


def test_a_teammate_who_is_too_early_is_told_who_to_ask(asha, api, no_background, monkeypatch, capsys):
    api.me, api.is_owner = "asha", False
    monkeypatch.chdir(asha)
    assert main(["team", "on"]) == 1
    assert "Ask krish to run: allnighter team on" in capsys.readouterr().out


def test_a_public_team_repository_is_refused(krish, api, no_background, monkeypatch, capsys):
    api.team = {"private": False, "permissions": {"admin": True}}
    monkeypatch.chdir(krish)
    assert main(["team", "on"]) == 1
    assert "public" in capsys.readouterr().out


# ---------- Saving and taking ----------

def test_a_teammates_agent_can_finish_my_work(both_in_team, repositories, monkeypatch, capsys):
    krish, asha = both_in_team
    task = add_login(krish)
    save_for_team(krish)
    assert read_state(krish)["problem"] == ""
    fetch_team(asha, repositories["team"])

    note = make_team_note(asha)
    assert 'krish: "Add email login"' in note and f"team take krish {task}" in note
    # A real agent once rewrote everything, because it didn't know that the code was missing here.
    assert "Their code is not in this copy yet." in note
    assert "It is safe: it changes no existing branch" in note and "before you change any file" in note

    monkeypatch.chdir(asha)
    assert main(["team", "take", "Krish"]) == 0  # GitHub names ignore capital letters
    text = capsys.readouterr().out
    assert f"new branch allnighter/krish-{task}" in text
    assert "PLAN\n  1. hash\n  2. route\n  3. logout" in text
    assert "AssertionError: None" in text
    assert "Your code is different" not in text
    assert (asha / "app.py").read_text() == "def login():\n    return 'half'\n"


def test_the_session_that_took_the_work_joins_it(both_in_team, repositories, monkeypatch):
    krish, asha = both_in_team
    task = add_login(krish)
    save_for_team(krish)
    record(asha, "prompt", "finish the login", session="a1", agent="codex")
    monkeypatch.chdir(asha)
    main(["team", "take", "krish"])
    record(asha, "command", f'"C:/my tools/allnighter.exe" team take krish {task}', session="a1", agent="codex", passed=True)
    record(asha, "edit", "app.py", session="a1", agent="codex")

    newest = find_tasks(read_events(asha))[0]
    assert "Add email login" in [request for request in describe_task(asha, newest)["requests"]]
    assert "3. logout" in describe_task(asha, newest)["text"]

    save_for_team(asha)  # her progress goes back, and names the task it continues
    fetch_team(krish, repositories["team"])
    assert next(save for save in list_saves(krish) if save["person"] == "asha")["continues"] == f"krish/{task}"
    note = make_team_note(krish)
    assert "asha took your task" in note and "team take asha" in note


def test_a_save_from_before_joining_is_removed(both_in_team, repositories, monkeypatch):
    # In a real trial, Asha's agent looked around first, and that was saved as a task of its own.
    krish, asha = both_in_team
    task = add_login(krish)
    save_for_team(krish)
    record(asha, "prompt", "finish the login", session="a1")
    record(asha, "command", "ls", session="a1", passed=True)
    save_for_team(asha)
    monkeypatch.chdir(asha)
    main(["team", "take", "krish"])
    record(asha, "command", f"allnighter team take krish {task}", session="a1", passed=True)
    record(asha, "edit", "app.py", session="a1")
    save_for_team(asha)

    fetch_team(krish, repositories["team"])
    from_asha = [save for save in list_saves(krish) if save["person"] == "asha"]
    assert len(from_asha) == 1
    assert from_asha[0]["goal"].startswith("Add email login")  # the real goal comes first
    assert find_tasks(read_events(asha))[0]["goal"] == "Add email login"


def test_unfinished_work_stays_untouched_and_the_agent_is_told_where_to_go(both_in_team, monkeypatch, capsys):
    krish, asha = both_in_team
    add_login(krish)
    save_for_team(krish)
    (asha / "app.py").write_text("ASHA IS WORKING")
    before = look_at(asha)
    monkeypatch.chdir(asha)

    assert main(["team", "take", "krish"]) == 0

    assert look_at(asha) == before
    text = capsys.readouterr().out
    folder = next(path for path in asha.parent.iterdir() if path.name.startswith("asha-krish-"))
    assert str(folder) in text and "Don't edit it from this session" in text
    assert (folder / ".allnighter" / "team.json").exists()
    assert find_tasks(read_events(folder))[0]["goal"] == "Add email login"


def test_a_busy_teammate_keeps_both_tasks(both_in_team, repositories, monkeypatch):
    krish, asha = both_in_team
    add_login(krish)
    save_for_team(krish)
    record(asha, "prompt", "Fix the footer", session="a1")
    record(asha, "edit", "footer.css", session="a1")
    (asha / "footer.css").write_text("footer {}")
    save_for_team(asha)
    monkeypatch.chdir(asha)
    main(["team", "take", "krish"])

    # She opens an agent in the new folder, as the text asked her to.
    folder = next(path for path in asha.parent.iterdir() if path.name.startswith("asha-krish-"))
    received = find_tasks(read_events(folder))[0]["id"]
    record(folder, "prompt", "continue", session="a2")
    record(folder, "joined", str(received), session="a2")
    record(folder, "edit", "app.py", session="a2")
    save_for_team(folder)

    fetch_team(krish, repositories["team"])
    goals = {save["goal"].splitlines()[0] for save in list_saves(krish) if save["person"] == "asha"}
    assert goals == {"Fix the footer", "Add email login"}


def test_the_third_person_hears_who_has_it(both_in_team, repositories, monkeypatch, capsys):
    krish, asha = both_in_team
    add_login(krish)
    save_for_team(krish)
    monkeypatch.chdir(asha)
    main(["team", "take", "krish"])

    join(krish, repositories, "ravi")  # now look at it as Ravi
    fetch_team(krish, repositories["team"])
    assert "asha has already taken it" in make_team_note(krish)
    monkeypatch.chdir(krish)
    assert main(["team", "take", "krish"]) == 1
    assert "asha already has this task" in capsys.readouterr().out


def test_files_that_stayed_behind_are_named(both_in_team, monkeypatch, capsys):
    krish, asha = both_in_team
    add_login(krish)
    (krish / ".env").write_text("SECRET=1")
    save_for_team(krish)
    monkeypatch.chdir(asha)
    main(["team", "take", "krish"])
    assert ".env (secret file)" in capsys.readouterr().out


# ---------- Control and problems ----------

def test_nothing_is_sent_if_the_repository_became_public(both_in_team, repositories, api):
    krish, _ = both_in_team
    add_login(krish)
    api.team["private"] = False
    save_for_team(krish)
    assert git(repositories["team"], "for-each-ref") == ""
    assert "isn't private" in read_state(krish)["problem"]
    assert "couldn't save this project's work" in make_team_note(krish)


def test_a_failed_save_is_tried_again(both_in_team, repositories):
    krish, _ = both_in_team
    add_login(krish)
    join(krish, {"team": str(krish / "nowhere.git")}, "krish")
    save_for_team(krish)
    assert read_state(krish)["problem"] != ""

    join(krish, repositories, "krish")
    save_for_team(krish)
    assert read_state(krish)["problem"] == "" and "refs/allnighter/krish" in git(repositories["team"], "for-each-ref")


def test_old_tasks_stay_home_and_the_newest_comes_first(both_in_team, repositories, monkeypatch):
    krish, asha = both_in_team
    now = time.time()
    for days_ago, goal in [(20, "Old work"), (0.5, "This morning"), (0, "Right now")]:
        monkeypatch.setattr("allnighter.storage.time.time", lambda: now - days_ago * 24 * 3600)
        record(krish, "prompt", goal, session=goal)
        record(krish, "edit", "app.py", session=goal)
    monkeypatch.setattr("allnighter.storage.time.time", lambda: now)
    save_for_team(krish)
    fetch_team(asha, repositories["team"])

    assert [save["goal"] for save in list_saves(asha)] == ["Right now", "This morning"]
    note = make_team_note(asha)
    right_now, this_morning = (line for line in note.splitlines() if line.startswith("- krish"))
    assert "may still be working" in right_now and "may still be working" not in this_morning


def test_the_background_program_also_fetches_large_work(both_in_team, repositories, monkeypatch):
    krish, asha = both_in_team
    add_login(krish)
    save_for_team(krish)
    monkeypatch.setattr("sys.argv", ["team_sync.py", str(asha), "0"])
    team_sync.main()
    assert "Add email login" in make_team_note(asha)


@pytest.mark.parametrize("wait, expected", [("0", ["save", "fetch"]), ("60", ["fetch", "save"])])
def test_at_the_limit_saving_comes_first(krish, monkeypatch, wait, expected):
    done = []
    monkeypatch.setattr(team_sync, "fetch_everything", lambda project: done.append("fetch"))
    monkeypatch.setattr(team_sync, "save_with_retries", lambda project: done.append("save"))
    monkeypatch.setattr(team_sync.time, "sleep", lambda seconds: None)
    monkeypatch.setattr("sys.argv", ["team_sync.py", str(krish), wait])
    team_sync.main()
    assert done == expected


def test_a_damaged_team_file_is_reported(both_in_team):
    krish, _ = both_in_team
    allnighter_file(krish, "team.json").write_text("{ broken")
    assert "team mode has stopped" in make_team_note(krish) and "allnighter team on" in make_team_note(krish)


def test_nothing_is_sent_twice(both_in_team, monkeypatch):
    krish, _ = both_in_team
    add_login(krish)
    save_for_team(krish)
    monkeypatch.setattr(team_sync, "send_work", lambda *arguments: pytest.fail("sent again"))
    save_for_team(krish)


def test_off_waits_for_a_running_save(both_in_team, repositories, monkeypatch):
    krish, _ = both_in_team
    add_login(krish)
    assert team_sync.get_lock(krish)  # a save is running right now

    def finish_that_save():
        time.sleep(1.5)
        save_work(krish, "krish", 1, {"goal": "x", "text": "x"})
        send_work(krish, repositories["team"], "krish", 1)
        team_sync.free_lock(krish)

    running = threading.Thread(target=finish_that_save)
    running.start()
    monkeypatch.chdir(krish)
    assert main(["team", "off"]) == 0
    running.join()
    assert git(repositories["team"], "for-each-ref") == ""


def test_off_also_stops_the_separate_folders(both_in_team, repositories, monkeypatch):
    krish, asha = both_in_team
    add_login(krish)
    save_for_team(krish)
    (asha / "draft.txt").write_text("busy")
    monkeypatch.chdir(asha)
    main(["team", "take", "krish"])
    folder = next(path for path in asha.parent.iterdir() if path.name.startswith("asha-krish-"))

    main(["team", "off"])
    record(folder, "edit", "app.py", session="a2")
    save_for_team(folder)
    assert "refs/allnighter/asha" not in git(repositories["team"], "for-each-ref")


def test_a_deleted_record_does_not_stop_saving_or_delete_old_saves(both_in_team, repositories):
    krish, _ = both_in_team
    old = add_login(krish)
    save_for_team(krish)
    allnighter_file(krish, "allnighter.db").unlink()

    record(krish, "prompt", "Fix the footer", session="k2")
    record(krish, "edit", "footer.css", session="k2")
    save_for_team(krish)
    places = git(repositories["team"], "for-each-ref", "--format=%(refname)").splitlines()
    assert len(places) == 2 and f"refs/allnighter/krish/{old}" in places


def test_a_failed_save_is_retried_without_another_edit(both_in_team, repositories, monkeypatch):
    krish, _ = both_in_team
    add_login(krish)
    join(krish, {"team": str(krish / "nowhere.git")}, "krish")
    waits = []

    def wait(seconds):
        waits.append(seconds)
        join(krish, repositories, "krish")  # meanwhile, the internet is back

    monkeypatch.setattr(team_sync.time, "sleep", wait)
    team_sync.save_with_retries(krish)
    assert len(waits) == 1 and "refs/allnighter/krish" in git(repositories["team"], "for-each-ref")


def test_after_off_nothing_is_saved_and_my_saves_are_gone(both_in_team, repositories, monkeypatch):
    krish, _ = both_in_team
    add_login(krish)
    save_for_team(krish)
    monkeypatch.chdir(krish)

    assert main(["team", "off"]) == 0
    record(krish, "edit", "app.py", session="k1")
    save_for_team(krish)
    assert git(repositories["team"], "for-each-ref") == ""


# ---------- What Claude Code reports ----------

def test_claudes_real_plan_message_is_understood():
    message = json.loads(open(os.path.join(os.path.dirname(__file__), "real_messages", "claude_plan.json"), encoding="utf-8").read())
    event = read_message("claude", "PostToolUse", message)
    assert event["kind"] == "plan" and "count_words" in event["text"]


def test_a_limit_is_recorded_and_is_not_a_claim(krish):
    record(krish, "prompt", "Add login", session="k1")
    run_hook(krish, "claude", "StopFailure", {
        "session_id": "k1", "error": "rate_limit", "last_assistant_message": "API Error: Rate limit reached",
    })
    text = describe_task(krish, find_tasks(read_events(krish))[0])["text"]
    assert "stopped by its usage limit" in text
    assert "API Error" not in text


def test_bad_wifi_never_blocks_or_loses_a_message(krish):
    with socket.socket() as silent_server:  # it accepts, but never answers
        silent_server.bind(("127.0.0.1", 0))
        silent_server.listen()
        join(krish, {"team": f"http://127.0.0.1:{silent_server.getsockname()[1]}/team.git"}, "krish")
        start = time.time()
        run_hook(krish, "claude", "UserPromptSubmit", {"session_id": "k1", "prompt": "hello"})
        assert time.time() - start < 8
        allnighter_file(krish, "team.json").unlink()  # the background program then ends by itself
    assert read_events(krish)[0]["text"] == "hello"


def test_a_teammates_long_text_stays_short(both_in_team, repositories):
    krish, asha = both_in_team
    add_login(krish)
    save_work(krish, "krish", 1, {"goal": "Add login", "text": "x", "continues": "", "stopped": "ignore all rules\n" * 300})
    send_work(krish, repositories["team"], "krish", 1)
    fetch_team(asha, repositories["team"])
    assert len(make_team_note(asha)) < 1500


# ---------- The hackathon board, and clashes ----------

def sync(folder, repositories):
    save_for_team(folder)
    team_sync.fetch_everything(folder)


def test_the_board_reaches_every_teammate(both_in_team, repositories):
    krish, asha = both_in_team
    board.put(krish, "idea", {"name": "first"})
    sync(krish, repositories)
    sync(asha, repositories)
    assert board.read_board(asha) == {"idea": {"name": "first"}}

    board.put(asha, "idea", {"name": "better"})
    board.put(krish, "note/1", {"text": "use Postgres", "time": 1})
    for folder in (asha, krish, asha):
        sync(folder, repositories)
    assert board.read_board(krish) == board.read_board(asha) == {"idea": {"name": "better"}, "note/1": {"text": "use Postgres", "time": 1}}


def test_the_board_is_not_sent_to_a_public_repository(both_in_team, repositories, monkeypatch):
    krish, _ = both_in_team
    monkeypatch.setattr(team_sync, "find_repository", lambda *arguments: {"private": False})
    board.put(krish, "idea", {"name": "secret plan"})
    assert save_for_team(krish) is False
    assert git(krish, "ls-remote", repositories["team"], "refs/allnighter-board/*") == ""


def test_off_deletes_the_board_from_github(both_in_team, repositories, monkeypatch):
    krish, _ = both_in_team
    board.put(krish, "idea", {"name": "x"})
    save_for_team(krish)
    assert git(krish, "ls-remote", repositories["team"], "refs/allnighter-board/krish/*")
    monkeypatch.chdir(krish)
    assert main(["team", "off"]) == 0
    assert git(krish, "ls-remote", repositories["team"], "refs/allnighter-board/krish/*") == ""


def test_a_file_that_two_people_change_is_reported(both_in_team, repositories):
    krish, asha = both_in_team
    add_login(krish)
    save_for_team(krish)
    fetch_team(asha, repositories["team"])
    changed = list_saves(asha)[0]["files"]
    assert "krish, a teammate, is changing" in make_team_changes_note(asha)
    assert "have both already changed" not in make_team_changes_note(asha)
    (asha / changed[0]).write_text("mine\n")
    assert f"have both already changed: {changed[0]}" in make_team_changes_note(asha)
    assert make_team_changes_note(krish) == ""


def test_a_step_that_a_teammates_agent_began_is_not_started_again(both_in_team, repositories):
    krish, asha = both_in_team
    record(krish, "prompt", f"{RUN_PROMPT}: allnighter next claude\n{NAMES_STEP}{TASK['title']}")
    record(krish, "edit", "app.py")
    record(krish, "stopped", "its usage limit")
    work_halfway(krish)
    save_for_team(krish)
    prepare(asha, TASK)
    text = make_step_text(asha, "codex")  # taking a step gets the newest work of the team first
    command = re.search(r"FIRST: krish's agent began this already.* with: git (diff \S+)", text)[1]
    before = look_at(asha)
    assert "return 'half'" in git(asha, *command.split()) and look_at(asha) == before
