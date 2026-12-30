"""What the organisers ask for, one by one: who can answer it, and when it is settled."""
import pytest

from allnighter.board import get, put, read_board
from allnighter.entry import answer_rule, describe_answers, list_settled, list_unanswered, make_id, settle_rules, sort_rule
from allnighter.hackathon import is_missing, leave_idea, save
from tests.test_hackathon import BRIEF, prepare, project  # noqa: F401

RULES = ["A public repository", "Every member is at least 18", "No copyrighted music", "Demo video of 3 minutes or less", "Submit the form before Friday"]


@pytest.fixture
def entry(project):
    prepare(project)
    save(project, "brief", {**BRIEF, "must": RULES}, is_same=True)
    return project


def look(project, rule, version="v1"):
    return next(answer for answer in describe_answers(read_board(project), version) if answer["name"] == rule)


@pytest.mark.parametrize("rule, kind", [
    ("Submit through the form on the hackathon page before December 31, 2026, 11:59 PM ET", "handing"),
    ("One entry per person or team, each person on one team only", "person"),
    ("Every member is at least 18 and is not a resident of the country", "person"),
    ("Consent of every person whose video or personal data is used", "person"),
    ("Meaningful use of the sponsor's API", "product"),
    ("A working prototype that judges can try: a live link, a test build or install steps", "product"),
    ("Project name, one-line pitch, description and the problem", "product"),
    ("Demo video of 3 minutes or less, public or unlisted", "video"),
    ("No third-party copyrighted material in the video without permission", "forbids"),
    ("Nothing unlawful, defamatory or hateful", "forbids"),
    ("API terms 3.5: not for health diagnosis", "forbids"),
    ("Never share, sell or transfer API credentials", "forbids"),
])
def test_each_rule_finds_who_can_answer_it(rule, kind):
    assert sort_rule(rule) == kind


def test_a_person_settles_a_rule_until_its_answer_changes(entry):
    ids = {rule: make_id(rule) for rule in RULES}
    settle_rules(entry, [ids["Every member is at least 18"], ids["No copyrighted music"]], "asha")
    assert look(entry, "Every member is at least 18")["state"] == look(entry, "No copyrighted music")["state"] == "confirmed"

    answer_rule(entry, ids["A public repository"], "https://github.com/asha/menu")
    assert look(entry, "A public repository")["state"] == "said"
    settle_rules(entry, [ids["A public repository"]], "asha")
    assert look(entry, "A public repository")["state"] == "confirmed"
    answer_rule(entry, ids["A public repository"], "https://github.com/asha/other")
    assert look(entry, "A public repository")["state"] == "said", "nobody has looked at this one"

    settle_rules(entry, [ids["Demo video of 3 minutes or less"]], "asha", why="Only the finalists need one")
    assert look(entry, "Demo video of 3 minutes or less")["state"] == "needless"
    settle_rules(entry, [ids["Demo video of 3 minutes or less"]], "asha", undo=True)
    assert look(entry, "Demo video of 3 minutes or less")["state"] == "missing"
    with pytest.raises(ValueError, match="different by now"):
        settle_rules(entry, ["nothing"], "asha")


def test_the_agent_hears_only_what_it_can_answer_and_the_entry_keeps_it(entry):
    said = list_unanswered(entry)
    assert "A public repository" in said and "at least 18" not in said and "copyrighted" not in said
    with pytest.raises(ValueError, match="Answer with a link"):
        answer_rule(entry, make_id(RULES[0]), "tbd")
    answer_rule(entry, make_id(RULES[0]), "https://github.com/asha/menu")
    settle_rules(entry, [make_id(RULES[1])], "asha")
    assert list_unanswered(entry) == "Every rule about the product has an answer."
    assert list_settled(read_board(entry)) == {RULES[0]: "https://github.com/asha/menu", RULES[1]: "Yes. asha confirmed it"}
    assert is_missing(read_board(entry), "submission"), "a few answers are no entry"

    put(entry, "submission", {"must": {rule: "Yes. asha confirmed it" for rule in RULES}, "text": "Our answers", "time": 9e9})
    assert look(entry, RULES[1])["state"] == "confirmed", "they said it about the rule itself, so the agent's words change nothing"
    assert look(entry, RULES[0]) | {"answer": "Yes. asha confirmed it", "state": "said"} == look(entry, RULES[0]), "the newest answer counts"


def test_another_idea_starts_with_no_answers(entry):
    settle_rules(entry, [make_id(RULES[1])], "asha")
    leave_idea(entry, "SafePlate")
    assert get(entry, f"rule/{make_id(RULES[1])}") is None
