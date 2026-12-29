"""Who is in the team, who is working right now, playing alone, and lessons for the next hackathon."""
import json
import time

import pytest

from allnighter import board, github, hack_commands, plan_page
from allnighter.board import claim, get, put, read_board, read_rows, say_active
from allnighter.cli import main
from allnighter.hackathon import read_tasks, save
from allnighter.lessons import add_lesson, list_lessons, share_lessons
from allnighter.locks import take
from allnighter.people import add_member, describe_people, play_solo, remove_member
from allnighter.setup_project import turn_on
from allnighter.team_sync import read_team
from tests.helpers import run_hook
from tests.test_hackathon import BRIEF, PROPOSED, TASK, prepare
from tests.test_plan_page import open_app, press, see
from tests.test_team import api, both_in_team, no_background, sync  # noqa: F401 (fixtures)


@pytest.fixture
def project(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n")
    turn_on(tmp_path, ["pytest"], [])
    return tmp_path


@pytest.fixture(autouse=True)
def two_agents_are_installed(monkeypatch):
    for module in (hack_commands, plan_page):
        monkeypatch.setattr(module, "list_installed_agents", lambda: ["claude", "antigravity"])


def look(project, me="me"):
    return {person["name"]: person for person in describe_people(read_rows(project), read_board(project), me)}


def name_work(person):
    return [(work["agent"], work["step"], work["title"]) for work in person["work"]]


def make_older(project, key, minutes):
    with board.open_board(project) as connection:
        connection.execute("UPDATE board SET time = time - ? WHERE key = ?", (minutes * 60, key))
        connection.commit()
    connection.close()


# ---------- Who is here ----------

def test_teammates_see_who_works_on_what(both_in_team, repositories):
    krish, asha = both_in_team
    prepare(krish, TASK)
    task_id = next(task_id for task_id, task in read_tasks(read_board(krish)).items() if task["kind"] == "feature")
    claim(krish, f"claim/{task_id}", "krish/claude", 60)
    say_active(krish, "krish", "claude")
    say_active(krish, "krish", "app")
    put(krish, "member/ravi", {"in": True})
    sync(krish, repositories)
    sync(asha, repositories)

    seen = look(asha, "asha")
    assert list(seen) == ["asha", "krish", "ravi"]  # we come first
    assert (seen["krish"]["status"], name_work(seen["krish"])) == ("working", [("claude", "build", "Main path")])
    assert (seen["asha"]["status"], seen["ravi"]["status"]) == ("online", "invited")


def test_a_closed_laptop_is_away_after_some_minutes(project):
    put(project, "person/asha", {"agents": ["codex"]})
    say_active(project, "asha", "app")
    say_active(project, "asha", "codex")
    assert look(project)["asha"]["status"] == "working"
    for key in ("active/asha/app", "active/asha/codex"):
        make_older(project, key, 15)
    assert look(project)["asha"]["status"] == "away"
    claim(project, "claim/idea", "asha/codex", 60)  # one long command gives no sign of life for a while
    assert name_work(look(project)["asha"]) == [("codex", "idea", "")]
    put(project, "active/asha/codex", False)
    assert look(project)["asha"]["status"] == "away"


def test_a_name_that_starts_like_another_is_another_person(project):
    put(project, "person/ashab", {"agents": []})
    put(project, "member/asha", {"in": True})
    assert (look(project)["asha"]["status"], look(project)["ashab"]["status"]) == ("invited", "away")


def test_an_agents_session_is_a_sign_of_life(project):
    run_hook(project, "claude", "UserPromptSubmit", {"session_id": "s1", "prompt": "Add a login"})
    assert [(work["agent"], work["what"]) for work in look(project)["me"]["work"]] == [("claude", "Add a login")], "teammates read what it is about"
    written = read_rows(project)["active/me/claude"]["time"]
    run_hook(project, "claude", "PostToolUse", {"session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_response": {}})
    assert read_rows(project)["active/me/claude"]["time"] == written  # not with every action
    run_hook(project, "claude", "Stop", {"session_id": "s1", "last_assistant_message": "Done"})
    assert look(project)["me"]["work"] == []


# ---------- Adding and removing ----------

def test_a_teammate_is_invited_and_removed_on_github(both_in_team, api, monkeypatch):
    krish, _ = both_in_team
    prepare(krish, {**TASK, "person": "ravi"})
    invited = {"id": 7, "invitee": {"login": "ravi"}}

    def answer(project, *arguments, text=None):
        command = " ".join(arguments)
        if command.startswith("api users/"):
            if "nobody" in command:
                raise ValueError("GitHub said: Not Found (HTTP 404)")
            return json.dumps({"login": command.removeprefix("api users/").lower()})
        if "shop-allnighter/invitations?" in command:
            return json.dumps([invited])
        return api.answer(project, *arguments, text=text)

    monkeypatch.setattr(github, "run_gh", answer)
    with pytest.raises(ValueError, match="knows nobody"):
        add_member(krish, "nobody")
    assert "GitHub invited ravi" in add_member(krish, "Ravi")
    assert sum("collaborators/ravi" in call and "PUT" in call for call in api.calls) == 2  # the project, and the team's repository

    said = remove_member(krish, "ravi")
    deleted = [call for call in api.calls if "DELETE" in call]
    assert deleted and all("shop-allnighter/" in call for call in deleted)  # the project's own repository stays as it is
    assert "still open krish/shop" in said and "ravi" not in look(krish, "krish")
    assert next(task for task in read_tasks(read_board(krish)).values() if task["kind"] == "feature")["person"] == ""


def test_whoever_is_removed_blocks_no_step(both_in_team, repositories):
    """Their lock on GitHub stayed, so nobody could take their step for 45 minutes."""
    krish, asha = both_in_team
    assert take(asha, read_team(asha), "video", "asha/claude") == "asha/claude"
    sync(asha, repositories)
    sync(krish, repositories)
    remove_member(krish, "asha")
    sync(krish, repositories)
    assert take(krish, read_team(krish), "video", "krish/claude") == "krish/claude"


def test_only_the_owner_invites_and_removes(both_in_team, api):
    krish, _ = both_in_team
    api.team["permissions"]["admin"] = False
    with pytest.raises(ValueError, match="Only krish, who owns"):
        remove_member(krish, "asha")
    api.is_owner = False
    with pytest.raises(ValueError, match="That's you"):
        remove_member(krish, "Krish")
    assert not any("DELETE" in call or "PUT" in call for call in api.calls)


def test_someone_who_was_removed_is_not_invited_again(krish, api, no_background, monkeypatch, capsys):
    put(krish, "member/ravi", {"in": False})
    monkeypatch.chdir(krish)
    monkeypatch.setattr("builtins.input", lambda question: "y")
    assert main(["team", "on"]) == 0
    assert not any("collaborators/ravi" in call for call in api.calls)
    assert main(["team", "list"]) == 0
    output = capsys.readouterr().out
    assert "asha                 invited" in output and "ravi  " not in output


def test_without_github_a_teammate_is_a_name_for_tasks(project):
    app = open_app(project)
    assert "allnighter team on" in press(app, "member/add", name="asha")["said"]
    assert [person["name"] for person in see(app)["people"]] == ["me", "asha"]
    assert "GitHub name" in press(app, "member/add", 400, name="../x")["detail"]
    press(app, "member/remove", name="asha")
    assert [person["name"] for person in see(app)["people"]] == ["me"]


# ---------- Playing alone ----------

def test_solo_uses_one_agent_and_plans_for_one_person(project, monkeypatch, capsys):
    prepare(project)
    monkeypatch.chdir(project)
    assert main(["solo"]) == 0
    assert "solo with Claude Code" in capsys.readouterr().out
    assert hack_commands.list_agents(project) == ["claude"]
    assert "alone with Claude Code" in hack_commands.describe_plan(project, read_board(project))
    plan = see(open_app(project))
    assert plan["solo"] == "claude" and [agent["id"] for agent in plan["agents"] if agent["here"]] == ["claude"]
    with pytest.raises(ValueError, match="solo"):
        add_member(project, "asha")

    turn_on(project, ["pytest"], [])  # connecting again keeps the choice
    assert hack_commands.list_agents(project) == ["claude"]
    assert main(["solo", "--off"]) == 0
    assert hack_commands.list_agents(project) == ["claude", "antigravity"] and "alone with" not in hack_commands.describe_plan(project, read_board(project))


def test_solo_and_a_team_exclude_each_other(both_in_team):
    krish, _ = both_in_team
    with pytest.raises(ValueError, match="allnighter team off"):
        play_solo(krish, "claude")


def test_one_agent_gives_the_council_two_opinions(project, monkeypatch):
    from allnighter import council

    save(project, "brief", BRIEF)
    save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other"}])
    asked = []
    monkeypatch.setattr("allnighter.agent_model.ask_agent", lambda agent, question, **_: asked.append(question) or json.dumps(
        {number: {"scores": {"Impact": 5, "Quality": 5}, "loses": "x", "test_first": "y"} for number in "12"}))
    council.ask_council(project, ["claude"])
    assert len(asked) == 2


# ---------- Lessons ----------

def test_a_lesson_helps_in_the_next_hackathon(project, tmp_path):
    save(project, "brief", BRIEF)
    add_lesson(project, "me", "Record the video before the last evening")
    following = tmp_path / "next"
    following.mkdir()
    turn_on(following, ["pytest"], [])
    share_lessons(following, "me")
    assert list_lessons(read_board(following)) == ["Record the video before the last evening (Test Hack)"]
    save(following, "brief", BRIEF)
    assert "Record the video before" in hack_commands.describe_plan(following, read_board(following))


def test_after_the_deadline_the_agent_asks_what_was_learned(project):
    prepare(project, TASK)
    put(project, "brief", {**get(project, "brief"), "started": time.time() - 7200, "deadline_time": time.time() - 3600})
    text = hack_commands.make_step_text(project, "claude")
    assert "allnighter learn" in text and "0 of" in text


def test_codex_is_left_out_unless_somebody_wants_it(project, monkeypatch):
    for installed, used in ((["claude", "codex", "antigravity"], ["claude", "antigravity"]), (["codex"], ["codex"])):  # better than nothing
        monkeypatch.setattr(hack_commands, "list_installed_agents", lambda installed=installed: installed)
        assert hack_commands.list_agents(project) == used
    monkeypatch.setattr(hack_commands, "list_installed_agents", lambda: ["claude", "codex"])
    play_solo(project, "codex")
    assert hack_commands.list_agents(project) == ["codex"]
