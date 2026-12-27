"""Reading sources, finding rivals and ranking. GitHub and the judge are replaced; everything else is real."""
import json
import re

import httpx
import pytest

from allnighter import competitors, judge, sources
from allnighter.board import list_values, put, read_board
from allnighter.hackathon import save
from tests.helpers import run_git
from tests.test_hackathon import BRIEF, project  # noqa: F401 (a fixture)

PAGE = """<html><head><title>x</title><script>var hidden = 1</script></head><body><p>Menu</p>
<h1>Test Hack</h1><p>Judged on <b>Impact</b> and quality.</p><a href="/rules">Rules</a><a href="/about">About</a>
<a href="https://other.example/rules">Other</a></body></html>"""


# ---------- Reading ----------

def test_a_page_becomes_short_text():
    lines, links = sources.read_html(PAGE)
    assert lines[:3] == ["x", "Menu", "Test Hack"] and "Judged on Impact and quality." in lines
    assert "hidden" not in " ".join(lines)
    assert sources.find_helpful_links("https://hack.example/", links) == ["https://hack.example/rules"]


def test_reading_follows_the_rules_page_and_keeps_repeated_lines_once(project, monkeypatch):
    pages = {"https://hack.example/": PAGE, "https://hack.example/rules": "<p>Menu</p><p>Deadline: 31 January</p>"}
    monkeypatch.setattr(sources, "download", pages.__getitem__)
    assert sources.read_sources(project, ["https://hack.example/"]) == 2
    rules = (project / ".allnighter" / "sources" / "hack-example-rules.txt").read_text()
    assert "Deadline: 31 January" in rules and "Menu" not in rules


@pytest.mark.parametrize("status, text, words", [(403, "", "doesn't let programs"), (200, "<title>Just a moment...</title>", "doesn't let programs"), (404, "", "answered 404")])
def test_a_blocked_page_says_what_to_do(monkeypatch, status, text, words):
    monkeypatch.setattr(httpx, "get", lambda *_, **__: httpx.Response(status, text=text))
    with pytest.raises(ValueError, match=words):
        sources.download("https://hack.example/")


def test_quotes_that_no_source_has_are_reported(project):
    page = project / "rules.html"
    page.write_text("<p>Closes on <b>31 January</b>, 5 pm.</p>")
    sources.read_sources(project, [str(page)])
    brief = {"deadline_quote": "closes on 31 January", "criteria": [{"quote": "wins a car"}, {}]}
    assert sources.find_missing_quotes(project, brief) == ["wins a car", ""]


# ---------- Finding rivals ----------

def make_item(name, **changes):
    return {"full_name": name, "description": "An app", "size": 5, "stargazers_count": 0, "pushed_at": "2026-01-01", "homepage": "", "license": None, **changes}


def test_the_scan_leaves_out_ourselves_and_empty_projects(project, monkeypatch):
    run_git(project, "init", "-q")
    run_git(project, "remote", "add", "origin", "https://github.com/us/ours.git")
    save(project, "brief", BRIEF)
    asked = []

    def ask(_, path):
        asked.append(path)
        by_name = "Test%20Hack" in path
        return {"items": [make_item("us/Ours"), make_item("a/empty", size=0), make_item("b/rival")] if by_name else [make_item("c/similar", stargazers_count=99)]}

    monkeypatch.setattr(competitors, "ask", ask)
    assert [rival["name"] for rival in competitors.scan(project, ["food app"])] == ["b/rival", "c/similar"]
    assert len(asked) == 2
    assert len(competitors.scan(project, [])) == 2  # a later scan adds to the list


def test_the_scan_never_asks_github_too_often(project, monkeypatch):
    save(project, "brief", {**BRIEF, "tags": ["one", "two", "three"]})
    asked = []
    monkeypatch.setattr(competitors, "ask", lambda _, path: asked.append(path) or {"items": [make_item(f"a/{len(asked)}-{number}") for number in range(100)]})
    competitors.scan(project, ["x", "y", "z"])
    assert len(asked) <= competitors.MAX_REQUESTS
    assert all(any(f"q={word}%20" in path for path in asked) for word in "xyz")


def test_a_card_shows_what_a_project_has():
    readme = "# App\n![shot](a.png)\n```\nnpm install\n```\n[Try it](https://a.vercel.app) <b>90%</b> fewer mistakes"
    card = competitors.make_card("a/b", readme, ["src/app.test.ts", "LICENSE", ".github/workflows/ci.yml", ".env"])
    shown = {name for name, there in card["signals"].items() if there}
    assert shown == {"live demo", "screenshots", "install steps", "measured results", "tests", "automatic checks", "license"}
    assert "[image]" in card["readme"] and "npm" not in card["readme"] and "<b>" not in card["readme"]


# ---------- Ranking ----------

def answer_for(question, ours, rivals):
    """A judge that knows our README by its text."""
    parts = re.findall(r"Project (\w)\..*?\n==\w+==\n(.*?)\n==\w+==", question, re.DOTALL)
    return json.dumps({
        letter: {"scores": {"Impact": ours if "OURS" in text else rivals, "Quality": ours if "OURS" in text else rivals}, "best": "b", "gap": "g"}
        for letter, text in parts
    })


@pytest.fixture
def ranked(project, monkeypatch):
    """A project with 9 rivals. Returns the questions that the judge received."""
    save(project, "brief", BRIEF)
    (project / "README.md").write_text("OURS")
    names = [f"team{number}/rival{number}" for number in range(9)]
    put(project, "rivals", [{"name": name} for name in names])
    cards = [{**competitors.make_card(name, f"{name} readme", ["a", "b", "c", "LICENSE"]), "pushed": "1"} for name in names]
    monkeypatch.setattr(judge, "fetch_cards", lambda *_: cards)
    questions = []

    def ask_agent(agent, question):
        questions.append(question)
        return "Here it is:\n" + answer_for(question, 4, 6)

    monkeypatch.setattr("allnighter.agent_model.ask_agent", ask_agent)
    return questions


def test_the_ranking_uses_the_weights_and_finds_the_gaps(project, ranked):
    ranking = judge.rank(project, ["claude"])
    assert (ranking["rank"], ranking["of"], ranking["total"]) == (10, 10, 40.0)
    assert ranking["gaps"][0]["criterion"] == "Impact"  # the same distance, but more weight
    assert ranking["missing"] == ["license"]
    assert ">> US <<" in judge.describe_ranking(ranking)


def test_a_rival_is_only_judged_again_together_with_the_strongest(project, ranked):
    judge.rank(project, ["claude"])
    assert len(ranked) == 2  # 9 rivals, at most 7 in one question
    ranked.clear()
    judge.rank(project, ["claude"])
    assert len(ranked) == 1 and ranked[0].count("\nProject ") == 1 + judge.RIVALS_EACH_TIME
    assert len(read_board(project)["history"]) == 2


def test_the_judge_never_sees_names(project, ranked):
    judge.rank(project, ["claude"])
    assert not re.search(r"team\d|rival\d", " ".join(ranked))


def test_an_incomplete_answer_is_never_guessed():
    with pytest.raises(ValueError, match="wasn't complete"):
        judge.read_answer('{"A": {"scores": {"Impact": 9}}}', {"A": "us"}, BRIEF["criteria"])


def test_a_score_outside_the_scale_is_cut():
    result = judge.read_answer('{"A": {"scores": {"Impact": 100, "Quality": -5}}}', {"A": "a/b"}, BRIEF["criteria"])
    assert result["a/b"]["scores"] == {"Impact": 10, "Quality": 0}


def test_ranking_without_a_readme_is_explained(project):
    save(project, "brief", BRIEF)
    put(project, "rivals", [])
    with pytest.raises(ValueError, match="Write a README first"):
        judge.rank(project, ["claude"])


def test_scores_are_kept_on_the_board(project, ranked):
    judge.rank(project, ["claude"])
    assert len(list_values(read_board(project), "score")) == 9
