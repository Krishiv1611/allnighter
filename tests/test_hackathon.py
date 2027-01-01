"""The board, the brief, the time and the choice of the next step."""
import json
import time
from datetime import datetime, timezone

import pytest

from allnighter import board as shared
from allnighter import evidence_plan, explore, hackathon
from allnighter.board import read_rows
from allnighter.code_version import run_git
from allnighter.git_tools import EMPTY_FOLDER
from allnighter.hack_commands import describe_missing_work, make_step_text
from allnighter.hackathon import (
    HOUR, WORK_LASTS, add_note, add_tasks, change_deadline, check_brief, choose_free_step, choose_idea, choose_step, describe_status, finish_task, get_phase, hunt_again, is_old, edit_task, set_features_until,
    find_waiting, is_stuck, list_open_tasks, list_skipped, list_waiting, make_board_note, read_tasks, save, share_files, skip_step, take_next,
)
from allnighter.team_save import make_commit
from allnighter.testing import LOOKS
from tests.helpers import read_note, run_hook

BRIEF = {
    "name": "Test Hack", "deadline": "2099-01-31T17:00:00+05:30", "must": ["public repository"], "frontend": True,
    "criteria": [{"name": "Impact", "weight": 60}, {"name": "Quality", "weight": 40}],
}
IDEA = {
    "name": "SafePlate", "one_line": "Parents see what is safe to eat.", "user": "a parent", "main_path": "paste a menu",
    "features": ["Menu check"], "different": "any menu", "evidence": ["5 parents"], "approved_by": "Asha",
    "council": [{"agent": "claude", "pays": ""}],  # attacked, and nothing is left to settle
}
PROPOSED = {
    **IDEA, "moment": "the photo of a menu turns red where the nuts are", "hours": 10, "risk": "menus as photos", "scores": {"Impact": 8, "Quality": 6},
    "need": [{"quote": "I read every label twice", "source": "https://forum.example/1"}, {"quote": "The menu never says it", "source": "https://forum.example/2"}],
    "payer": {"who": "school kitchens", "now": "120 euros a month for allergen lists", "quote": "The licence costs 120 euros a month", "source": "https://kitchen.example/prices"},
    "rivals": [{"name": "asha/menu-app", "does": "lists dishes", "lacks": "allergens"}], "tried": "OK: read one menu, 9 of 10 dishes right",
}
WINNERS = {
    "projects": [{"name": "a"}], "lessons": ["b"],
    "judges": {"how": "live, 4 minutes each", "people": [{"who": "A school's head", "work": "education", "cares": "children who can use it alone"}], "notice": ["tired of chat windows"]},
}
TASK = {"title": "Main path", "done_when": "it works", "kind": "feature"}
TESTED = {"round": 1, "looks": {look: {} for look in LOOKS}, "time": 0, "code_version": "v1", "serious": 0, "begun": 0}  # and nothing was found


@pytest.fixture
def project(tmp_path):
    (tmp_path / ".allnighter").mkdir()
    (tmp_path / ".allnighter" / "settings.json").write_text("{}")
    (tmp_path / "app.py").write_text("x = 1\n")
    return tmp_path


def list_work(project):
    """The team's tasks, without what the rules ask of people."""
    return [task for task in read_tasks(shared.read_board(project)).values() if task["kind"] != "submit"]


def attack(project, **points):
    """The council has judged these ideas."""
    shared.put(project, "council", {name: {"total": total, "rules": 60, "human": 60, "said": [{"agent": "claude", "total": total, "loses": "ten others have it", "pays": "UNSURE: no price found"}]} for name, total in points.items()})


def prepare(project, *tasks):
    save(project, "brief", BRIEF)
    save(project, "winners", WINNERS)
    shared.put(project, "rivals", [])
    save(project, "idea", IDEA)
    if tasks:
        add_tasks(project, list(tasks))
        shared.put(project, "proof_plan", {"seen": [], "chosen": [], "others": []})


# ---------- The board ----------

def test_the_newest_value_wins(project):
    shared.put(project, "a", 1)
    shared.put(project, "a", {"b": 2})
    assert shared.read_board(project) == {"a": {"b": 2}}


def test_secrets_never_reach_the_board(project):
    shared.put(project, "note/1", {"text": ["key is sk-abcdefghijklmnopqrstuvwxyz"]})
    assert "sk-abc" not in str(shared.read_board(project))


def test_only_one_agent_gets_a_claim_until_it_ends(project):
    assert shared.claim(project, "claim/x", "me/claude", 60) == "me/claude"
    assert shared.claim(project, "claim/x", "me/codex", 60) == "me/claude"
    assert shared.claim(project, "claim/x", "me/codex", 0) == "me/codex"


# ---------- The brief ----------

@pytest.mark.parametrize("change, words", [
    ({"deadline": "31 January"}, "Write the deadline like this"),
    ({"deadline": "2099-01-31T17:00:00"}, "time zone"),
    ({"criteria": [{"name": "Impact", "weight": 0}]}, "above 0"),
    ({"must": []}, "Missing: must"),
    ({"frontend": "yes"}, "true or false"),
    ({"deadline": "2020-01-31T17:00:00+05:30"}, "in the past"),
    ({"criteria": ["Impact"]}, "must be a list like this"),
    ({"must": "a video"}, "must be a list like this"),
])
def test_a_wrong_brief_is_explained(change, words):
    with pytest.raises(ValueError, match=words):
        check_brief({**BRIEF, **change})


def test_an_idea_must_be_narrow(project):
    with pytest.raises(ValueError, match="At most 6"):
        save(project, "idea", {**IDEA, "features": list("abcdefg")})


@pytest.mark.parametrize("answer, words", [
    (None, "public repository"), ("TODO", "public repository"), ("later.", "public repository"), ("video.mp4", "There is no file"),
])
def test_a_submission_must_answer_every_requirement(project, answer, words):
    save(project, "brief", BRIEF)
    with pytest.raises(ValueError, match=words):
        save(project, "submission", {"must": {"something else": "x", "public repository": answer}})


def test_every_teammate_gets_the_text_of_the_submission(project):
    save(project, "brief", BRIEF)
    answer = {"must": {"public repository": "https://github.com/us/app"}}
    with pytest.raises(ValueError, match="submission.md"):
        save(project, "submission", answer)
    (project / ".allnighter" / "submission.md").write_text("Our story")
    save(project, "submission", answer)
    assert shared.get(project, "submission")["text"] == "Our story"


@pytest.mark.parametrize("change, words", [
    ({"user": "Everyone"}, "one specific user"), ({"hours": None}, "Missing: hours"), ({"scores": {"Impact": 9}}, "also score Quality"),
])
def test_a_vague_idea_is_refused(project, change, words):
    save(project, "brief", BRIEF)
    with pytest.raises(ValueError, match=words):
        save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other", **change}])


def test_a_new_deadline_does_not_start_the_hackathon_again(project):
    save(project, "brief", BRIEF)
    shared.put(project, "brief", {**shared.get(project, "brief"), "started": time.time() - 42 * HOUR})
    before = shared.get(project, "brief")["started"]
    soon = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + 2 * HOUR))
    save(project, "brief", {**BRIEF, "deadline": soon})
    assert shared.get(project, "brief")["started"] == before and get_phase(shared.get(project, "brief")) == "finish"
    change_deadline(project, soon.replace("+00:00", "Z"))
    assert shared.get(project, "brief")["started"] == before


@pytest.mark.parametrize("hours, expected", [(1, "build"), (32, "build"), (34, "finish"), (36, "over")])
def test_features_freeze_before_the_end(hours, expected):
    assert get_phase({"started": 0, "deadline_time": 36 * HOUR}, now=hours * HOUR) == expected


def test_the_team_decides_how_long_new_features_are_built(project):
    """The rule was the last 15% of the time, and nobody could change it."""
    with pytest.raises(ValueError, match="Read the hackathon first"):
        set_features_until(project, 1)
    prepare(project, TASK)
    shared.put(project, "brief", check_brief(begin(0.98)))  # 2 of 100 hours are left
    see = lambda: (get_phase(shared.get(project, "brief")), [task["title"] for task in list_open_tasks(shared.read_board(project))])  # noqa: E731
    assert see() == ("finish", [])
    set_features_until(project, 0)
    assert see() == ("build", [TASK["title"]]), "up to the deadline itself"
    save(project, "brief", begin(0.98))
    assert see()[0] == "build", "reading the rules again changes nothing"
    set_features_until(project, 2.5)
    assert see()[0] == "finish"
    for wrong in (-1, 101, float("nan"), "soon"):
        with pytest.raises(ValueError, match="between the start and the deadline"):
            set_features_until(project, wrong)


def test_what_a_person_asks_for_is_built_at_any_time(project):
    """After the freeze it stood on the plan, and no agent ever took it."""
    prepare(project, TASK)
    edit_task(project, "new", title="A dark mode for the pitch", done_when="it is dark")
    shared.put(project, "brief", check_brief(begin(0.98)))
    assert [task["title"] for task in list_open_tasks(shared.read_board(project))] == ["A dark mode for the pitch"]


def test_features_until_the_deadline_cost_us_neither_video_nor_form(project):
    prepare(project, TASK)
    now, early = {"code_version": "v1", "time": time.time()}, {"code_version": "v1", "time": time.time() - 9 * HOUR}
    for key, value in {"task/0": {**TASK, "status": "done", "order": 0, "time": now["time"]}, "check": {**now, "problems": []}}.items():
        shared.put(project, key, value)
    shared.put(project, "brief", {**check_brief(begin(0.985)), "finish_hours": 0})
    shared.put(project, "hunt", "again")
    see = lambda **more: choose_step({**shared.read_board(project), **more}, "v1")  # noqa: E731
    assert see() == "video", "also before a search that a person asked for"
    assert see(video=early) == "video", "it doesn't show what was built since"
    assert see(video=now) == "submit" and see(video=now, submission=early) == "submit"
    assert see(video=now, submission=now) == "final"
    shared.put(project, "hunt", {})
    assert see(video=now, submission=now, final=now) == "build", "and then the building goes on"


# ---------- The next step ----------

def test_a_person_can_ask_for_another_hunt(project):
    with pytest.raises(ValueError, match="after the rules are read"):
        hunt_again(project)
    save(project, "brief", BRIEF)
    skip_step(project, "adopt")
    save(project, "winners", WINNERS)
    assert choose_step(shared.read_board(project), "v1") == "explore", "projects from version 0.5 have searched already"
    hunt_again(project)
    assert choose_step(shared.read_board(project), "v1") == "hunt"


def test_the_steps_come_in_order(project):
    def step():
        return choose_step(shared.read_board(project), "v1")

    assert step() == "read"
    save(project, "brief", BRIEF)
    assert step() == "adopt"  # the folder has code already
    skip_step(project, "adopt")
    assert step() == "hunt"
    with pytest.raises(ValueError, match="Try at least 5 searches"):
        save(project, "hunt", {"learned": ["They name acme-sdk"], "hidden": "Teams without a README"})
    shared.put(project, "tried", {f"clue {number}": [9, 1, 2] for number in range(5)})
    save(project, "hunt", {"learned": ["They name acme-sdk"], "hidden": "Teams without a README"})
    shared.put(project, "rivals", [])
    assert step() == "research"
    save(project, "winners", WINNERS)
    assert step() == "explore"
    shared.put(project, "longlist", [])
    assert step() == "idea"
    save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other"}])
    assert step() == "council"
    attack(project, SafePlate=60, Other=50)
    assert step() == "answer", "no idea goes on before an agent has answered the council"
    shared.put(project, "answered", 1)
    assert step() == "choose"
    save(project, "idea", IDEA)
    assert step() == "plan"
    with pytest.raises(ValueError, match="main path"):
        save(project, "tasks", [TASK])
    add_tasks(project, [{**TASK, "added": True}])  # one that a person added is no plan
    assert step() == "plan"
    save(project, "tasks", [{**TASK, "first": True}])
    assert step() == "evidence"  # before the building starts, because it can need hours or other people
    shared.put(project, "proof_plan", {"seen": ["tests"], "chosen": [], "others": []})
    assert step() == "build"
    for _ in range(2):
        finish_task(project, list_open_tasks(shared.read_board(project))[0]["id"], "works")
    assert step() == "check"
    shared.put(project, "check", {"code_version": "v1", "problems": ["broken"]})
    assert step() == "fix"
    shared.put(project, "check", {"code_version": "v1", "problems": []})
    assert step() == "test"  # what the check can't find
    shared.put(project, "test", TESTED)
    assert step() == "rank"
    shared.put(project, "rival_proof", {"strong": ["tests", "users"]})
    assert step() == "evidence"  # strong rivals show a kind of proof that nobody has thought about
    shared.put(project, "proof_plan", {"seen": ["tests", "users"], "chosen": [], "others": []})
    shared.put(project, "ranking", {"code_version": "v1", "rank": 3, "of": 3})
    assert step() == "improve"  # the last place is no success
    shared.put(project, "ranking", {"code_version": "v1", "rank": 2, "of": 30})
    assert step() == "improve"  # and neither is the second one. We want to win
    shared.put(project, "ranking", {"code_version": "v1", "rank": 1, "of": 30, "sure": False})
    assert step() == "improve"  # one lucky score is no lead
    shared.put(project, "ranking", {"code_version": "v1", "rank": 1, "of": 30, "sure": True})
    assert step() == "video"
    shared.put(project, "video", {})
    assert step() == "eyes"  # a stranger looks at the video
    shared.put(project, "eyes", {"video": {"weaknesses": []}})
    assert step() == "submit"
    shared.put(project, "submission", {"must": {"public repository": "https://github.com/a/b"}})
    assert step() == "final"
    broken = {"code_version": "v1", "problems": ["In a fresh copy, pytest fails: x"], "repairable": ["In a fresh copy, pytest fails: x"]}
    shared.put(project, "final", {**broken, "tries": {"In a fresh copy, pytest fails": 1}})
    assert step() == "fix"  # one repair, and then a person must look
    shared.put(project, "final", {**broken, "tries": {"In a fresh copy, pytest fails": 2}})
    assert step() == "jury"
    shared.put(project, "jury", {"code_version": "v1", "serious": 1, "round": 1})
    assert step() == "done"


def test_a_stranger_sees_the_product_before_the_first_ranking(project):
    prepare(project)
    shared.put(project, "task/1", {**TASK, "status": "done", "order": 1})
    shared.put(project, "check", {"code_version": "v1", "problems": [], "pictures": True})
    shared.put(project, "skipped", ["evidence", "test"])
    assert choose_step(shared.read_board(project), "v1") == "eyes"


def test_people_hear_about_the_upload_and_about_newer_proof(project):
    save(project, "brief", BRIEF)
    shared.put(project, "video", {"time": 100, "code_version": "v1"})
    shared.put(project, "evidence/1", {"claim": "5 parents used it", "proof": "a.md", "verified": True, "how": "", "time": 200})
    shared.put(project, "eyes", {"video": {"time": 150, "weaknesses": [{"problem": "The name comes too late.", "fix": "Say it first."}]}})
    text = " ".join(list_waiting(shared.read_board(project), "v1"))
    assert "Upload the video" in text and "5 parents used it" in text and "Say it first." in text
    shared.put(project, "video", {"time": 300, "code_version": "v1"})
    shared.put(project, "submission", {"must": {"video": "https://youtu.be/abc"}})
    text = " ".join(list_waiting(shared.read_board(project), "v1"))
    assert "Upload the video" not in text and "5 parents" not in text and "Say it first" not in text  # the new video may have both


def test_a_step_can_be_skipped_for_the_whole_team(project):
    prepare(project)
    shared.put(project, "task/1", {**TASK, "status": "done", "order": 1})
    shared.put(project, "check", {"code_version": "v1", "problems": []})
    shared.put(project, "skipped", ["evidence", "test"])
    assert choose_step(shared.read_board(project), "v1") == "rank"
    assert choose_step(shared.read_board(project), "v1", skip={"rank"}) == "video"


def test_steps_that_others_build_on_cannot_be_skipped(project):
    save(project, "brief", BRIEF)
    assert choose_step({}, "v", ["read"]) == "read"
    assert choose_step({**shared.read_board(project), "rivals": [], "winners": {}, "longlist": []}, "v", ["adopt", "idea", "nonsense"]) == "idea"


def test_a_problem_that_stays_cannot_stop_the_project(project):
    prepare(project, TASK)
    finish_task(project, list_open_tasks(shared.read_board(project))[0]["id"], "works")
    check = {"code_version": "v1", "problems": ["npm test failed: 3 seconds"], "tries": {"npm test failed": 2}}
    shared.put(project, "check", check)
    assert choose_step(shared.read_board(project), "v1") == "fix"
    shared.put(project, "check", {**check, "tries": {"npm test failed": 3}})
    assert choose_step(shared.read_board(project), "v1") == "test"
    assert "Still broken after several tries: npm test failed" in describe_status(shared.read_board(project), "v1")


def test_a_broken_main_path_is_found_while_tasks_are_still_open(project):
    def step():
        return choose_step(shared.read_board(project), "v1")

    prepare(project, {**TASK, "first": True}, {**TASK, "title": "later"})
    assert step() == "build"
    finish_task(project, list_open_tasks(shared.read_board(project))[0]["id"], "works")
    assert step() == "check"
    shared.put(project, "check", {"time": time.time(), "code_version": "v1", "problems": ["npm test failed"], "tries": {"npm test failed": 1}})
    assert step() == "fix"
    shared.put(project, "repairing", time.time() + 1)
    assert choose_step(shared.read_board(project), "v2") == "check"  # did the repair help?
    shared.put(project, "check", {"time": time.time() + 2, "code_version": "a teammate's", "problems": ["npm test failed"]})
    assert step() == "build"  # the problem is in their code, so they repair it


def test_one_agent_with_the_proof_or_the_video_does_not_stop_the_others(project):
    prepare(project, {**TASK, "title": "for agents"})
    shared.put(project, "rival_proof", {"strong": ["users"]})
    assert take_next(project, "me", "claude")[0] == "evidence"
    step, task, owner = take_next(project, "me", "codex")
    assert (step, task["title"], owner) == ("build", "for agents", "")


def test_what_only_a_person_can_do_never_blocks_the_agents(project):
    prepare(project, {**TASK, "title": "Put it online", "by_hand": True, "first": True}, {**TASK, "title": "for agents"})
    step, task, _ = take_next(project, "me", "claude")
    assert (step, task["title"]) == ("build", "for agents")
    assert "ONLY THE USER CAN DO THIS" in make_step_text(project, "claude") and "Put it online" in make_step_text(project, "claude")


def begin(share_of_time, **changes):
    """A brief of a hackathon with 100 hours, of which this share is over."""
    now = time.time()
    return {**BRIEF, "deadline": to_iso(now + (1 - share_of_time) * 100 * 3600), "started": now - share_of_time * 100 * 3600, **changes}


def test_the_video_comes_at_the_very_end(project):
    """Made earlier, it shows a product that changes afterwards. 100 hours: new features stop after 97, and the last call is after 98."""
    prepare(project, {**TASK, "kind": "fix"})
    now = {"code_version": "v1", "time": time.time()}
    for key, value in {"task/0": {**TASK, "status": "done", "order": 0, "time": now["time"]}, "check": {**now, "problems": []}}.items():
        shared.put(project, key, value)

    def see(share_of_time, **more):
        shared.put(project, "brief", check_brief(begin(share_of_time)))
        return choose_step({**shared.read_board(project), **more}, "v1")

    assert [see(share) for share in (0.3, 0.62, 0.95, 0.975)] == ["build"] * 4, "something is still open"
    assert see(0.985) == "video", "a repair that takes until the deadline must not cost us the video"
    assert see(0.985, video=now) == "submit" and see(0.985, video=now, submission=now, final=now) == "build"
    assert see(0.985, check={**now, "problems": ["npm test failed"]}) == "fix", "first it has to work"
    first = {key: {**task, "first": True} for key, task in shared.read_board(project).items() if key.startswith("task/")}
    assert see(0.985, **first) == "build", "without a main path there is nothing to show"


def test_nobody_makes_the_video_while_a_teammate_still_adds_proof(project):
    prepare(project)
    for key, value in {"task/0": {**TASK, "status": "done", "order": 0}, "check": {"code_version": "v1", "problems": []}, "rival_proof": {"strong": ["users"]}}.items():
        shared.put(project, key, value)
    for step in ("test", "rank", "eyes"):
        hackathon.skip_step(project, step)
    shared.put(project, "claim/evidence", "asha/claude")
    see = lambda: choose_free_step(shared.read_board(project), read_rows(project), "v1", "me")  # noqa: E731
    assert see() == ("video", "asha/claude")
    shared.put(project, "claim/evidence", "")
    shared.put(project, "proof_plan", {"seen": ["users"], "chosen": []})
    assert see() == ("video", "")


def test_the_form_gets_answers_that_fit(project):
    brief = {**BRIEF, "form_fields": ["Tagline (max 20 characters)", "Built with"]}
    (project / ".allnighter").mkdir(exist_ok=True)
    (project / ".allnighter" / "submission.md").write_text("answers")
    met = {"must": {"public repository": "https://github.com/a/b"}}
    for fields, problem in (({"Built with": "Python"}, "Missing: Tagline"), ({"Tagline (max 20 characters)": "x" * 21, "Built with": "Python"}, "at most 20 characters"), (["Python"], "Write \"fields\" as")):
        with pytest.raises(ValueError, match=problem):
            hackathon.check_submission(project, {**met, "fields": fields}, brief)
    assert hackathon.check_submission(project, {**met, "fields": {"Tagline (max 20 characters)": "Short", "Built with": "Python", "Story (up to 1,000 words)": "word " * 900}}, brief)
    with pytest.raises(ValueError, match="at most 1000 words"):
        hackathon.check_submission(project, {**met, "fields": {"Tagline (max 20 characters)": "Short", "Built with": "Python", "Story (up to 1,000 words)": "word " * 1001}}, brief)


def test_an_idea_that_nobody_tried_begins_with_trying_it(project):
    prepare(project)
    with pytest.raises(ValueError, match="Begin with OK"):
        save(project, "ideas", [{**PROPOSED, "tried": "No API key yet"}, {**PROPOSED, "name": "B"}])
    save(project, "ideas", [{**PROPOSED, "name": "A", "tried": "NOT YET: no API key"}, {**PROPOSED, "name": "B"}])
    shared.put(project, "idea", None)
    attack(project, A=60, B=50)
    choose_idea(project, "A", "me")
    first = find_waiting(shared.read_board(project), "v1")[0]["text"]
    assert first.startswith("Find out first if this works: menus as photos") and "NOT YET: no API key" in first and "Until: " in first
    assert choose_step(shared.read_board(project), "v1") == "plan", "and it's no plan"
    choose_idea(project, "B", "me", change=True)
    assert not any("Find out first" in item["text"] for item in find_waiting(shared.read_board(project), "v1"))


def test_a_task_that_somebody_dropped_does_not_come_back_as_done(project):
    prepare(project, TASK)
    task_id = next(name for name, task in read_tasks(shared.read_board(project)).items() if task["title"] == TASK["title"])
    shared.put(project, f"result/{task_id}", {"status": "dropped", "result": "A person didn't want it any more"})
    with pytest.raises(ValueError, match="dropped meanwhile: A person didn't want it"):
        finish_task(project, task_id, "it works")
    assert read_tasks(shared.read_board(project))[task_id]["status"] == "dropped"


def test_no_step_plans_to_spend_money(project):
    """A plan once asked a team of students to pay the people who help them."""
    prepare(project, TASK)
    assert "the team spends none, unless a person of the team says otherwise" in make_step_text(project, "claude")
    board = shared.read_board(project)
    assert "Nothing that costs the team money" in evidence_plan.make_plan_question(project, board)
    assert "would have to pay for" in explore.IDEA_QUESTION


def test_the_same_credits_are_asked_for_once(project):
    save(project, "brief", {**BRIEF, "sponsors": [{"tool": "Gemini API", "counts": "no", "credits": "$100"}], "people": [{"title": "Ask for the $100 Gemini API credit"}, {"title": "Register"}]})
    assert sorted(task["title"] for task in read_tasks(shared.read_board(project)).values()) == ["Get the credits for Gemini API: $100", "Open the form for our entry now, and copy its fields", "Register"]


def let_half_the_time_pass(project):
    """The product comes first, so the form waits for the second half."""
    now = time.time()
    assert not any("Open the form" in item["text"] for item in find_waiting(shared.read_board(project), "v1"))
    shared.put(project, "brief", {**shared.get(project, "brief"), "started": now - 30 * 86400, "deadline_time": now + 10 * 86400})


def test_the_most_urgent_thing_for_a_person_comes_first(project):
    """It was the 9th of 11, and each link led to a page where nobody could mark it as done."""
    save(project, "brief", {**BRIEF, "must": ["The entry is final once submitted"], "people": [{"title": "Sign the consent form", "until": "Fri"}, {"title": "Print the poster"}]})
    add_tasks(project, [{**TASK, "title": "Ask a friend", "by_hand": True}, {**TASK, "title": "Get the API key", "by_hand": True, "first": True, "until": "Wed 12:00"}])
    let_half_the_time_pass(project)
    waiting = find_waiting(shared.read_board(project), "v1")
    assert [item["text"].split(".")[0] for item in waiting] == ["Get the API key", "Sign the consent form", "Ask a friend", "Open the form for our entry now, and copy its fields", "Print the poster"]
    assert {item["page"] for item in waiting} == {"build"}
    assert "never press Submit yet. The rules say: The entry is final once submitted" in waiting[3]["text"]


def test_a_finished_task_stays_finished_when_someone_edits_it(project):
    prepare(project, TASK)
    task_id, old = next((key, value) for key, value in shared.list_values(shared.read_board(project), "task").items())
    finish_task(project, task_id, "works", "krish")
    shared.put(project, f"task/{task_id}", {**old, "person": "asha"})  # a teammate who hasn't heard of it yet
    assert read_tasks(shared.read_board(project))[task_id]["status"] == "done"
    with pytest.raises(ValueError, match="already done"):
        finish_task(project, task_id, "again")


def test_a_task_needs_a_real_result(project):
    prepare(project, TASK)
    with pytest.raises(ValueError, match="how you checked it"):
        finish_task(project, list_open_tasks(shared.read_board(project))[0]["id"], "  ")


def test_new_code_must_be_checked_again(project):
    prepare(project, TASK)
    finish_task(project, list_open_tasks(shared.read_board(project))[0]["id"], "works")
    shared.put(project, "check", {"code_version": "old", "problems": []})
    assert choose_step(shared.read_board(project), "new") == "check"


def test_improving_stops_when_the_score_no_longer_rises():
    assert not is_stuck({"history": [{"total": 50}, {"total": 60}, {"total": 60}]})
    assert is_stuck({"history": [{"total": 60}, {"total": 60.5}, {"total": 59}, {"total": 64}]}), "the same project gets scores that differ this much"
    assert not is_stuck({"history": [{"total": 60}, {"total": 60}, {"total": 59}, {"total": 67}]})


def test_the_main_path_comes_before_everything_else(project):
    prepare(project, {**TASK, "title": "later", "agent": "claude"}, {**TASK, "title": "main", "first": True, "agent": "codex"})
    assert [task["title"] for task in list_open_tasks(shared.read_board(project), "me", "claude")] == ["main"]


def test_agents_get_their_own_tasks_first_and_then_help_others(project):
    prepare(project, {**TASK, "title": "for codex", "agent": "codex"}, {**TASK, "title": "for claude", "agent": "claude"})
    assert take_next(project, "me", "claude")[1]["title"] == "for claude"
    assert take_next(project, "me", "codex")[1]["title"] == "for codex"
    step, task, owner = take_next(project, "me", "antigravity")
    assert (step, task) == ("build", None) and owner


def test_an_agent_that_stopped_can_be_replaced(project):
    prepare(project, TASK)
    take_next(project, "krish", "claude")
    assert take_next(project, "asha", "codex")[2] == "krish/claude"
    assert "next codex --take" in make_step_text(project, "codex")
    assert take_next(project, "asha", "codex", take_over=True)[1]["title"] == "Main path"


def test_a_claim_stays_while_its_agent_works(project):
    shared.put(project, "claim/idea", "me/claude")
    shared.renew(project, "me/claude", after=60, lasts=WORK_LASTS)
    first = shared.read_rows(project)["claim/idea"]["time"]
    time.sleep(0.02)
    shared.renew(project, "me/codex", after=0, lasts=WORK_LASTS)  # somebody else's claim
    assert shared.read_rows(project)["claim/idea"]["time"] == first
    shared.renew(project, "me/claude", after=0, lasts=WORK_LASTS)
    assert shared.read_rows(project)["claim/idea"]["time"] > first


def test_a_freeze_leaves_only_fixes_and_the_main_path(project):
    prepare(project, TASK, {**TASK, "title": "bug", "kind": "fix"}, {**TASK, "title": "5 parents", "kind": "evidence"})
    brief = shared.get(project, "brief")
    shared.put(project, "brief", {**brief, "started": time.time() - 99 * HOUR, "deadline_time": time.time() + HOUR})
    assert [task["title"] for task in list_open_tasks(shared.read_board(project))] == ["bug"]
    save(project, "tasks", [{**TASK, "title": "main", "first": True}])
    assert [task["title"] for task in list_open_tasks(shared.read_board(project))] == ["main"]


def test_a_step_holds_only_what_the_agent_needs(project):
    prepare(project, {**TASK, "first": True})
    text = make_step_text(project, "claude")
    assert "STEP: Do this one task." in text and "Main path" in text and "Judges will see this interface" in text
    assert "STEP: Read the hackathon." not in text
    assert "Files that exist now: app.py" in text and '"ai_role"' not in text
    assert len(text) < 5000  # about 1,250 tokens
    assert "is doing the step 'build' right now" in make_step_text(project, "codex")


def test_reading_the_rules_early_does_not_eat_the_building_time(project):
    begins = time.time() + 10 * 24 * HOUR
    brief = check_brief({**BRIEF, "begins": to_iso(begins), "deadline": to_iso(begins + 24 * HOUR)})
    assert get_phase(brief, begins + HOUR) == "build" and get_phase(brief, begins + 22 * HOUR) == "finish"
    assert get_phase(brief) == "build"
    with pytest.raises(ValueError, match="after its deadline"):
        check_brief({**BRIEF, "begins": "2099-03-01"})
    with pytest.raises(ValueError, match="Write the start"):
        check_brief({**BRIEF, "begins": "next Friday"})


def to_iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def test_people_hear_from_the_start_what_only_they_can_do(project):
    brief = {**BRIEF, "people": [{"title": "Everyone registers", "until": "Sat 30 Jan, 18:00"}]}
    save(project, "brief", brief)
    save(project, "brief", brief)  # a corrected brief adds nothing twice
    let_half_the_time_pass(project)
    waiting = list_waiting(shared.read_board(project), "v1")
    assert len(waiting) == 2 and waiting[0].startswith("Everyone registers") and "Until: Sat 30 Jan" in waiting[0] and "never press Submit yet" in waiting[1]
    prepare(project)
    assert choose_step(shared.read_board(project), "v1") == "plan"  # these are no plan


def test_rules_that_can_disqualify_reach_every_agent(project):
    save(project, "brief", {**BRIEF, "old_code": "Only new code", "ai_use": "Name every AI tool"})
    note = make_board_note(project, "claude")
    assert "Only new code" in note and "Name every AI tool" in note


def test_others_work_beside_the_main_path_if_they_have_files_of_their_own(project):
    prepare(project, {**TASK, "first": True, "files": ["src/app"]}, {**TASK, "title": "api", "files": ["src"]}, {**TASK, "title": "sample data", "files": ["data/"]}, {**TASK, "title": "unclear"})
    assert take_next(project, "krish", "claude")[1]["title"] == "Main path"
    assert take_next(project, "asha", "codex")[1]["title"] == "sample data"
    assert "Somebody else is building the main path" in make_step_text(project, "antigravity") or take_next(project, "me", "antigravity")[2]
    assert take_next(project, "ravi", "claude")[1:] == (None, "krish/claude")


@pytest.mark.parametrize("some, others, expected", [
    (["src/app.py"], ["src/"], True), (["src"], ["src/api"], True), (["src"], ["srv"], False), (["docs/a.md"], ["docs/b.md"], False), (["."], ["x"], True),
    (["web\\app.js"], ["./web"], True),
])
def test_files_that_two_tasks_would_share(some, others, expected):
    assert share_files(some, others) is expected


def test_finished_work_must_be_committed(project):
    run_git(project, "init", "-q")
    run_git(project, "add", "app.py")
    run_git(project, "-c", "user.name=A", "-c", "user.email=a@example.com", "commit", "-qm", "start")
    prepare(project, {**TASK, "files": ["app.py"]})
    task_id = list_work(project)[0]["order"] and next(key for key, task in read_tasks(shared.read_board(project)).items() if task["kind"] != "submit")
    (project / "app.py").write_text("x = 2\n")
    with pytest.raises(ValueError, match="app.py isn't committed"):
        finish_task(project, task_id, "works")
    run_git(project, "-c", "user.name=A", "-c", "user.email=a@example.com", "commit", "-qam", "done")
    finish_task(project, task_id, "works")


def test_another_idea_starts_its_own_plan_and_keeps_the_old_work(project):
    save(project, "brief", BRIEF)
    save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other"}])
    prepare(project, TASK, {**TASK, "title": "finished"})
    done = next(key for key, task in read_tasks(shared.read_board(project)).items() if task["title"] == "finished")
    finish_task(project, done, "works")
    shared.put(project, "video", {"file": "a.mp4"})
    shared.put(project, "evidence/1", {"claim": "5 parents", "proof": "a.md", "verified": True, "how": "asha read it", "time": 1})
    assert "already building" in choose_idea(project, "SafePlate", "me")
    with pytest.raises(ValueError, match="--change"):
        choose_idea(project, "Other", "me")
    with pytest.raises(ValueError, match="No agent has attacked Other yet"):
        choose_idea(project, "Other", "me", change=True)
    attack(project, Other=60)
    choose_idea(project, "Other", "me", change=True)
    board = shared.read_board(project)
    assert board["idea"]["name"] == "Other" and "video" not in board and board["old/SafePlate/video"] == {"file": "a.mp4"}
    assert sorted(task["status"] for task in list_work(project)) == ["done", "dropped"]
    assert not board["evidence/1"]["verified"] and board["evidence/1"]["attached"]  # a person says if it still counts
    assert choose_step(board, "v1") == "plan"


def test_a_skipped_step_can_come_back(project):
    prepare(project)
    skip_step(project, "video")
    assert "video" in list_skipped(shared.read_board(project))
    skip_step(project, "video", undo=True)
    assert list_skipped(shared.read_board(project)) == []
    assert list_skipped({"brief": {"video_seconds": 0}}) == ["video"]  # a live contest


def test_rivals_are_looked_at_again_later(project):
    prepare(project)
    brief = {**shared.get(project, "brief"), "started": time.time(), "deadline_time": time.time() + 50 * HOUR}
    assert not is_old(brief, time.time() - 4 * HOUR) and is_old(brief, time.time() - 6 * HOUR)


# ---------- What agents hear ----------

def test_a_decision_reaches_every_agent_once(project):
    save(project, "brief", BRIEF)
    add_note(project, "The API lives at /api")
    message = {"session_id": "s1", "prompt": "hello"}
    first = read_note(run_hook(project, "codex", "UserPromptSubmit", message))
    assert "The API lives at /api" in first and "next codex" in first
    assert read_note(run_hook(project, "codex", "UserPromptSubmit", {**message, "prompt": "again"})) == ""
    add_note(project, "Use Postgres")
    assert "Use Postgres" in read_note(run_hook(project, "codex", "UserPromptSubmit", {**message, "prompt": "more"}))


def test_a_project_without_a_hackathon_hears_nothing_new(project):
    assert make_board_note(project, "claude") == ""


# ---------- Three laptops, one project ----------

def test_a_clock_that_runs_ahead_cannot_win_twice(project, monkeypatch):
    run_git(project, "init", "-q")
    row = {"key": "idea", "value": "theirs", "person": "me", "time": time.time() + HOUR}
    commit = make_commit(project, "asha", EMPTY_FOLDER, "Allnighter board\n\n" + json.dumps([row]))
    run_git(project, "update-ref", "refs/allnighter-team-board/asha/12345678", commit)
    shared.receive_board(project, "krish")
    assert shared.get(project, "idea") == "theirs"
    time.sleep(0.02)  # Windows' clock moves in steps
    shared.put(project, "idea", "ours")
    shared.receive_board(project, "krish")
    assert shared.get(project, "idea") == "ours"


@pytest.mark.parametrize("moves", [0, -5])
def test_the_last_value_counts_although_the_clock_stands_still_or_goes_back(project, monkeypatch, moves):
    """Windows' clock moves in steps of up to 16 ms, and is corrected now and then. A step that was given back in the same moment stayed taken."""
    start = time.time()
    monkeypatch.setattr(time, "time", lambda: start)
    shared.claim(project, "claim/rank", "krish/claude", 60)
    shared.add_number(project, "usage/krish/claude", 5)
    monkeypatch.setattr(time, "time", lambda: start + moves)
    shared.put(project, "claim/rank", "")
    shared.add_number(project, "usage/krish/claude", 7)
    assert (shared.get(project, "claim/rank"), shared.get(project, "usage/krish/claude")) == ("", 12)
    assert shared.has_new_values(project, start), "the team hears about the later value"


def put_on_github(project, place, rows):
    commit = make_commit(project, "asha", EMPTY_FOLDER, "Allnighter board\n\n" + json.dumps(rows))
    run_git(project, "update-ref", f"refs/allnighter-team-board/{place}", commit)


def test_a_lost_database_comes_back_from_github(project):
    run_git(project, "init", "-q")
    put_on_github(project, shared.my_place(project, "krish"), [{"key": "idea", "value": "ours", "person": "me", "time": 5.0}])
    shared.receive_board(project, "krish")
    assert shared.read_rows(project)["idea"]["person"] == shared.ME and shared.get(project, "idea") == "ours"
    put_on_github(project, shared.my_place(project, "krish"), [{"key": "idea", "value": "old", "person": "me", "time": time.time()}])
    shared.receive_board(project, "krish")
    assert shared.get(project, "idea") == "ours"  # from then on, our own database knows best


def test_a_damaged_database_does_not_stop_the_work(project):
    shared.put(project, "a", 1)
    (project / ".allnighter" / "allnighter.db").write_bytes(b"this is no database" * 500)
    assert shared.read_board(project) == {}
    shared.put(project, "a", 2)
    assert shared.get(project, "a") == 2 and len(list((project / ".allnighter").glob("damaged-*.db"))) == 1


def test_a_result_for_other_code_does_not_replace_ours(project):
    """Otherwise two laptops with different code would check for ever."""
    run_git(project, "init", "-q")
    version = shared.get_code_version(project)
    shared.put(project, "check", {"code_version": version, "problems": []})
    theirs = {"code_version": "other", "problems": ["broken"]}
    put_on_github(project, "asha/12345678", [{"key": key, "value": theirs, "person": "me", "time": time.time() + 1} for key in ("check", "final")])
    shared.receive_board(project, "krish")
    assert shared.get(project, "check")["code_version"] == version and shared.get(project, "final") == theirs


def test_an_agent_hears_which_code_of_its_team_is_missing(project):
    def commit(text):
        (project / "app.py").write_text(text)
        run_git(project, "add", "app.py")
        run_git(project, "-c", "user.name=A", "-c", "user.email=a@example.com", "commit", "-qm", text)
        return run_git(project, "rev-parse", "HEAD").strip()

    run_git(project, "init", "-q")
    first, second = commit("one"), commit("two")
    task = {"title": "Login", "status": "done", "by": "asha", "commit": second}
    assert describe_missing_work(project, {"task/1": task}, "krish") == ""  # we have it already
    run_git(project, "reset", "-q", "--hard", first)
    assert f"git merge {second[:12]}" in describe_missing_work(project, {"task/1": task}, "krish")
    assert describe_missing_work(project, {"task/1": task}, "asha") == ""  # her own work
    assert "hasn't arrived" in describe_missing_work(project, {"task/1": {**task, "commit": "a" * 40}}, "krish")


@pytest.mark.parametrize("winners", [
    {"projects": ["a"], "lessons": ["b"]},  # each winner needs its own fields
    {"projects": [{"name": "a"}], "lessons": "One sentence"},
    {"projects": [{"name": "a"}], "lessons": ["b"], "open": "One sentence"},
])
def test_winners_are_saved_as_lists_so_that_the_app_can_show_them(project, winners):
    with pytest.raises(ValueError, match="must be a list"):
        save(project, "winners", winners)
