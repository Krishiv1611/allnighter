"""Does a person hear that the idea is weak, do bold ideas survive, and do the texts sound like people?"""
import json
import time

import pytest

from allnighter import explore
from allnighter.board import get, put, read_board
from allnighter.cli import main as run_command
from allnighter.hack_commands import FACTS
from allnighter.hackathon import HOUR, choose_idea, choose_step, list_waiting, needs_fresh_eyes, save
from tests.test_hackathon import BRIEF, IDEA, PROPOSED, prepare, project  # noqa: F401
from tests.test_ideas import finish_research

OTHER = {**PROPOSED, "name": "Other"}
ABOUT = "My daughter has a nut allergy, so I carry a card in four languages."


def judged(human, total=60):
    return {"total": total, "rules": 60, "human": human, "said": [{"agent": "claude", "total": total, "loses": "too common", "exists": "", "test_first": "x", "retell": "another form", "doubt": "", "pays": ""}]}


@pytest.fixture
def ready(project, monkeypatch):  # noqa: F811
    (project / "app.py").unlink()  # there is nothing to take over
    monkeypatch.chdir(project)
    save(project, "brief", BRIEF)
    finish_research(project)
    save(project, "ideas", [PROPOSED, OTHER])
    return project


def set_time_gone(project, share, hours=24):  # noqa: F811
    now = time.time()
    put(project, "brief", {**get(project, "brief"), "started": now - share * hours * HOUR, "deadline_time": now + (1 - share) * hours * HOUR})


# ---------- A person hears it ----------

def test_a_choice_that_nobody_makes_is_the_first_thing_on_the_list(ready):
    put(ready, "answered", 1)
    put(ready, "council", {name: judged(70) for name in ("SafePlate", "Other")})
    for share, is_late in ((0.02, False), (0.5, True), (0.93, True)):
        set_time_gone(ready, share)
        board = read_board(ready)
        first = next(text for text in list_waiting(board, "v")[:2] if text.startswith("Choose the idea"))  # only handing in can come before it
        assert ("should have been chosen by now" in first) == is_late
        assert choose_step(board, "v") == "choose", "nobody guesses an idea from the code while judged ones wait"


def test_a_weak_idea_becomes_a_question_for_the_team_once(ready):
    put(ready, "council", {name: judged(10, 31) for name in ("SafePlate", "Other")})
    assert "NONE OF THESE IS LIKELY TO WIN" in FACTS["choose"](ready, read_board(ready))
    choose_idea(ready, "SafePlate", "me")
    doubts = lambda: [text for text in list_waiting(read_board(ready), "v") if "still the right idea" in text]  # noqa: E731
    assert len(doubts()) == 1 and "another form" in doubts()[0]
    run_command(["note", "--idea", "A free app does this"])
    assert len(doubts()) == 1, "one question is enough"
    choose_idea(ready, "Other", "me", change=True)
    assert len(doubts()) == 1 and "Other" in doubts()[0]


def test_late_in_the_hackathon_nobody_is_told_to_change_the_idea(ready):
    put(ready, "council", {name: judged(70) for name in ("SafePlate", "Other")})
    choose_idea(ready, "SafePlate", "me")
    set_time_gone(ready, 0.7)
    run_command(["note", "--idea", "A free app does this"])
    assert not any("still the right idea" in text for text in list_waiting(read_board(ready), "v"))
    set_time_gone(ready, 0.3)
    run_command(["note", "--idea", "A free app does this"])
    assert any("A free app does this" in text for text in list_waiting(read_board(ready), "v"))


def test_a_stranger_looks_again_after_we_improved_but_only_once(project):  # noqa: F811
    prepare(project)
    put(project, "check", {"pictures": True, "problems": [], "time": 30})
    put(project, "eyes", {"app": {"retell": "another form", "time": 10, "looks": 1}})
    assert not needs_fresh_eyes(read_board(project))
    put(project, "improved", 20)
    assert needs_fresh_eyes(read_board(project)) == "app"
    put(project, "eyes", {"app": {"retell": "another form", "time": 10, "looks": 2}})
    assert not needs_fresh_eyes(read_board(project))


# ---------- Which ideas may pass ----------

def test_a_teammate_with_the_problem_counts_but_only_with_their_own_words(ready):
    own = {"quote": "I carry a card in four languages", "who": "asha"}
    with pytest.raises(ValueError, match="asha didn't say"):
        save(ready, "ideas", [{**PROPOSED, "need": [own, PROPOSED["need"][0]]}, OTHER])
    put(ready, "about/asha", ABOUT)
    save(ready, "ideas", [{**PROPOSED, "need": [own, PROPOSED["need"][0]]}, OTHER])
    with pytest.raises(ValueError, match="must quote 2 real people"):
        save(ready, "ideas", [{**PROPOSED, "need": [own, own]}, OTHER])


def test_an_astonishing_idea_needs_a_moment_that_somebody_saw(ready):
    wonder = {key: value for key, value in PROPOSED.items() if key != "need"} | {"name": "Puppets", "wonder": True}
    save(ready, "ideas", [PROPOSED, wonder])
    assert explore.check_needs([wonder])[0]["need"] == []
    with pytest.raises(ValueError, match="astonishing moment"):
        save(ready, "ideas", [PROPOSED, {**wonder, "tried": "NOT YET: no camera"}])


def test_an_idea_that_one_judge_loves_is_not_averaged_away():
    make = lambda name, *votes: {"name": name, "one_line": name, "user": "u", "main_path": "m", "different": "d", "sponsors": {}, "search": "", "from": "new", "total": sum(votes) / len(votes),  # noqa: E731
                                 "said": [{"total": vote, "loses": "x", "exists": ""} for vote in votes]}
    ideas = [*(make(f"Dull {number}", 64, 64) for number in range(12)), make("Puppets", 86, 37), make("Hated", 40, 38)]
    text = explore.describe_longlist({"longlist": ideas})
    assert "Puppets" in text and "don't agree: 86, 37" in text and "Hated" not in text and text.count("Dull") == 16


def test_what_everybody_would_suggest_is_known_before_the_search(ready, monkeypatch):
    asked = []

    def answer(agent, question, **_):
        asked.append(question)
        if question.startswith("We take part"):
            return '["A chatbot for menus", 5]'
        if question.startswith("You look for the idea"):
            return json.dumps([{"name": f"Reader {len(asked)}", "one_line": "Reads menus aloud to blind guests", "user": "a guest", "main_path": "a"}, {"name": f"N{len(asked)}", "one_line": f"{'abcdefghijklm'[len(asked)] * 5} only", "user": "a vet", "main_path": "a"}])
        return json.dumps({line.removeprefix("Idea ").split(":")[0]: {"scores": {"Impact": 5, "Quality": 5}, "loses": "x"} for line in question.splitlines() if line.startswith("Idea ")})

    monkeypatch.setattr("allnighter.agent_model.ask_agent", answer)
    monkeypatch.setattr(explore, "fetch_cards", lambda *_: [])
    ideas = explore.explore(ready, ["claude"])
    searches = [question for question in asked if question.startswith("You look for the idea")]
    assert get(ready, "obvious") == ["A chatbot for menus"] and all("A chatbot for menus" in question for question in searches)
    assert "A chatbot for menus" in next(question for question in asked if question.startswith("Judge"))
    [reader] = [idea for idea in ideas if "blind" in idea["one_line"]]
    assert reader["came_up"] == len(searches) and f"{len(searches)} of our own searches" in explore.describe_longlist(read_board(ready))


# ---------- What judges read and hear ----------

def test_whoever_writes_the_form_and_the_video_knows_the_moment_and_where_the_idea_comes_from(project):  # noqa: F811
    prepare(project)
    put(project, "about/asha", ABOUT)
    put(project, "idea", {**IDEA, "moment": "a photo turns red where the nuts are"})
    for step in ("submit", "jury", "video"):
        assert "turns red where the nuts are" in FACTS[step](project, read_board(project)), step
    for step in ("submit", "video"):
        assert "four languages" in FACTS[step](project, read_board(project)), step


def test_rankings_that_bring_nothing_become_a_question_about_the_idea(project):  # noqa: F811
    from allnighter.judge import save_ranking

    prepare(project)
    put(project, "history", [{"time": number, "rank": 9, "total": 41} for number in range(7)])
    names = [f"a/{number}" for number in range(5)]
    results = lambda score: {"scores": {"Impact": score, "Quality": score}, "best": "b", "gap": "an app does this for free"}  # noqa: E731
    signals = {"signals": {}, "readme": "", "name": "x", "proof": {}}
    save_ranking(project, read_board(project), BRIEF["criteria"], signals, [results(4)], {name: results(8) for name in names}, {name: {**signals, "name": name} for name in names})
    assert any("place 6 of 6" in text and "does this for free" in text for text in list_waiting(read_board(project), "v"))
