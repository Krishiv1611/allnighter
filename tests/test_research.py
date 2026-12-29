"""What one member finds out, all of them can use."""
import json
import time

import pytest

from allnighter import agent_model, explore, research
from allnighter.board import list_values, put, read_board, read_rows
from allnighter.cli import main
from allnighter.code_version import get_code_version
from allnighter.hack_commands import make_step_text
from allnighter.hackathon import choose_step, make_board_note
from tests.test_hackathon import BRIEF, PROPOSED, TASK, prepare, project  # noqa: F401 (fixture)
from tests.test_locks import sync
from tests.test_team import api, both_in_team, no_background  # noqa: F401 (fixtures)

ANSWER = {
    "summary": "Parents trust a list more than a colour.", "so": ["Show the list first."], "unsure": "How many use it on a phone.",
    "facts": [{"fact": "They read every label twice", "quote": "I read every label twice", "source": "https://forum.example/1"}, {"fact": "No link, so it's only a claim"}],
}


@pytest.fixture
def web(monkeypatch):
    """An agent that finds something, and a web that Python can compare it with."""
    asked = {"questions": [], "agents": [], "answer": f"Here it is: {json.dumps(ANSWER)}"}

    def ask_agent(agent, question, **options):
        assert options["search"] and options["step"] == "scout"
        asked["questions"].append(question)
        asked["agents"].append(agent)
        agent_model.spent.append((agent, 500))
        if agent == "broken":
            raise RuntimeError("Codex: usage limit reached")
        return asked["answer"]

    monkeypatch.setattr(agent_model, "ask_agent", ask_agent)
    monkeypatch.setattr(explore, "check_needs", lambda ideas: [{**idea, "need": [{**need, "seen": "yes"} for need in idea["need"]]} for idea in ideas])
    return asked


def test_a_finding_reaches_the_teammate_and_their_agents(both_in_team, web):
    krish, asha = both_in_team
    for folder in both_in_team:
        prepare(folder, TASK)
    found = research.research(krish, ["claude"], "What do parents trust?", "krish")
    assert [fact["fact"] for fact in found["facts"]] == ["They read every label twice"], "a fact without a link is only a claim"
    sync(krish, asha)
    board = read_board(asha)
    assert list_values(board, "finding")[found["id"]]["summary"] == ANSWER["summary"] and board["usage/krish/claude"] == 500
    assert "What do parents trust?" in make_board_note(asha, "claude"), "asha's agents hear it with their next message"
    text = research.describe_findings(board)
    assert found["id"] in text and "They read every label twice" in text and "confirmed" in text

    research.decide(asha, found["id"], "use", "The list comes first now.", "asha")
    sync(asha, krish)
    assert read_board(krish)[f"verdict/{found['id']}"]["person"] == "asha", "krish sees what became of it"
    assert not research.describe_findings(read_board(krish)) and "What do parents trust?" not in (make_board_note(krish, "claude") or "")


def test_the_agent_hears_what_is_known_already_and_never_our_code(project, web):
    prepare(project)
    research.research(project, ["claude"], "Which dataset is free?", "me")
    research.research(project, ["claude"], "Who judges?", "me")
    assert "Which dataset is free?" in web["questions"][1] and "x = 1" not in web["questions"][1] and "Impact" in web["questions"][1]


def test_the_question_from_the_page_reaches_the_agent(project, monkeypatch, capsys):
    """The page writes the question after two dashes, so that "--version" is no option. The command never read it there: it said that nothing is new, and the question was gone."""
    asked = []
    monkeypatch.chdir(project)
    monkeypatch.setattr("allnighter.hack_commands.research", lambda project, agents, topic, person: asked.append((agents, topic)) or {"topic": topic, "summary": "Yes", "facts": [], "so": [], "unsure": ""})
    for words in (["--", "--version of what?"], ["Who judges?"]):
        assert main(["research", "--agents", "claude", *words]) == 0
    assert asked == [(["claude"], "--version of what?"), (["claude"], "Who judges?")]


def test_the_next_agent_tries_if_one_cannot(project, web, monkeypatch):
    monkeypatch.setitem(research.AGENTS, "broken", {"name": "Broken"})
    prepare(project)
    assert research.research(project, ["broken", "claude"], "Who judges?", "me")["agent"] == "claude" and web["agents"] == ["broken", "claude"]
    web["answer"] = "I couldn't open anything."
    with pytest.raises(ValueError, match="The research didn't work"):
        research.research(project, ["claude"], "Who judges?", "me")
    assert not any(value for key, value in list_values(read_board(project), "active").items()), "nobody looks as if they still worked"


def test_a_better_plan_reads_every_finding(project, web):
    prepare(project, TASK)
    with pytest.raises(ValueError, match="nothing new to plan with"):
        research.ask_for_plan(project)
    research.add_finding(project, "The jury's lead runs a school for the deaf.", "asha")
    research.ask_for_plan(project)
    assert choose_step(read_board(project), get_code_version(project)) == "improve"
    text = make_step_text(project, "claude", take=True)
    assert "school for the deaf" in text and "allnighter finding" in text and "No ranking yet" in text
    finding_id, = list_values(read_board(project), "finding")
    with pytest.raises(ValueError, match="why in one sentence"):
        research.decide(project, finding_id, "use", " ", "me")
    with pytest.raises(ValueError, match="no finding"):
        research.decide(project, "nope", "use", "because", "me")


def test_before_the_idea_is_chosen_the_ideas_get_better(project, web):
    from allnighter.hackathon import save, skip_step

    save(project, "brief", BRIEF)
    skip_step(project, "adopt")
    for key, value in (("rivals", []), ("winners", {"projects": [], "lessons": []}), ("longlist", [])):
        put(project, key, value)
    save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Second"}, {**PROPOSED, "name": "Third"}])
    research.add_finding(project, "Two schools would try it this week.", "me")
    research.ask_for_plan(project)
    assert choose_step(read_board(project), get_code_version(project)) == "idea"
    text = make_step_text(project, "claude")
    assert "Two schools" in text and "Second" in text and "better ideas" in text.lower()


def test_scouts_on_two_laptops_look_into_different_things(both_in_team, web, monkeypatch):
    from allnighter.team_sync import read_team

    krish, asha = both_in_team
    for folder in both_in_team:
        prepare(folder, TASK)
    put(krish, "ranking", {"time": time.time() - 5, "rank": 3, "of": 9, "total": 50, "gaps": [{"criterion": "Impact"}], "judges_said": ["thin proof"]})
    sync(krish, asha)
    found, real = [], research.research

    def meanwhile(project, agents, topic, person, angle):
        if person == "krish":  # asha asks for something while krish's agent still searches
            found.append(research.scout(asha, ["claude"], read_team(asha), "asha")["angle"])
        return real(project, agents, topic, person, angle)

    monkeypatch.setattr(research, "research", meanwhile)
    found.append(research.scout(krish, ["claude"], read_team(krish), "krish")["angle"])
    assert len(set(found)) == 2
    sync(krish, asha)
    assert not {*found} & {*research.find_angles(read_board(asha), read_rows(asha))}, "nobody looks for the same thing again"


def test_scouts_rest_when_nobody_uses_what_they_found(project, web):
    prepare(project, TASK)
    for number in range(research.MOST_OPEN):
        research.add_finding(project, f"Fact {number}", "me")
    assert research.find_angles(read_board(project), {}) == []


def test_an_answer_in_another_form_is_read_as_far_as_possible():
    """One sentence instead of a list became three pieces of advice with one letter each."""
    found = research.read_answer('{"summary": "yes", "facts": 5, "so": "Show the source"}')
    assert (found["facts"], found["so"]) == ([], ["Show the source"])


def test_questions_of_a_single_command_count_once(project, monkeypatch, capsys):
    from allnighter import council
    from allnighter.cli import main

    def ask(*_):
        agent_model.spent.append(("claude", 700))
        raise RuntimeError("no answer")  # it cost something anyway

    monkeypatch.chdir(project)
    monkeypatch.setattr(council, "ask_council", ask)
    before = sum(list_values(read_board(project), "usage").values())
    assert main(["council"]) == 1 and main(["show", "brief"]) is not None
    assert sum(list_values(read_board(project), "usage").values()) == before + 700
