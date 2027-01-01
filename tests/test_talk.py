"""A person talks to an agent at any step."""
import json
import time
from pathlib import Path

import pytest

from allnighter import autopilot, talk
from allnighter.board import get, put, read_board
from allnighter.cli import main
from allnighter.hackathon import edit_task, finish_task, list_open_tasks, read_tasks, save
from allnighter.hook import handle
from allnighter.notes import take_told
from allnighter.tasks import NAMES_STEP, RUN_PROMPT, find_tasks, get_requests
from allnighter.storage import read_events
from tests.helpers import run_git
from tests.test_evidence_and_checks import project  # noqa: F401
from tests.test_hackathon import TASK, prepare
from tests.test_plan_page import FakeWorker, open_app, press


@pytest.fixture(autouse=True)
def agents(monkeypatch):
    """Two agents. Set seen["does"] to what one of them does."""
    seen = {"prompts": [], "does": lambda agent, prompt: {"tokens": 7, "answer": "I look at it. ANSWER: It's in the plan.", "failed": False, "out_of_usage": False}}

    def run_prompt(project, agent, prompt, step, should_stop, steps=None, can_change=True):
        seen["prompts"].append((agent, prompt))
        return seen["does"](agent, prompt)

    monkeypatch.setattr(talk, "run_prompt", run_prompt)
    monkeypatch.setattr(talk, "list_agents", lambda project: ["claude", "codex"])
    monkeypatch.setattr(talk, "push_work", lambda *_: "")
    return seen


def test_an_agent_answers_and_knows_what_was_said_before(project, agents):
    prepare(project, TASK)
    first = talk.say(project, "Add an export", "build", "codex")
    assert talk.answer(project, first) == "It's in the plan."
    assert agents["prompts"][0][0] == "codex" and f"talk --show {first}" in agents["prompts"][0][1]
    text = talk.make_talk_text(project, talk.say(project, "And as PDF?", "build"))
    assert "- They: Add an export\n  Codex: It's in the plan." in text and text.endswith("written on the page Tasks\nAnd as PDF?")
    assert "Main path" in text and get(project, "usage/me/codex") == 7


def test_only_one_agent_at_a_time_may_change_the_project(project):
    prepare(project, TASK)
    alone, beside, late = (talk.say(project, text) for text in ("one", "two", "three"))
    talk.answer(project, alone)
    assert "do what they want now" in talk.make_talk_text(project, alone)
    with autopilot.only_one(project):
        talk.answer(project, beside)
    assert "Another agent changes the project right now" in talk.make_talk_text(project, beside)
    put(project, f"claim/{list_open_tasks(read_board(project))[0]['id']}", "me/claude")
    talk.answer(project, late)
    assert "Claude Code does the step 'build': Main path, and changes the project right now" in talk.make_talk_text(project, late)


def test_another_agent_answers_if_the_chosen_one_has_no_usage_left(project, agents):
    agents["does"] = lambda agent, prompt: {"tokens": 1, "answer": "limit reached" if agent == "claude" else "ANSWER: Done.", "failed": agent == "claude", "out_of_usage": True}
    message = talk.say(project, "hello", agent="claude")
    assert talk.answer(project, message) == "Done."
    assert talk.describe_talk(project, {})[0]["agent"] == "codex"


def test_an_answer_that_failed_says_what_to_do_now(project, agents):
    """The chat showed only the last lines that a program printed, such as the end of a Python error."""
    agents["does"] = lambda agent, prompt: {"tokens": 1, "answer": "Traceback (most recent call last): " + "x" * 400 + " KeyError: 'usage'", "failed": True, "out_of_usage": False}
    message = talk.say(project, "Why did we lose points?", agent="claude")
    talk.answer(project, message)
    shown = talk.describe_talk(project, {})[0]
    assert shown["state"] == "failed" and "didn't finish. Send it again, or choose another agent." in shown["answer"]
    assert shown["answer"].endswith("KeyError: 'usage'") and len(shown["answer"]) < 450


def test_the_working_agent_hears_what_a_person_says_and_only_once(project):
    def act(session, event="PostToolUse", **data):
        said = handle("claude", event, json.dumps({"session_id": session, "cwd": str(project), "tool_name": "Read", "tool_input": {}, **data}))
        return json.loads(said)["hookSpecificOutput"]["additionalContext"] if said else ""

    act("step", "UserPromptSubmit", prompt=f"{RUN_PROMPT}: allnighter next claude\n{NAMES_STEP}Main path")
    act("own", "UserPromptSubmit", prompt="Explain this file")
    assert act("step") == ""
    talk.tell(project, "Use blue, not green")
    assert act("own") == "", "a conversation of the person's own is about something else"
    heard = act("step")
    assert "Use blue, not green" in heard and "allnighter task new" in heard
    assert act("step") == ""


def test_an_agent_without_hooks_hears_it_with_its_next_command(project, monkeypatch, capsys):
    prepare(project, TASK)
    monkeypatch.chdir(project)
    monkeypatch.setattr("allnighter.hack_commands.list_installed_agents", lambda: ["codex"])
    talk.tell(project, "Use blue, not green")
    main(["next", "codex"])
    assert "Use blue, not green" in capsys.readouterr().out and not list(talk.told_folder(project).iterdir())
    task = list_open_tasks(read_board(project))[0]["id"]
    talk.tell(project, "Use red, not blue")
    main(["done", task, "works"])
    said = capsys.readouterr()
    assert "Use red, not blue" in said.out + said.err and get(project, f"result/{task}") is None, "first it does what the person wants"
    main(["done", task, "works"])
    assert get(project, f"result/{task}")["status"] == "done"


def test_a_task_is_not_done_before_its_work_is_committed(project, monkeypatch, capsys):
    prepare(project, TASK)
    monkeypatch.chdir(project)
    task = list_open_tasks(read_board(project))[0]["id"]
    run_git(project, "init", "-q")
    (project / "new.py").write_text("x = 1")
    main(["done", task, "works"])
    said = capsys.readouterr()
    assert "aren't committed" in said.out + said.err and get(project, f"result/{task}") is None
    main(["done", task, "works"])
    assert get(project, f"result/{task}")["status"] == "done", "the changes can belong to somebody else"


def test_an_agent_that_answers_beside_a_step_cannot_edit_the_code(project):
    def try_to_edit(message, name):
        said = handle("claude", "PreToolUse", json.dumps({"session_id": message, "cwd": str(project), "tool_name": "Edit", "tool_input": {"file_path": str(project / name)}}))
        return "deny" not in said

    for is_busy in (True, False):
        message = talk.say(project, "Use blue")
        talk.answer(project, message, is_busy)
        handle("claude", "UserPromptSubmit", json.dumps({"session_id": message, "cwd": str(project), "prompt": talk.PROMPT.format(command="allnighter", message=message, text="Use blue")}))
        assert try_to_edit(message, "app.py") is not is_busy
        assert try_to_edit(message, ".allnighter/video/story.json")
    assert get_requests(find_tasks(read_events(project))[0]["events"]) == ["Use blue"], "others see the wish and not our instructions"


def test_a_wish_becomes_a_task_and_a_plan_can_change(project):
    prepare(project, {**TASK, "first": False})
    said = edit_task(project, "new", title="Export as CSV", done_when="A file opens in Excel", is_next=True)
    task = list_open_tasks(read_board(project))[0]
    assert task["title"] == "Export as CSV" and task["added"] and task["kind"] == "feature" and task["id"] in said
    edit_task(project, task["id"], title="Export as PDF", kind="fix")
    assert read_tasks(read_board(project))[task["id"]] | {"title": "Export as PDF", "kind": "fix", "done_when": "A file opens in Excel"} == read_tasks(read_board(project))[task["id"]]
    edit_task(project, task["id"], drop=True)
    assert task["id"] not in {open_task["id"] for open_task in list_open_tasks(read_board(project))}
    for task_id, words in ((task["id"], "is dropped already"), ("nothing", "no task nothing")):
        with pytest.raises(ValueError, match=words):
            edit_task(project, task_id, title="x")
    with pytest.raises(ValueError, match="done_when"):
        edit_task(project, "new", title="Something")


def test_the_page_sends_messages_and_shows_answers(project, monkeypatch):
    started = []
    monkeypatch.setattr(FakeWorker, "start", lambda self, name, commands: started.append((self, commands)) or setattr(self, "job", {"ended": None, "result": "", "started": time.time(), "name": name}))
    monkeypatch.setattr("allnighter.plan_page.Worker", FakeWorker)
    monkeypatch.setattr("allnighter.plan_page.describe_models", dict)
    step = FakeWorker(project)
    app = open_app(project, step)
    press(app, "talk", text="Make the opening shorter", page="video", agent="claude")
    step.job = {"ended": None, "result": "", "started": time.time(), "name": "loop"}
    press(app, "talk", text="And louder", page="video")
    first, second = (commands[0][2] for _, commands in started)
    assert [commands[0][3:] for _, commands in started] == [[], ["--busy"]], "beside a step, it changes only the plan"
    assert "Write something" in press(app, "talk", 400, text=" ")["detail"]
    step.log.write_text("")
    started[0][0].log.parent.mkdir()
    for worker, _ in started:
        worker.log.write_text("  > allnighter show video\n")
    shown = app.get("/api/plan").json()["talk"]
    assert [(message["text"], message["state"], message["doing"]) for message in shown] == [("Make the opening shorter", "working", "Reads the plan"), ("And louder", "working", "Reads the plan")]
    talk.answer(project, first)
    step.job["ended"] = time.time()
    assert "in the chat" in press(app, "start", 400, what="check")["detail"], "it changes the project, so a step waits"
    started[0][0].job["ended"] = time.time()
    press(app, "start", what="check")
    press(app, "talk/stop", id=second)
    started[1][0].job["ended"] = time.time()
    shown = app.get("/api/plan").json()["talk"]
    assert [(message["state"], message["answer"]) for message in shown] == [("answered", "It's in the plan."), ("failed", "You stopped it.")]
    for number in range(3):
        started[0][0].job["ended"] = started[0][0].job["ended"] or time.time()
        press(app, "talk", text=f"more {number}")
    assert "Wait for one of them" in press(app, "talk", 400, text="too much")["detail"]


def test_a_done_task_is_not_changed(project):
    prepare(project, TASK)
    task = list_open_tasks(read_board(project))[0]["id"]
    finish_task(project, task, "works")
    with pytest.raises(ValueError, match="done already"):
        edit_task(project, task, title="x")


def test_two_agents_that_look_at_the_same_moment_do_not_both_hear_it(project, monkeypatch):
    """Otherwise both of them build what the person asked for."""
    talk.tell(project, "Add an export")
    unlink = Path.unlink

    def be_too_late(path, *arguments, **options):
        if path.suffix == ".txt":
            unlink(path)  # another agent took it after we had read it
            raise FileNotFoundError(path)
        return unlink(path, *arguments, **options)

    monkeypatch.setattr(Path, "unlink", be_too_late)
    assert take_told(project) == ""


def test_nobody_reads_half_a_message(project, monkeypatch):
    """An agent looks after each action, also in the moment between making the file and writing into it. Then the words were lost."""
    seen, write_text = [], Path.write_text

    def look_meanwhile(path, *arguments, **options):
        path.touch()
        seen.append(take_told(project))
        return write_text(path, *arguments, **options)

    monkeypatch.setattr(Path, "write_text", look_meanwhile)
    talk.tell(project, "Use blue")
    assert seen == [""] and "Use blue" in take_told(project)


def test_an_answer_that_was_stopped_does_not_look_like_work_later(project):
    """After Allnighter was closed and opened again, the page said for 50 minutes that an agent is on it."""
    message = talk.say(project, "Add an export")
    talk.stop_answer(project, message)
    assert [(item["state"], item["answer"]) for item in talk.describe_talk(project, {})] == [("failed", "You stopped it.")]
    answered = talk.say(project, "Why?")
    talk.answer(project, answered)
    talk.stop_answer(project, answered)
    assert talk.describe_talk(project, {})[1]["state"] == "answered", "an answer that came first stays"


def test_an_agent_that_crashed_in_the_chat_is_not_shown_as_working(project, agents):
    """"1 working: You" stood there for minutes after the answer."""
    from allnighter.board import read_rows, say_active
    from allnighter.people import find_work

    def crash(agent, prompt):
        say_active(project, "me", f"{agent}+chat", "Answers")
        return {"tokens": 7, "answer": "", "failed": True, "out_of_usage": False}

    prepare(project, TASK)
    agents["does"] = crash
    talk.answer(project, talk.say(project, "What is left?"))
    assert find_work(read_rows(project), read_board(project), "me") == []
