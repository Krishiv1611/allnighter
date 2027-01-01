"""Rounds, slides, a start, a team size and a live final: what real hackathons have beside their one deadline."""
import re
import time
from datetime import datetime, timezone

import pytest

from allnighter import dates
from allnighter.board import get, put, read_board
from allnighter.dates import read_until
from allnighter.hack_commands import STEPS, make_step_text
from allnighter.hackathon import HOUR, change_deadline, check_form, choose_step, list_waiting, read_tasks, save
from allnighter.paper import count_pages, save_paper
from allnighter.push import push_work
from tests.test_evidence_and_checks import clock, loop  # noqa: F401
from tests.test_hackathon import BRIEF, TASK, prepare, project  # noqa: F401
from tests.test_push import commit, name_for_commits, on_github  # noqa: F401

SLIDES = {"what": "Slides for round 1", "form": "pdf", "most_pages": 2}


def at(hours):
    return datetime.fromtimestamp(time.time() + hours * HOUR, timezone.utc).isoformat()


def set_brief(project, **changes):  # noqa: F811
    save(project, "brief", {**BRIEF, **changes})


def step(project):  # noqa: F811
    return choose_step(read_board(project), "v")


# ---------- What an agent may save ----------

@pytest.mark.parametrize("wrong, words", [
    ({"hand_ins": ["slides"]}, '"hand_ins" must be a list'), ({"hand_ins": [{"what": "Slides", "until": "Thursday"}]}, "write the date like this"),
    ({"hand_ins": [{"what": "Slides", "until": "2027-01-01T10:00:00"}]}, "time zone"), ({"hand_ins": [{"what": "Slides", "form": "poster"}]}, '"form" is one of'),
    ({"team_size": [4, 1]}, "smallest and the largest"), ({"final": {"how": "live"}}, '"final" must say when'),
])
def test_a_date_that_python_cannot_read_is_refused(project, wrong, words):  # noqa: F811
    with pytest.raises(ValueError, match=words):
        set_brief(project, **wrong)


# ---------- Rounds before the end ----------

def test_a_near_date_comes_first_and_a_missed_one_is_no_secret(project):  # noqa: F811
    prepare(project, TASK)
    set_brief(project, hand_ins=[{"what": "Form of round 1", "until": at(5), "form": "form"}])
    assert "Hand in: Form of round 1" in list_waiting(read_board(project), "v")[0] and "HOURS LEFT" in list_waiting(read_board(project), "v")[0]
    [task_id] = [task_id for task_id, task in read_tasks(read_board(project)).items() if task["title"].startswith("Hand in:")]
    set_brief(project, hand_ins=[{"what": "Form of round 1", "until": at(90), "form": "form"}])
    assert "Until: " in str(list_waiting(read_board(project), "v")) and "HOURS LEFT" not in str(list_waiting(read_board(project), "v")), "the organisers moved it"
    put(project, f"task/{task_id}", {**get(project, f"task/{task_id}"), "due": time.time() - 60})
    assert "THIS DATE HAS PASSED" in list_waiting(read_board(project), "v")[0]


def test_an_agent_makes_the_slides_in_time_and_the_building_goes_on_before(project):  # noqa: F811
    prepare(project, TASK)
    set_brief(project, hand_ins=[{**SLIDES, "until": at(200)}])
    assert step(project) == "build", "there is a lot of time"
    set_brief(project, hand_ins=[{**SLIDES, "until": at(1.5)}])
    assert step(project) == "paper"
    text = make_step_text(project, "claude")
    assert "Slides for round 1" in text and "HOURS LEFT" in text and "never call" in text.lower()
    put(project, "paper/slides-for-round-1", {"file": ".allnighter/hand-in/slides-for-round-1.pdf", "pages": 2, "time": 1})
    assert step(project) == "build"
    assert any("The file is ready" in text and "slides-for-round-1.pdf" in text for text in list_waiting(read_board(project), "v"))


def test_the_last_round_is_not_handed_in_because_the_first_one_was(project):  # noqa: F811
    set_brief(project, deadline=at(2))
    put(project, "submitted", {"by": "me", "link": "", "time": time.time()})
    change_deadline(project, at(26))
    assert get(project, "submitted"), "one more day is no new round"
    set_brief(project, deadline=at(500))
    assert not get(project, "submitted")


def test_shortly_before_the_end_the_form_comes_before_an_unfinished_product(project):  # noqa: F811
    prepare(project, {**TASK, "first": True})
    brief = get(project, "brief")
    put(project, "brief", {**brief, "started": time.time() - 40 * HOUR, "deadline_time": time.time() + 1.8 * HOUR})
    assert step(project) == "build"
    put(project, "brief", {**brief, "started": time.time() - 40 * HOUR, "deadline_time": time.time() + 0.8 * HOUR})
    assert step(project) != "build"


# ---------- The file itself ----------

def make_slides(project, count, text="Hello"):  # noqa: F811
    folder = project / ".allnighter" / "hand-in"
    folder.mkdir(exist_ok=True)
    style = "@page { size: 1280px 720px; margin: 0 } body { margin: 0 } section { width: 1280px; height: 720px; overflow: hidden; break-after: page } section:last-child { break-after: auto }"
    (folder / "source.html").write_text(f"<style>{style}</style>" + f"<section><h1>{text}</h1></section>" * count)
    return ".allnighter/hand-in/source.html"


def test_slides_are_printed_counted_and_kept(project):  # noqa: F811
    pytest.importorskip("playwright")
    set_brief(project, hand_ins=[{**SLIDES, "until": at(5)}])
    assert "2 pages" in save_paper(project, SLIDES["what"], make_slides(project, 2))
    assert count_pages(project / get(project, "paper/slides-for-round-1")["file"]) == 2
    with pytest.raises(ValueError, match="It has 3 pages, and at most 2"):
        save_paper(project, SLIDES["what"], make_slides(project, 3))
    with pytest.raises(ValueError, match="cut off"):
        save_paper(project, SLIDES["what"], make_slides(project, 1, "word<br>" * 60))


def test_shifted_slides_are_refused_and_our_own_layout_fits(project):  # noqa: F811
    pytest.importorskip("playwright")
    set_brief(project, hand_ins=[{"what": "Slides", "form": "pdf"}])
    style = re.search(r"<style>.*?</style>", (STEPS / "paper.md").read_text(encoding="utf-8"))[0]
    source = project / ".allnighter" / "slides.html"
    source.write_text(style + "<section><h1>Hello</h1></section>" * 4)
    assert "4 pages" in save_paper(project, "Slides", ".allnighter/slides.html")
    source.write_text(style.replace("padding: 64px; overflow: hidden;", "") + "<section><h1>Hello</h1></section>" * 4)
    with pytest.raises(ValueError, match="4 slides became"):
        save_paper(project, "Slides", ".allnighter/slides.html")


def test_a_wrong_or_missing_file_is_refused(project):  # noqa: F811
    set_brief(project, hand_ins=[SLIDES])
    (project / "deck.pptx").write_bytes(b"x" * 5000)
    for what, file, words in (("Slides for round 1", "deck.pptx", r"want \.pdf"), ("Slides for round 1", "none.pdf", "There is no file"), ("A poem", "deck.pptx", "know no such file")):
        with pytest.raises(ValueError, match=words):
            save_paper(project, what, file)


def test_a_sentence_is_no_slide_deck(project):  # noqa: F811
    rule = "Project deck (PDF only, max 10 slides)"
    set_brief(project, must=[rule])
    (project / ".allnighter" / "submission.md").write_text("x")
    with pytest.raises(ValueError, match="names none that exists"):
        save(project, "submission", {"must": {rule: "The team uploads it"}})
    (project / "deck.pdf").write_bytes(b"x")
    save(project, "submission", {"must": {rule: "deck.pdf, with 9 slides"}})


@pytest.mark.parametrize("field", ["Problem (150-250 words)", "Problem (150–250 words)", "Problem (between 150 and 250 words)"])
def test_a_range_of_words_is_a_limit_on_both_sides(field):
    check_form({field: "word " * 200}, [])
    for count in (20, 600):
        with pytest.raises(ValueError, match="150 to 250 words"):
            check_form({field: "word " * count}, [])


# ---------- Before the start, and who may enter ----------

def test_nobody_builds_before_the_start_unless_a_person_allows_it(krish, repositories):  # noqa: F811
    prepare(krish, {**TASK, "first": True})
    set_brief(krish, begins=at(72), deadline=at(96))
    assert step(krish) == "early" and "write no code now" in make_step_text(krish, "claude")
    before = on_github(repositories)
    commit(krish, "app.py", "x = 1\n")
    assert "hasn't begun" in push_work(krish, "krish") and on_github(repositories) == before
    put(krish, "early_allowed", True)
    assert step(krish) == "build" and push_work(krish, "krish").startswith("Pushed")


def test_the_loop_waits_for_the_start(project, loop, clock):  # noqa: F811
    set_brief(project, begins=at(72), deadline=at(96))
    assert "The hackathon begins on" in loop["run"](rounds=5, hours=8)


def test_the_team_hears_on_the_first_day_that_it_may_not_enter(project):  # noqa: F811
    set_brief(project, team_size=[4, 6], who_may_enter="students of one college")
    first = list_waiting(read_board(project), "v")[0]
    assert "4 to 6 people" in first and "students of one college" in first


# ---------- The live final ----------

def test_after_the_deadline_the_team_prepares_for_the_final(project):  # noqa: F811
    prepare(project, TASK)
    set_brief(project, final={"when": at(120), "how": "10 minutes live"})
    put(project, "brief", {**get(project, "brief"), "deadline_time": time.time() - HOUR})
    assert step(project) == "stage" and "10 minutes live" in make_step_text(project, "claude")
    save(project, "stage", {"pitch": "Hello", "questions": [{"question": "Why?", "answer": "Because."}] * 5})
    assert step(project) == "over"
    text = make_step_text(project, "claude")
    assert "rehearse" in text and "which place" not in text
    put(project, "brief", {**get(project, "brief"), "final": {"when": "", "time": time.time() - 60}})
    assert "which place" in make_step_text(project, "claude")


def test_the_pages_are_watched_until_the_final():
    brief = {"deadline_time": 100, "final": {"time": 300}, "hand_ins": [{"due": 200}]}
    assert dates.get_last_date(brief) == 300 and dates.get_last_date({"deadline_time": 100}) == 100


def test_a_date_in_words_counts_too():
    """Agents write "until" in words, and nobody was ever reminded of it."""
    near = datetime(2027, 1, 19, 21, 29).timestamp()
    assert read_until("Fri 01 Jan, 23:00", near) == datetime(2027, 1, 1, 23, 0).timestamp()
    assert read_until("30 December 9:05", near) == datetime(2026, 12, 30, 9, 5).timestamp(), "the year before is nearer"
    assert read_until("before the video", near) == read_until("", near) == read_until("31 Feb, 10:00", near) == 0
