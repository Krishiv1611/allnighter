import pytest

from allnighter import tasks
from allnighter.notes import find_news
from allnighter.storage import read_events
from allnighter.tasks import CONTINUE_PROMPT, find_choices, find_tasks, get_task, make_continue_prompt
from tests.helpers import record


def goals(found):
    return [task["goal"] for task in found]


def test_a_quick_question_never_replaces_a_task(tmp_path):
    record(tmp_path, "prompt", "Add login", session="a")
    record(tmp_path, "edit", "login.py", session="a")
    record(tmp_path, "prompt", "What does enumerate do?", session="b")

    assert goals(find_choices(read_events(tmp_path))) == ["Add login"]


def test_going_back_to_a_task_makes_it_the_newest(tmp_path):
    record(tmp_path, "prompt", "Add login", session="a")
    record(tmp_path, "edit", "login.py", session="a")
    record(tmp_path, "prompt", "Fix the footer", session="b")
    record(tmp_path, "edit", "footer.py", session="b")
    record(tmp_path, "edit", "login.py", session="a")

    assert goals(find_choices(read_events(tmp_path))) == ["Add login", "Fix the footer"]


def test_a_question_is_used_if_there_is_nothing_else(tmp_path):
    record(tmp_path, "prompt", "What does enumerate do?")
    assert goals(find_choices(read_events(tmp_path))) == ["What does enumerate do?"]


def test_old_tasks_are_not_offered_next_to_a_recent_one(tmp_path, monkeypatch):
    record(tmp_path, "prompt", "Old work", session="a")
    record(tmp_path, "edit", "old.py", session="a")
    now = tasks.time.time()
    monkeypatch.setattr("allnighter.storage.time.time", lambda: now + 2 * tasks.ONE_DAY)
    record(tmp_path, "prompt", "New work", session="b")
    record(tmp_path, "edit", "new.py", session="b")

    assert goals(find_choices(read_events(tmp_path))) == ["New work"]


@pytest.mark.parametrize("kind, text", [
    ("joined", "{id}"),
    ("command", "allnighter continue codex --no-open --task {id}"),
    ("prompt", make_continue_prompt(0, "builder").replace("task 0", "task {id}")),
])
def test_ways_a_session_joins_a_task(tmp_path, kind, text):
    first = record(tmp_path, "prompt", "Add login", session="a")
    record(tmp_path, "edit", "login.py", session="a")
    record(tmp_path, "prompt", "Fix the footer", session="b")
    record(tmp_path, "edit", "footer.py", session="b")
    record(tmp_path, kind, text.format(id=first), session="c", agent="codex")
    record(tmp_path, "edit", "login.py", session="c", agent="codex")

    task = get_task(read_events(tmp_path), first)
    assert {event["session_id"] for event in task["events"]} == {"a", "c"}
    assert len(find_tasks(read_events(tmp_path))) == 2


def test_joining_a_session_that_itself_joined_another_task(tmp_path):
    first = record(tmp_path, "prompt", "Add login", session="a")
    second = record(tmp_path, "prompt", "Finish the login", session="b")
    record(tmp_path, "joined", str(second), session="c")
    record(tmp_path, "joined", str(first), session="b")
    assert [task["id"] for task in find_tasks(read_events(tmp_path))] == [first]


def test_two_tasks_that_point_at_each_other_do_not_hang(tmp_path):
    first = record(tmp_path, "prompt", "Add login", session="a")
    second = record(tmp_path, "prompt", "Add billing", session="b")
    record(tmp_path, "joined", str(second), session="a")
    record(tmp_path, "joined", str(first), session="b")
    assert [task["id"] for task in find_tasks(read_events(tmp_path))] == [first]


def test_records_from_older_versions_still_join(tmp_path):
    record(tmp_path, "prompt", "Add login", session="a")
    record(tmp_path, "prompt", CONTINUE_PROMPT, session="b")
    assert len(find_tasks(read_events(tmp_path))) == 1


def test_an_unknown_task_is_explained(tmp_path):
    record(tmp_path, "prompt", "Add login")
    with pytest.raises(ValueError, match="no task 99"):
        get_task(read_events(tmp_path), 99)


def do_step(project, name, *events, session="a"):
    record(project, "prompt", f"{tasks.RUN_PROMPT}: allnighter next claude\nNobody is watching.\n{tasks.NAMES_STEP}{name}", session=session)
    for kind, text in events:
        record(project, kind, text, session=session)


def test_a_step_of_the_loop_is_known_by_its_name(tmp_path):
    do_step(tmp_path, "Save two allergies", ("edit", "app.py"))
    assert goals(find_tasks(read_events(tmp_path))) == ["Save two allergies"]


@pytest.mark.parametrize("ending", [("edit", "app.py"), ("command", "pytest"), ("stopped", "its usage limit")])
def test_a_step_that_was_cut_off_is_told_as_news(tmp_path, ending):
    do_step(tmp_path, "Save two allergies", ("edit", "app.py"), ending)
    assert goals(find_news("b", {"id": 0, "time": 0}, read_events(tmp_path))) == ["Save two allergies"]


def test_a_steps_name_is_safe_in_a_command_line():
    assert tasks.name_step("build", {"title": 'Say "hi" & run\n%PATH% | more'}) == "Say hi run PATH more"
    assert tasks.name_step("build", {"title": "एलर्जी की चेतावनी, for 2 kids' menus"}) == "एलर्जी की चेतावनी, for 2 kids' menus"


def test_what_a_person_adds_to_an_ended_step_is_news(tmp_path):
    do_step(tmp_path, "Save two allergies", ("edit", "app.py"), ("claim", "It works."), ("prompt", "Make the header smaller"), ("claim", "Done."))
    assert goals(find_news("b", {"id": 0, "time": 0}, read_events(tmp_path))) == ["Save two allergies"]


def test_a_step_that_ended_by_itself_is_not_told_as_news(tmp_path):
    do_step(tmp_path, "Save two allergies", ("edit", "app.py"), ("claim", "It works."))  # the board knows its result
    record(tmp_path, "prompt", "Add login", session="c")
    record(tmp_path, "edit", "login.py", session="c")
    assert goals(find_news("b", {"id": 0, "time": 0}, read_events(tmp_path))) == ["Add login"]
