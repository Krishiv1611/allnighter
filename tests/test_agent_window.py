"""Open an agent in a window of its own, from the page."""
import pytest

from allnighter import agent_window
from allnighter.board import put, read_board
from allnighter.settings import set_role
from allnighter.storage import read_events
from allnighter.tasks import NAMES_STEP, RUN_PROMPT, find_tasks
from allnighter.team_sync import save_for_team
from tests.helpers import record, run_git
from tests.test_hackathon import TASK, prepare
from tests.test_plan_page import only_claude_is_installed, open_app, press, project, worker  # noqa: F401 (fixtures)
from tests.test_team import add_login, api, both_in_team, join, no_background  # noqa: F401 (fixtures)


@pytest.fixture
def windows(monkeypatch):
    """What would have opened, as (command, folder)."""
    opened = []
    monkeypatch.setattr(agent_window, "open_window", lambda command, folder: opened.append((command, folder)))
    monkeypatch.setattr(agent_window.shutil, "which", lambda program: program)
    return opened


def test_an_agent_opens_in_the_project(project, windows):  # noqa: F811
    press(open_app(project), "open", agent="claude")
    assert windows == [(["claude"], project)]
    press(open_app(project), "open", agent="codex", expect=400)  # it isn't on this laptop


def test_a_reviewer_opens_without_its_edit_tools(project, windows):  # noqa: F811
    set_role(project, "claude", "reviewer")
    press(open_app(project), "open", agent="claude")
    assert windows[0][0] == ["claude", "--disallowedTools=Edit,Write,NotebookEdit"]


def test_a_person_can_do_a_step_together_with_an_agent(project, windows):  # noqa: F811
    prepare(project, TASK)
    press(open_app(project), "open", agent="claude", together=True)
    [(command, folder)] = windows
    assert "next claude" in command[-1] and "\n" not in command[-1] and folder == project
    assert [value for key, value in read_board(project).items() if key.startswith("claim/")] == ["me/claude"]  # nobody else begins it
    record(project, "prompt", command[-1])
    assert find_tasks(read_events(project))[0]["goal"] == TASK["title"]  # and not our instructions


def test_work_that_stopped_goes_on_in_a_folder_of_its_own(both_in_team, repositories, windows, monkeypatch):  # noqa: F811
    """In the same folder, it would stay on another branch, and so would everything that the agents build afterwards."""
    krish, asha = both_in_team
    task = add_login(krish)
    save_for_team(krish)
    before = run_git(asha, "status", "--branch", "--porcelain")
    app = open_app(asha)
    press(app, "open", agent="codex", person="krish", continue_task=task, expect=400)  # it isn't on this laptop, so nobody claims anything
    press(app, "open", agent="claude", person="krish", continue_task=task)
    [(command, folder)] = windows
    assert folder.name == f"asha-krish-{task}" and (folder / "app.py").read_text() == "def login():\n    return 'half'\n"
    assert run_git(asha, "status", "--branch", "--porcelain") == before
    number = find_tasks(read_events(folder))[0]["id"]
    assert f"This is Allnighter task {number}." in command[-1] and "\n" not in command[-1]
    said = (folder / ".allnighter" / "handoff.md").read_text(encoding="utf-8")
    assert "git push origin HEAD:main" in said and "Don't edit it from this session" not in said
    assert "Add email login" in said

    join(krish, repositories, "ravi")  # a third person is too late
    press(open_app(krish), "open", agent="claude", person="krish", continue_task=task, expect=400)
    assert len(windows) == 1


def test_a_step_that_somebody_else_is_doing_is_not_started_twice(project, windows):  # noqa: F811
    prepare(project, TASK)
    app = open_app(project)
    press(app, "open", agent="claude", together=True)
    for key, value in read_board(project).items():
        if key.startswith("claim/"):
            put(project, key, "asha/codex")
    press(app, "open", agent="claude", together=True, expect=400)
    assert len(windows) == 1


@pytest.mark.parametrize("agent, options", [("claude", ["claude", "--resume", "abc-1"]), ("codex", ["codex", "resume", "abc-1"]), ("antigravity", ["agy", "--conversation", "abc-1"])])
def test_a_conversation_opens_again(project, windows, agent, options):  # noqa: F811
    task = record(project, "prompt", "Add login", session="abc-1", agent=agent)
    record(project, "received", "from a friend", session="received-1", agent="claude")
    record(project, "prompt", "Something else", session="abc-2")
    press(open_app(project), "open", task=task)
    assert windows == [(options, project)]


def test_a_strange_conversation_id_is_refused(project, windows):  # noqa: F811
    task = record(project, "prompt", "Add login", session='x" & calc')
    press(open_app(project), "open", task=task, expect=400)
    assert windows == []


def test_the_step_that_just_ended_opens_again(project, windows, worker):  # noqa: F811
    record(project, "prompt", f"{RUN_PROMPT}: allnighter next claude\n{NAMES_STEP}old", session="old")
    began = read_events(project)[-1]["time"] + 0.001
    app = open_app(project, worker)
    worker.job = {"name": "step", "started": began, "ended": None, "result": ""}
    press(app, "open", last_step=True, expect=400)  # it still works
    worker.job["ended"] = began + 5
    assert "before its conversation began" in press(app, "open", last_step=True, expect=400)["detail"]
    record(project, "prompt", f"{RUN_PROMPT}: allnighter next claude\n{NAMES_STEP}new", session="new")
    record(project, "prompt", "Add login", session="mine")
    press(app, "open", last_step=True)
    assert windows == [(["claude", "--resume", "new"], project)]


def test_only_a_free_question_is_possible_while_an_agent_works(project, windows, worker):  # noqa: F811
    prepare(project, TASK)
    task = record(project, "prompt", "Add login")
    app = open_app(project, worker)
    worker.job = {"name": "step", "started": 1, "ended": None, "result": ""}
    press(app, "open", task=task, expect=400)
    press(app, "open", agent="claude", together=True, expect=400)
    press(app, "open", agent="claude")
    assert len(windows) == 1
