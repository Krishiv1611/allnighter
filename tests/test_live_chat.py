"""The chat shows what an agent does, step by step, and what it changed. It can undo exactly that, and two ways of working change nothing."""
import json
import time

import pytest

from allnighter import autopilot, live_steps, talk
from allnighter.board import get
from allnighter.git_tools import git
from allnighter.live_steps import MOST_LINES, MOST_TEXT, StepsFile, read_steps
from tests.helpers import run_git
from tests.test_plan_page import FakeWorker, open_app, press, project, real_page, worker  # noqa: F401 (fixtures)

KEY = "sk-" + "a1B2" * 8


@pytest.fixture
def repository(project):  # noqa: F811
    run_git(project, "config", "user.name", "Krish")
    run_git(project, "config", "user.email", "krish@example.com")
    (project / "app.py").write_text("one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\nnine\nten\n")
    run_git(project, "add", "-A")
    run_git(project, "commit", "-qm", "start")
    return project


def use(steps, tool, data, content="", result=None, failed=False, name="t1"):
    """One tool of Claude Code with its answer, as its stream-json prints them."""
    steps.read(json.dumps({"type": "assistant", "message": {"id": name, "content": [{"type": "tool_use", "id": name, "name": tool, "input": data}], "usage": {"input_tokens": 5, "cache_read_input_tokens": 900, "output_tokens": 5}}}))
    steps.read(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": name, "content": content, "is_error": failed}]}, "tool_use_result": result}))


def edit(steps, folder, old, new, name="t1"):
    before = (folder / "app.py").read_text()
    (folder / "app.py").write_text(before.replace(old, new))
    use(steps, "Edit", {"file_path": str(folder / "app.py"), "old_string": old, "new_string": new}, "ok", {"oldString": old, "newString": new, "originalFile": before, "structuredPatch": [{"lines": [f"-{old}", f"+{new}"]}]}, name=name)


@pytest.fixture
def agent_does(monkeypatch):
    """Set agent_does["work"] to what the agent does. It gets the file for its steps."""
    seen = {"work": lambda steps: None, "can_change": []}

    def run_prompt(project, agent, prompt, step, should_stop, steps=None, can_change=True):  # noqa: F811
        seen["can_change"].append(can_change)
        seen["prompt"] = prompt
        seen["work"](steps)
        return {"tokens": 7, "answer": "ANSWER: Done.", "failed": False, "out_of_usage": False}

    monkeypatch.setattr(talk, "run_prompt", run_prompt)
    monkeypatch.setattr(talk, "list_agents", lambda project: seen.get("agents", ["claude"]))
    monkeypatch.setattr(talk, "push_work", lambda *_: "")
    return seen


# ---------- The steps ----------

def test_what_claude_code_does_becomes_steps(repository):
    steps = StepsFile(repository, "a")
    use(steps, "TodoWrite", {"todos": [{"content": "Find it", "status": "in_progress"}]})
    use(steps, "Read", {"file_path": str(repository / "app.py")}, "one", {"file": {"numLines": 10, "content": "one"}})
    edit(steps, repository, "two", "TWO")
    use(steps, "Bash", {"command": f'cd "{repository}" && python -m pytest -q'}, "1 failed", failed=True, name="t2")
    use(steps, "Bash", {"command": "allnighter show brief"}, "{}")
    use(steps, "Bash", {"command": "allnighter talk --show 12345678"}, "THEIR MESSAGE")
    use(steps, "TodoWrite", {"todos": [{"content": "Find it", "status": "completed"}]})
    steps.read(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "It works. ANSWER: Done."}]}}))
    found = read_steps(repository, "a")
    todo, read, change, run, own, say = found["steps"]
    assert todo["items"] == [{"text": "Find it", "state": "completed"}], "one list whose ticks change"
    assert (read["what"], read["count"], change["what"], change["lines"], change["plus"], change["minus"]) == ("app.py", 10, "app.py", ["-two", "+TWO"], 1, 1)
    assert (run["what"], run["is_test"], run["failed"], run["output"]) == ("python -m pytest -q", True, True, "1 failed")
    assert (own["what"], say["text"], found["tokens"]) == ("Reads the plan", "It works.", 20), "the answer itself stands below the steps"


def test_newer_versions_keep_their_list_with_other_tools(repository):
    steps = StepsFile(repository, "a")
    use(steps, "TaskCreate", {"subject": "Find it"}, "Task #1", {"task": {"id": "1", "subject": "Find it"}})
    use(steps, "TaskUpdate", {"taskId": "1", "status": "completed"})
    assert [step["items"] for step in read_steps(repository, "a")["steps"]] == [[{"text": "Find it", "state": "completed"}]]


def test_what_codex_does_becomes_steps(repository):
    steps = StepsFile(repository, "a")
    for kind, item in (
        ("started", {"id": "1", "type": "command_execution", "command": "pytest"}), ("completed", {"id": "1", "type": "command_execution", "command": "pytest", "aggregated_output": "1 passed", "exit_code": 0}),
        ("completed", {"id": "2", "type": "file_change", "changes": [{"path": "a.py", "kind": "add"}]}), ("started", {"id": "3", "type": "todo_list", "items": [{"text": "Test", "completed": True}]}),
        ("completed", {"id": "4", "type": "something_new"}),
    ):
        steps.read(json.dumps({"type": f"item.{kind}", "item": item}))
    run, change, todo = read_steps(repository, "a")["steps"]
    assert (run["failed"], run["output"], change["what"], change["is_new"], todo["items"][0]["state"]) == (False, "1 passed", "a.py", True, "completed")


@pytest.mark.parametrize("line", ["", "Warning: x", "[]", "{}", '{"type": "assistant"}', '{"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {}}]}}', '{"type": "user", "message": {"content": "hi"}}'])
def test_a_form_that_we_do_not_know_disturbs_nothing(repository, line):
    steps = StepsFile(repository, "a")
    steps.read(line)
    assert read_steps(repository, "a")["steps"] == []


def test_steps_hold_no_keys_and_are_not_too_long(repository):
    steps = StepsFile(repository, "a")
    use(steps, "Write", {"file_path": "a.py", "content": f'key = "{KEY}"\n' + "x\n" * 1000}, name="t1")
    use(steps, "Write", {"file_path": ".env", "content": "NAME=hello"}, name="t2")
    use(steps, "Bash", {"command": f"echo {KEY}"}, f"{KEY}\n" + "y" * 90_000 + KEY, name="t3")
    long, secret, run = read_steps(repository, "a")["steps"]
    assert len(long["lines"]) == MOST_LINES and long["more"] == 801 and long["plus"] == 1001
    assert secret["lines"] == [] and secret["secret"] and len(run["output"]) < MOST_TEXT + 10
    text = live_steps.find_steps_file(repository, "a").read_text()
    assert KEY not in text and "hello" not in text


def test_command_output_can_run_straight_into_a_key():
    token = "ghp_" + "A9" * 16
    assert live_steps.clean_text("progress" + token, is_end=True) == "progress[hidden]"
    assert live_steps.clean_text("task-management-dashboard") == "task-management-dashboard"


def test_the_page_gets_only_what_is_new(repository, agent_does):
    app = open_app(repository)
    message = talk.say(repository, "hi")
    steps = StepsFile(repository, message)
    steps.say("First")
    ask = lambda **known: app.get(f"/api/talk/{message}", params=known).json()  # noqa: E731
    seen = ask()
    steps.say("Second")
    assert [step["text"] for step in ask(after=seen["next"], run=seen["run"])["steps"]] == ["Second"]
    steps.close()
    assert [step["text"] for step in ask(after=seen["next"], run=seen["run"])["steps"]] == ["First", "Second"], "the file was written anew"
    assert app.get("/api/talk/12345678").status_code == app.get("/api/talk/..%5cjob").status_code == 404


# ---------- What changed, and "Undo" ----------

def do(repository, agent_does, work, text="Change it"):
    agent_does["work"] = work
    message = talk.say(repository, text)
    talk.answer(repository, message)
    return message


@pytest.mark.parametrize("is_committed", [True, False])
def test_undo_takes_back_exactly_what_the_message_changed(repository, agent_does, is_committed):
    (repository / "mine.txt").write_text("mine")  # a person's own work, not committed

    def work(steps):
        edit(steps, repository, "two", "TWO")
        edit(steps, repository, "three", "THREE", name="t2")
        if is_committed:
            run_git(repository, "commit", "-qam", "agent")

    message, app = do(repository, agent_does, work), open_app(repository)
    shown, = app.get("/api/plan").json()["talk"]
    assert shown["changed"] == {"files": 1, "plus": 2, "minus": 2}
    changes = app.get(f"/api/talk/{message}/changes").json()
    assert changes["problem"] == "" and "+TWO" in changes["files"][0]["lines"]
    text = (repository / "app.py").read_text()
    (repository / "app.py").write_text(text.replace("ten", "TEN"))  # far away from what the agent changed
    press(app, "talk/undo", id=message)
    assert (repository / "app.py").read_text() == "one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\nnine\nTEN\n"
    assert (repository / "mine.txt").read_text() == "mine"
    assert "nothing to undo" in press(app, "talk/undo", 400, id=message)["detail"]


def test_undo_is_a_commit_if_the_change_was_one(repository, agent_does):
    message = do(repository, agent_does, lambda steps: (edit(steps, repository, "two", "TWO"), run_git(repository, "commit", "-qam", "agent")))
    assert "saved as a commit" in talk.undo_message(repository, message)
    assert git(repository, "log", "-1", "--format=%s") == "Undo: Change it"
    assert git(repository, "status", "--porcelain") == ""


def test_nothing_is_undone_if_newer_work_could_be_lost(repository, agent_does):
    message = do(repository, agent_does, lambda steps: edit(steps, repository, "two", "TWO"))
    (repository / "app.py").write_text((repository / "app.py").read_text().replace("TWO", "2"))
    assert "changed again since" in talk.show_changes(repository, message)["problem"]
    with pytest.raises(ValueError, match="newer work"):
        talk.undo_message(repository, message)
    assert "2\n" in (repository / "app.py").read_text()


def test_nothing_is_undone_if_a_person_typed_in_the_same_file_meanwhile(repository, agent_does):
    def work(steps):
        edit(steps, repository, "two", "TWO")
        (repository / "app.py").write_text((repository / "app.py").read_text().replace("nine", "a person's work"))

    message = do(repository, agent_does, work)
    assert "isn't sure" in talk.show_changes(repository, message)["problem"]


def test_what_a_stopped_agent_changed_is_shown_too(repository, agent_does):
    def work(steps):
        edit(steps, repository, "two", "TWO")
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        do(repository, agent_does, work)
    message = talk.list_messages(repository)[-1]["id"]
    talk.stop_answer(repository, message)
    assert talk.show_changes(repository, message)["problem"] == ""


# ---------- Ways of working ----------

@pytest.mark.parametrize("mode, words", [("plan", "want to see a plan"), ("answer", "want only an answer")])
def test_a_session_that_only_reads(repository, agent_does, mode, words):
    said = {}

    def work(steps):
        path, = (repository / ".allnighter" / "talk").glob("*.md")
        said["text"] = path.read_text(encoding="utf-8")

    agent_does["work"] = work
    message = talk.say(repository, "What is missing?", mode=mode)
    with autopilot.only_one(repository):  # a step goes on beside it
        talk.answer(repository, message)
    assert agent_does["can_change"] == [False] and words in said["text"] and "app.py" in said["text"]
    shown, = talk.describe_talk(repository, {})
    assert (shown["state"], shown["mode"], shown["changed"]) == ("answered", mode, None)


def test_the_programs_get_no_right_to_change_anything(monkeypatch):
    monkeypatch.setattr(autopilot.shutil, "which", lambda name: name)
    claude, codex, antigravity = (autopilot.make_command(agent, "go", "talk", can_change=False)[0] for agent in ("claude", "codex", "antigravity"))
    tools = claude[claude.index("--tools") + 1].split(",")
    assert "Read" in tools and not {"Bash", "PowerShell", "Edit", "Write", "NotebookEdit"} & {*tools} and "--strict-mcp-config" in claude
    assert codex[codex.index("--sandbox") + 1] == "read-only"
    denied = json.loads(antigravity[antigravity.index("--settings") + 1])["permissions"]["deny"]
    assert {"command(*)", "write_file(*)", "mcp(*)"} == {*denied}


def test_an_agent_that_changes_files_without_the_right_is_noticed(repository, agent_does):
    agent_does["agents"] = ["antigravity"]
    agent_does["work"] = lambda steps: (repository / "app.py").write_text("gone")
    talk.answer(repository, talk.say(repository, "Why?", mode="answer"))
    assert talk.describe_talk(repository, {})[0]["surprise"] == ["app.py"]


def test_a_new_conversation_does_not_know_the_old_one(repository, agent_does):
    talk.answer(repository, talk.say(repository, "Make it blue"))
    assert "Make it blue" in talk.make_talk_text(repository, talk.say(repository, "And red"))
    assert "Make it blue" not in talk.make_talk_text(repository, talk.say(repository, "Hello", chat="new1"))
    assert get(repository, talk.make_key(repository, talk.say(repository, "More")))["chat"] == "new1", "what another page sends belongs to the newest one"


def test_the_list_of_files_has_none_that_git_ignores_or_that_hold_keys(repository):
    for name in (".env", "secret.log", "docs/app.md"):
        (repository / name).parent.mkdir(exist_ok=True)
        (repository / name).write_text("x")
    (repository / ".gitignore").write_text("*.log\n")
    ask = open_app(repository).get
    assert ask("/api/files", params={"words": "APP"}).json() == ["app.py", "docs/app.md"]
    assert not {".env", "secret.log"} & {*ask("/api/files").json()}


# ---------- In a browser ----------

def test_a_message_right_after_a_command_is_sent(project, real_page, monkeypatch):  # noqa: F811
    """Enter did nothing until the page had its new data, and the message stayed in the field."""
    monkeypatch.setattr("allnighter.plan_page.Worker", FakeWorker)
    page, waiting = real_page, []
    page.go("chat")
    page.get_by_text("What should we build next?").wait_for()
    page.route("**/api/plan/start", lambda route: route.fulfill(json={"saved": True, "said": ""}))
    page.route("**/api/plan", waiting.append)  # the new data never comes
    field = page.get_by_label("What do you want?")
    field.fill("/test")
    page.get_by_role("option", name="/test Run all tests").wait_for()
    field.press("Enter")
    page.wait_for_function("find('talk-text').value === ''")
    field.fill("And look at the menu")
    with page.expect_response("**/api/plan/talk", timeout=5000):
        field.press("Enter")
    assert [message["text"] for message in talk.list_messages(project)] == ["And look at the menu"]


def test_nothing_is_lost_that_is_typed_while_a_command_starts(project, real_page, monkeypatch):  # noqa: F811
    """The answer to the command took the cursor out of the field, so the next letters and Enter went nowhere."""
    monkeypatch.setattr("allnighter.plan_page.Worker", FakeWorker)
    page, starts = real_page, []
    page.go("chat")
    page.get_by_text("What should we build next?").wait_for()
    page.route("**/api/plan/start", starts.append)
    page.route("**/api/plan", lambda route: None)  # the new data never comes
    page.get_by_label("What do you want?").fill("/test")
    page.get_by_role("option", name="/test Run all tests").wait_for()
    page.keyboard.press("Enter")
    page.wait_for_function("find('talk-text').value === ''")
    page.keyboard.type("And look ")
    with page.expect_request("**/api/plan"):  # the command has started, and the page asks for its new data
        starts[0].fulfill(json={"saved": True, "said": ""})
    page.keyboard.type("at the menu")
    with page.expect_response("**/api/plan/talk", timeout=5000):
        page.keyboard.press("Enter")
    assert [message["text"] for message in talk.list_messages(project)] == ["And look at the menu"]


def test_the_chat_in_a_real_browser(project, real_page, monkeypatch):  # noqa: F811
    """One set of parts for the page and the panel, live steps, commands, and words that never run as HTML."""
    monkeypatch.setattr("allnighter.plan_page.Worker", FakeWorker)
    page, sent = real_page, []
    page.go("chat")
    field = page.get_by_label("What do you want?")
    page.get_by_text("What should we build next?").wait_for()
    page.route("**/api/plan/start", lambda route: sent.append(route.request.post_data_json) or route.fulfill(json={"saved": True, "said": ""}))
    field.press_sequentially("/te")
    page.get_by_role("option", name="/test Run all tests").wait_for()
    field.press("Enter")
    page.wait_for_function("find('talk-text').value === ''")
    page.wait_for_timeout(300)
    assert sent == [{"what": "check", "agent": "claude"}] and talk.list_messages(project) == []

    field.press_sequentially("Look at @app")
    page.get_by_role("option", name="app.py").wait_for()
    field.press("Tab")
    assert field.input_value() == "Look at @app.py "
    monkeypatch.setattr(FakeWorker, "start", lambda self, name, commands: setattr(self, "job", {"name": name, "started": time.time(), "ended": None, "result": ""}) or (self.log.parent.mkdir(exist_ok=True), self.log.write_text("")))
    field.press("Enter")
    page.locator("#talk-list .said", has_text="Look at @app.py").wait_for()
    message = talk.list_messages(project)[-1]["id"]
    steps = StepsFile(project, message)
    use(steps, "Bash", {"command": "echo <img src=x onerror=alert(1)>"}, "<b>out</b>")
    steps.say("I read **it** and `<i>this</i>`")
    row = page.locator(".tool", has_text="Ran")
    row.locator("summary").click()
    steps.say("More")
    page.get_by_text("More", exact=True).wait_for()
    assert row.get_by_text("<b>out</b>").is_visible(), "what a person opened stays open"
    assert page.locator(".words-of-agent b").inner_text() == "it" and page.locator("#talk-list img, #talk-list i").count() == 0
    assert page.get_by_role("button", name="Stop", exact=True).count() == 2, "beside what it does, and in place of Send"

    page.go("build")
    assert not page.locator("#chat").is_visible()
    page.locator("#talk-open").click()
    assert page.locator("#talk .tool", has_text="Ran").is_visible() and page.locator("#talk-list").count() == 1
    field.fill("not sent yet")
    page.get_by_role("link", name="Open the chat as a page").click()
    page.locator("#page-chat .tool").first.wait_for()
    assert field.input_value() == "not sent yet" and not page.locator("#talk").is_visible()
