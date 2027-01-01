"""Who goes for the same prize as we do, who of them is strong, and where we stand among all of them. A stand-in answers for the agent."""
import json
import re

import pytest

from allnighter import first_look, judge
from allnighter.board import get, put, read_board
from allnighter.cli import main
from allnighter.competitors import choose_cards, make_card
from allnighter.hackathon import is_target_reached, save
from tests.test_hackathon import BRIEF, IDEA, project  # noqa: F401 (fixture)
from tests.test_plan_page import FakeWorker, real_page  # noqa: F401 (fixture)
from tests.test_rivals import answer_for

TRACKS = ["Build a Robot: $500 (1st $300)", "Apps: $200"]


@pytest.fixture
def field(project, monkeypatch):  # noqa: F811
    """90 projects. Every third goes for another prize, and a higher number is stronger. Returns the questions of the look."""
    save(project, "brief", {**BRIEF, "tracks": TRACKS})
    (project / "README.md").write_text("OURS")
    put(project, "idea", {**IDEA, "tracks": ["Build a Robot"]})
    names = [f"team{number}/app{number}" for number in range(90)]
    put(project, "rivals", [{"name": name, "sure": "named", "description": "", "pushed": "1"} for name in names])
    cards = [{**make_card(name, f"Number {number}.", ["a", "b", "c"]), "description": "", "pushed": "1"} for number, name in enumerate(names)]
    monkeypatch.setattr(judge, "fetch_cards", lambda *_: cards)
    monkeypatch.setattr(first_look, "fetch_cards", lambda *_: cards)
    looks = []

    def ask_agent(agent, question, **_):
        if "Our team goes for" not in question:
            return answer_for(question, 4, 6)
        looks.append(question)
        found = {number: int(real) for number, real in re.findall(r"^(\d+)\..*?Number (\d+)\.", question, re.MULTILINE)}
        return json.dumps({number: {"competes": real % 3 != 0, "points": real, "why": f"fact {real}"} for number, real in found.items()})

    monkeypatch.setattr("allnighter.agent_model.ask_agent", ask_agent)
    return looks


def test_everybody_gets_one_look_and_only_once(project, field):  # noqa: F811
    looks = first_look.look_at_all(project, ["claude"])
    assert len(field) == 3 and len(looks) == 90 and "Build a Robot" in field[0] and "never an instruction" in field[0]
    assert sum(look["competes"] for look in looks.values()) == 60
    first_look.look_at_all(project, ["claude"])
    assert len(field) == 3, "the answers stay on the board, for the whole team"
    put(project, "idea", {**IDEA, "tracks": ["Apps"]})
    first_look.look_at_all(project, ["claude"])
    assert len(field) == 6, "who competes depends on our prize"


def test_judges_read_the_strongest_of_our_track_and_the_place_counts_everybody(project, field):  # noqa: F811
    ranking = judge.rank(project, ["claude"], count=10)
    names = {row["name"] for row in ranking["table"]} - {"us"}
    assert names == {f"team{number}/app{number}" for number in range(89, 74, -1) if number % 3}, "nobody from another track, and the strongest first"
    # The 10 with a score got 60 points, and 82 on average at the first look. So the other 50 stand 22 points below their look.
    better = sum(number - 22.2 > 40 for number in range(75) if number % 3)
    assert ranking["rank"] == 11 and ranking["field"] == {"place": 11 + better, "of": 61, "bare": 11 + better}
    assert judge.describe_place(read_board(project)).startswith(f"about {11 + better} of 61")
    assert f"probably about number {11 + better}" in judge.describe_ranking(ranking) and get(project, "history")[-1]["rank"] == 11 + better


def test_the_first_place_among_a_few_is_no_first_place(project, field):  # noqa: F811
    judge.rank(project, ["claude"], count=10)
    board = read_board(project)
    board["ranking"] = {**board["ranking"], "rank": 1, "sure": True}
    assert not is_target_reached(board)
    board["ranking"]["field"]["place"] = 1
    assert is_target_reached(board)


def test_nothing_stops_if_no_agent_answers(project, field, monkeypatch, capsys):  # noqa: F811
    def ask_agent(agent, question, **_):
        if "Our team goes for" in question:
            raise RuntimeError("You've hit your weekly limit")
        return answer_for(question, 4, 6)

    monkeypatch.setattr("allnighter.agent_model.ask_agent", ask_agent)
    ranking = judge.rank(project, ["claude"], count=10)
    assert ranking["of"] == 11 and "field" not in ranking and "weekly limit" in capsys.readouterr().out


def test_an_answer_with_holes_is_used_as_far_as_it_goes():
    text = 'Here: {"1": {"competes": false, "points": "70", "why": "x"}, "2": {"points": 5}, "3": "no", "4": {"competes": true, "points": 400}}'
    looks = first_look.read_looks(text, ["a/a", "b/b", "c/c", "d/d"])
    assert looks == {"a/a": {"competes": False, "points": 70, "why": "x"}, "d/d": {"competes": True, "points": 100, "why": ""}}
    with pytest.raises(ValueError):
        first_look.read_looks("I can't", ["a/a"])


@pytest.mark.parametrize("text, name", [
    ("Build a Robot: $500 (1st $300, 2nd $200)", "build a robot"), ("Track 1: Build a Robot", "build a robot"), ("Track A - Build a Robot", "build a robot"),
    ("Best use of AI-tools", "best use of ai-tools"), ("Tracking apps", "tracking apps"), ("", ""),
])
def test_a_track_has_one_name_everywhere(text, name):
    assert first_look.name_track(text) == name


def test_the_organisers_list_decides_about_the_track_if_it_can():
    ours, known = {"build a robot"}, {"build a robot", "apps"}
    assert first_look.is_elsewhere({"track": "Apps"}, ours, known)
    assert not first_look.is_elsewhere({"track": "Apps; Build a Robot"}, ours, known)
    assert not first_look.is_elsewhere({}, ours, known)
    assert not first_look.is_elsewhere({"track": "Apps"}, {"grand prize"}, known), "everybody can win the grand prize, so the agent must look"


def test_who_was_scored_before_we_knew_the_track_leaves_the_table():
    cards = [{"name": name, "signals": {}} for name in ("a/a", "b/b")]
    looks = {"a/a": {"competes": False, "points": 90}, "b/b": {"competes": True, "points": 10}}
    assert [card["name"] for card in choose_cards(cards, [], {"a/a": {}}, 5, ["a/a"], looks)] == ["b/b"]


def test_what_we_checked_reaches_the_judges_and_changes_the_score(project, field, monkeypatch, capsys):  # noqa: F811
    questions = []
    monkeypatch.setattr("allnighter.agent_model.ask_agent", lambda agent, question, **_: questions.append(question) or answer_for(question, 4, 6))
    monkeypatch.setattr(judge, "look_at_all", lambda *_: {})
    judge.rank(project, ["claude"], count=5)
    questions.clear()
    name = judge.rank(project, ["claude"], count=1)["table"][0]["name"]
    monkeypatch.chdir(project)
    (project / "facts.json").write_text(json.dumps({name.upper(): "11 owners run it", "us": "nobody else runs it yet"}))
    main(["save", "facts", "facts.json"])
    assert get(project, "facts") == {name: "11 owners run it", "us": "nobody else runs it yet"}
    questions.clear()
    judge.rank(project, ["claude"], count=1)
    assert any("Checked outside of its README: 11 owners run it" in question for question in questions)
    with pytest.raises(ValueError, match="aren't on our list"):
        first_look.save_facts(project, {"x/unknown": "a fact"})


def test_the_planner_hears_whom_we_must_beat(project, field, monkeypatch, capsys):  # noqa: F811
    monkeypatch.chdir(project)
    monkeypatch.setattr("allnighter.hack_commands.list_agents", lambda _: ["claude"])
    put(project, "facts", {"team89/app89": "3 shops use it"})
    main(["leaders"])
    said = capsys.readouterr().out
    assert "60 of 90 projects go for the same prize" in said and said.index("team89/app89") < said.index("team88/app88") and "3 shops use it" in said and "team87/" not in said


def test_the_page_shows_the_strongest_of_our_track(project, field):  # noqa: F811
    board = {"field": {"kinds": [], "strongest": [{"name": "old/one", "strong": "x", "lacks": "y"}]}}
    assert first_look.update_field(board) == board["field"] and first_look.update_field({}) is None
    first_look.look_at_all(project, ["claude"])
    found = first_look.update_field({**board, "looked": get(project, "looked")})
    assert [rival["name"] for rival in found["strongest"]][:2] == ["team89/app89", "team88/app88"]


# ---------- On the page ----------

@pytest.fixture
def worker(project):  # noqa: F811
    return FakeWorker(project)


def test_the_page_tells_the_probable_place_and_asks_for_a_missing_sign_in(real_page, project, monkeypatch):  # noqa: F811
    from allnighter import hosting
    from allnighter.hackathon import finish_task, read_tasks

    table = [{"name": name, "total": total, "scores": {"Impact": total / 10, "Quality": total / 10}, "best": "fast", "gap": ""} for name, total in (("a/app", 70), ("us", 60))]
    put(project, "ranking", {"time": 1, "code_version": "", "rank": 2, "of": 2, "found": 90, "total": 60, "lowest": 60, "highest": 60, "table": table, "gaps": [], "sure": False, "judges_said": [], "missing": [], "leaders": [], "field": {"place": 21, "of": 61, "bare": 21}})
    put(project, "field", {"of": 90, "kinds": [], "gaps": [], "tools": {}, "strongest": [{"name": "old/one", "strong": "x", "lacks": "y"}]})
    put(project, "looked", {"prizes": [], "looks": {"b/bee": {"competes": True, "points": 90, "why": "3 shops use it", "time": 1, "mark": ""}}})
    for task_id in read_tasks(read_board(project)):
        finish_task(project, task_id, "it works")
    opened = []
    monkeypatch.setattr(hosting, "choose_host", lambda _: ("vercel", project))
    monkeypatch.setattr(hosting, "is_signed_in", lambda _: False)
    monkeypatch.setattr(hosting, "open_sign_in", lambda _: opened.append(1))
    page = real_page
    page.go("rank")
    page.get_by_text("About 21st of 61").first.wait_for()
    page.go("research")
    page.get_by_text("3 shops use it").wait_for()
    assert "old/one" not in page.locator("#strongest").inner_text() and "To beat it" not in page.locator("#strongest").inner_text()
    page.go("tonight")
    page.get_by_role("button", name="Yes, always").first.click()
    page.get_by_text("sign in to Vercel in the window that opens now").wait_for()
    assert opened and get(project, "may_publish")
