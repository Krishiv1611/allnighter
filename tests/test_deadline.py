"""What costs the whole hackathon: nobody pressed Submit, the rules changed, or a commit came too late."""
import time

import pytest

from allnighter import rules_watch
from allnighter.board import get, put, read_board
from allnighter.final_check import save_submitted
from allnighter.hack_commands import make_step_text
from allnighter.hackathon import HOUR, choose_step, find_waiting, is_missing, make_board_note, save, skip_step
from allnighter.push import push_work
from allnighter.sources import sources_folder
from tests.helpers import run_git
from tests.test_hackathon import BRIEF, TASK, prepare, project  # noqa: F401
from tests.test_push import commit, name_for_commits, on_github  # noqa: F401

PAGE = ["Test Hack", "Submissions close on 31 January, 5 pm IST", "Impact 60%", "Quality 40%", "3 days left to submit"]


def set_hours_left(project, hours, total=20):
    put(project, "brief", {**get(project, "brief"), "deadline_time": time.time() + hours * HOUR, "started": time.time() + (hours - total) * HOUR})


def list_texts(project):
    return [item["text"] for item in find_waiting(read_board(project), "v1")]


# ---------- Did anybody press Submit? ----------

def test_the_team_hears_that_nobody_handed_in_the_entry(project):
    prepare(project, TASK)
    set_hours_left(project, 10)
    assert not any("Hand in our entry" in text for text in list_texts(project)), "too early"
    assert "handed in" not in make_board_note(project, "claude")

    set_hours_left(project, 1)
    assert "Hand in our entry" in list_texts(project)[0], "nothing is more important"
    assert "nobody has said yet that the entry is handed in" in make_board_note(project, "claude")

    set_hours_left(project, -1)
    assert "write to the organisers" in list_texts(project)[0]


def test_it_is_quiet_once_somebody_said_so_and_speaks_again_when_the_answers_change(project, monkeypatch):
    monkeypatch.setattr("allnighter.final_check.open_link", lambda link: "")
    prepare(project, TASK)
    set_hours_left(project, 1)
    save_submitted(project, "asha", "devpost.com/software/safe-plate")
    assert get(project, "submitted")["link"] == "https://devpost.com/software/safe-plate"
    assert not any("handed in" in text for text in list_texts(project)) and "handed in" not in make_board_note(project, "claude")

    put(project, "submission", {"must": {}, "text": "new answers", "time": time.time() + 1})
    assert "changed after you handed in" in list_texts(project)[0]
    save_submitted(project, "asha", undo=True)
    assert "Hand in our entry" in list_texts(project)[0]


# ---------- Did the organisers change something? ----------

@pytest.fixture
def pages(project, monkeypatch):
    """The hackathon's page: a saved copy, and what it says today."""
    save(project, "brief", {**BRIEF, "sources": ["https://hack.example/rules"], "deadline_quote": PAGE[1], "criteria": [{"name": "Impact", "weight": 60, "quote": "Impact 60%"}, {"name": "Quality", "weight": 40, "quote": "Quality 40%"}]})
    sources_folder(project).mkdir(parents=True)
    (sources_folder(project) / "rules.txt").write_text("Source: https://hack.example/rules\n\n" + "\n".join(PAGE) + "\n", encoding="utf-8")
    today = {"https://hack.example/rules": [*PAGE]}
    monkeypatch.setattr(rules_watch, "read_page", today.get)
    return today


def test_a_new_deadline_is_noticed_once_and_an_agent_corrects_it(project, pages):
    pages["https://hack.example/rules"] = [PAGE[0], "Extended! Submissions close on 2 February, 5 pm IST", *PAGE[2:]]
    changed = rules_watch.look_again(project)
    assert changed["lost"] == ["the deadline"] and changed["new"] == ["Extended! Submissions close on 2 February, 5 pm IST"]
    board = read_board(project)
    assert choose_step(board, "v1") == "reread", "before anything is built on the old deadline"
    assert any("2 February" in text for text in list_texts(project))
    text = make_step_text(project, "claude")
    assert "2 February" in text and "https://hack.example/rules" in text and "allnighter show brief" in text

    assert rules_watch.look_again(project) is None, "the same news comes only once"
    assert get(project, "rules_changed"), "but it stays until somebody dealt with it"
    save(project, "brief", {**get(project, "brief"), "deadline": "2099-02-02T17:00:00+05:30"})
    assert not get(project, "rules_changed") and choose_step(read_board(project), "v1") != "reread"


def test_what_changes_every_hour_is_no_news(project, pages):
    pages["https://hack.example/rules"] = [*PAGE[:-1], "2 days left to submit", "1,204 participants must have fun", "Submissions so far: 87 projects", "Lunch is served"]
    assert rules_watch.look_again(project) is None
    pages["https://hack.example/rules"] = None  # the page is away
    assert rules_watch.look_again(project) is None and not get(project, "rules_changed")


def test_a_person_can_say_that_the_news_means_nothing_and_the_next_news_still_counts(project, pages):
    pages["https://hack.example/rules"] = [*PAGE, "Submissions need a logo"]
    assert rules_watch.look_again(project)
    skip_step(project, "reread")
    assert choose_step(read_board(project), "v1") != "reread"
    pages["https://hack.example/rules"] += ["Every video must show the team"]
    assert rules_watch.look_again(project)["new"] == ["Every video must show the team"]
    assert choose_step(read_board(project), "v1") == "reread"


def test_python_looks_once_an_hour_and_never_after_the_end(project, pages, monkeypatch):
    looks = []
    monkeypatch.setattr(rules_watch, "look_again", lambda project: looks.append(1) or put(project, "rules_seen", time.time()))
    rules_watch.look_if_old(project)
    rules_watch.look_if_old(project)
    assert len(looks) == 1
    put(project, "rules_seen", time.time() - 2 * HOUR)
    set_hours_left(project, -1)
    rules_watch.look_if_old(project)
    assert len(looks) == 1


def test_a_rule_that_came_later_needs_an_answer_too(project):
    prepare(project, TASK)
    put(project, "submission", {"must": {"public repository": "https://github.com/a/b"}, "time": time.time()})
    assert not is_missing(read_board(project), "submission")
    save(project, "brief", {**BRIEF, "must": ["public repository", "a logo"]})
    assert is_missing(read_board(project), "submission")


# ---------- Nothing goes to GitHub after the deadline ----------

def test_a_late_commit_stays_here_until_a_person_decides(krish, repositories):  # noqa: F811
    prepare(krish)
    set_hours_left(krish, 1)
    commit(krish, "app.py", "x = 2\n")
    assert push_work(krish, "krish").startswith("Pushed")

    set_hours_left(krish, -0.2)
    before = on_github(repositories)
    commit(krish, "app.py", "x = 3\n")
    said = push_work(krish, "krish")
    assert "deadline has passed" in said and "1 commit stays" in said and on_github(repositories) == before
    assert any("deadline has passed" in text for text in list_texts(krish))
    assert push_work(krish, "krish", is_late_wanted=True).startswith("Pushed") and on_github(repositories) != before
    assert push_work(krish, "krish") == "" and not get(krish, "push/krish")
