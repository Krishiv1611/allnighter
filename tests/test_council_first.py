"""The council's criticism: nobody chooses an idea before it, an agent answers every point, and the plan begins with them."""
import json

import pytest

from allnighter import council, explore, research
from allnighter.board import get, put, read_board
from allnighter.cli import main
from allnighter.hack_commands import make_step_text
from allnighter.hackathon import DOUBTS, add_tasks, choose_idea, choose_step, edit_task, find_waiting, finish_task, list_doubts, list_open_tasks, list_skipped, read_tasks, save, skip_step
from tests.test_hackathon import BRIEF, IDEA, PROPOSED, TASK, WINNERS, project  # noqa: F401

OTHER = {**PROPOSED, "name": "Other"}
SAID = {"agent": "claude", "total": 60, "loses": "free apps win", "exists": "", "test_first": "read ten menus once", "retell": "", "doubt": "who runs it", "pays": "NOBODY: kitchens buy once a year"}
ANSWERS = {
    "pays": "CHANGED: hotels pay too, and the idea names them now", "loses": "SHOWN: ours read 9 of 10 menus right",
    "doubt": "OPEN: ask one kitchen who would run it every week", "test_first": "SHOWN: read three menus in two minutes",
}
MAIN = {**TASK, "first": True, "settles": ["test_first", "loses"]}


@pytest.fixture
def judged(project):  # noqa: F811
    save(project, "brief", BRIEF)
    skip_step(project, "adopt")
    put(project, "rivals", [])
    save(project, "winners", WINNERS)
    save(project, "ideas", [PROPOSED, OTHER])
    put(project, "longlist", [])
    put(project, "council", {name: {"total": 60, "rules": 60, "human": 60, "said": [SAID]} for name in ("SafePlate", "Other")})
    return project


def step(project):  # noqa: F811
    return choose_step(read_board(project), "v1")


def test_an_agent_answers_every_point_before_the_team_chooses(judged):
    assert step(judged) == "answer" and not any("Choose the idea" in item["text"] for item in find_waiting(read_board(judged), "v1"))
    text = make_step_text(judged, "claude")
    assert "kitchens buy once a year" in text and "free apps win" in text and "CHANGED" in text
    answered = [{**PROPOSED, "answers": ANSWERS}, {**OTHER, "answers": ANSWERS}]
    for answers in ({}, {**ANSWERS, "pays": "We explain it well in our pitch"}, {**ANSWERS, "pays": "SHOWN: yes"}):
        with pytest.raises(ValueError, match="kitchens buy once a year"):
            save(judged, "ideas", [{**PROPOSED, "answers": answers}, answered[1]])
    save(judged, "ideas", answered)
    assert step(judged) == "council", "it judges the new versions"
    question, _ = council.make_council_question(read_board(judged))
    assert "hotels pay too" in question and "school kitchens" in question
    put(judged, "council", {name: {"total": 60, "rules": 60, "human": 60, "said": [SAID]} for name in ("SafePlate", "Other")})
    assert step(judged) == "choose", "once is enough, so that it can't go on for ever"


def test_an_idea_that_replaces_another_one_needs_no_answers(judged):
    save(judged, "ideas", [{**PROPOSED, "answers": ANSWERS}, {**PROPOSED, "name": "New"}])
    assert step(judged) == "council"


def test_nobody_chooses_before_somebody_looked_who_pays(judged):
    put(judged, "council", {"SafePlate": {"total": 70, "said": [{"agent": "claude", "loses": "x"}]}})  # of an older version
    assert step(judged) == "council"
    with pytest.raises(ValueError, match="looked for somebody who would pay"):
        choose_idea(judged, "SafePlate", "asha")
    skip_step(judged, "council")  # no agent can work, and a person knows what that means
    choose_idea(judged, "SafePlate", "asha")
    assert "council" in list_skipped(read_board(judged)) and get(judged, "idea")["name"] == "SafePlate"


def test_an_idea_that_the_team_brought_is_attacked_before_the_plan(judged):
    save(judged, "idea", {name: value for name, value in IDEA.items() if name != "council"})
    assert step(judged) == "council"


def test_the_plan_begins_with_what_the_council_says(judged):
    put(judged, "answered", 1)
    choose_idea(judged, "SafePlate", "asha")
    waiting = [item["text"] for item in find_waiting(read_board(judged), "v1")]
    assert any("found nobody who would pay" in text and "kitchens buy once a year" in text for text in waiting), "a person hears it at once"
    assert "NO TASK SETTLES THIS YET" in make_step_text(judged, "claude")
    with pytest.raises(ValueError, match="no task finds out") as error:
        save(judged, "tasks", [MAIN, {**TASK, "title": "Nicer page"}])
    assert "kitchens buy once a year" in str(error.value) and "who runs it" in str(error.value) and "free apps" not in str(error.value)
    with pytest.raises(ValueError, match="A task settles one or more of"):
        save(judged, "tasks", [MAIN, {**TASK, "settles": ["money", "pays", "doubt"]}])
    save(judged, "tasks", [{**TASK, "title": "Nicer page"}, {**TASK, "title": "Ask 3 kitchens", "settles": ["pays", "doubt"]}, MAIN])
    main = list_open_tasks(read_board(judged), "asha")[0]
    assert main["title"] == "Main path"
    finish_task(judged, main["id"], "Won 9 of 10")
    assert [task["title"] for task in list_open_tasks(read_board(judged), "asha")] == ["Ask 3 kitchens", "Nicer page"]

    doubts = {doubt["kind"]: doubt for doubt in list_doubts(read_board(judged))}
    assert [*doubts] == [*DOUBTS] and doubts["loses"]["tasks"][0]["result"] == "Won 9 of 10" and doubts["pays"]["tasks"][0]["status"] == "open"
    assert "Won 9 of 10" in research.describe_us(read_board(judged)), "who searches knows what is settled"


def test_a_finished_task_can_have_settled_a_point(judged):
    """A project that began with an older version has done some of it already, and nobody should plan that again."""
    put(judged, "idea", {**IDEA, "council": [{**SAID, "pays": ""}]})
    task_id = add_tasks(judged, [{**TASK, "title": "Read ten menus"}])[0]
    finish_task(judged, task_id, "Won 9 of 10")
    edit_task(judged, task_id, settles=["loses"])
    assert {doubt["kind"]: len(doubt["tasks"]) for doubt in list_doubts(read_board(judged))} == {"loses": 1, "doubt": 0, "test_first": 0}
    with pytest.raises(ValueError, match="is done already"):
        edit_task(judged, task_id, title="Something else")


def test_an_agent_hands_over_what_only_a_person_can_do(judged, monkeypatch):
    """Three sessions in a row found out that only a person can sign in."""
    monkeypatch.chdir(judged)
    put(judged, "idea", IDEA)
    task_id = add_tasks(judged, [{**TASK, "title": "Put it online"}])[0]
    assert main(["task", task_id, "--by-hand", "--notes", "Sign in to Vercel, then press the button"]) == 0
    assert list_open_tasks(read_board(judged), "asha") == []
    assert any("Put it online" in item["text"] for item in find_waiting(read_board(judged), "v1"))


def test_the_agent_that_settles_a_point_looks_for_the_truth(judged):
    put(judged, "answered", 1)
    choose_idea(judged, "SafePlate", "asha")
    save(judged, "tasks", [{**MAIN, "settles": [*DOUBTS]}])
    assert step(judged) == "evidence" or step(judged) == "build"
    skip_step(judged, "evidence")
    text = make_step_text(judged, "claude")
    assert "don't defend the idea" in text and "kitchens buy once a year" in text and "allnighter note --idea" in text


def test_a_question_for_people_comes_early(judged):
    put(judged, "answered", 1)
    choose_idea(judged, "SafePlate", "asha")
    save(judged, "tasks", [MAIN, {**TASK, "title": "Ask 3 kitchens", "by_hand": True, "settles": ["pays", "doubt"]}, {**TASK, "title": "Film it", "by_hand": True}])
    until = {task["title"]: task.get("until") for task in read_tasks(read_board(judged)).values()}
    assert until["Ask 3 kitchens"] and until["Ask 3 kitchens"] != until["Film it"]


def test_a_judge_that_forgets_who_pays_leaves_a_question(judged, monkeypatch):
    monkeypatch.setattr("allnighter.agent_model.ask_agent", lambda agent, question, **_: json.dumps({number: {"scores": {"Impact": 9, "Quality": 4}, "loses": "x"} for number in "12"}))
    said = council.ask_council(judged, ["claude"])["Other"]["said"]
    assert said[0]["pays"].startswith("UNSURE") and len(said) == 2


def test_python_looks_up_who_pays(monkeypatch):
    def download(_):
        return type("Answer", (), {"text": "<p>The licence costs 120 euros a month.</p>"})

    monkeypatch.setattr("allnighter.sources.download", download)
    monkeypatch.setattr("allnighter.sources.is_page", lambda answer: True)
    ideas = explore.check_needs([PROPOSED, {**OTHER, "payer": {**PROPOSED["payer"], "quote": "It costs 900 euros a month"}}, {**OTHER, "payer": {"who": "kitchens", "none": "no price in five tenders that I read"}}])
    assert [idea["payer"].get("seen") for idea in ideas] == ["yes", "no", None]
    assert "900 euros" in explore.describe_needs(ideas) and "120 euros" not in explore.describe_needs(ideas)
