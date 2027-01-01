"""What makes Claude Code feel easy, in Allnighter: tests in the background, conversations that go on, rules, and pictures."""
import base64
import json
import sys
import time

import pytest

from allnighter import autopilot, hook, later, notes, talk
from allnighter.board import get, list_values, put, read_board
from allnighter.hackathon import list_open_tasks, make_board_note, read_tasks
from allnighter.live_steps import LIVE, StepsFile, read_todo
from allnighter.settings import read_settings
from allnighter.resume import GO_ON, LARGEST, STEP_LASTS, Conversation
from tests.test_evidence_and_checks import project  # noqa: F401
from tests.test_hackathon import TASK, prepare
from tests.test_page_details import change_plan
from tests.test_plan_page import FakeWorker, answer, only_claude_is_installed, open_app, press, real_page, see, wait_for, worker  # noqa: F401

PICTURE = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="


# ---------- Tests in the background ----------

@pytest.fixture
def at_once(monkeypatch):
    """The program that waits doesn't start by itself. Each test runs it when it wants to."""
    begun = []
    monkeypatch.setattr(later, "begin", lambda project, test_id: begun.append(test_id))
    return begun


def run_test(project, begun, code, task_id=""):
    program = project / "check.py"
    program.write_text(code)
    said = later.start(project, "A round survives a lost connection", [sys.executable, str(program)], task_id)
    later.watch(project, begun[-1], "me")
    return said


def test_a_failure_in_the_background_becomes_the_next_repair(project, at_once):
    prepare(project, TASK, {**TASK, "title": "Export"})
    said = run_test(project, at_once, "print('3 of 4 rounds, the last one got lost'); raise SystemExit(1)")
    assert "Don't wait for it" in said
    task = list_open_tasks(read_board(project), "me")[0]
    assert task["title"] == "Repair: A round survives a lost connection" and "the last one got lost" in task["notes"] and not task.get("by_hand")
    assert later.describe_tests(project)[0]["state"] == "failed"
    later.report(project, later.list_tests(project)[0], "me")
    assert sum(task["title"].startswith("Repair") for task in read_tasks(read_board(project)).values()) == 1, "it is in the plan once"


def test_the_agent_that_still_works_on_it_hears_the_end(project, at_once):
    prepare(project, TASK)
    task_id = list_open_tasks(read_board(project))[0]["id"]
    put(project, f"claim/{task_id}", "me/claude")
    run_test(project, at_once, "print('all 4 rounds')", task_id)
    heard = notes.take_told(project)
    assert "passed after 1 min" in heard and "the person you work for" not in heard
    assert not any(task["title"].startswith("Repair") for task in read_tasks(read_board(project)).values()) and notes.take_told(project) == ""


def test_a_test_that_fails_while_others_change_the_code_runs_once_more(project, monkeypatch, at_once):
    versions = iter("abc")
    test = {"id": "a1b2c3", "what": "It works", "command": [sys.executable, "-c", "raise SystemExit(1)"], "task": "", "started": time.time()}
    later.find_file(project, "a1b2c3").parent.mkdir(parents=True)
    later.save(project, test)
    ran = []
    monkeypatch.setattr(later, "get_code_version", lambda _: next(versions))
    monkeypatch.setattr(later, "run_once", lambda *_: ran.append(1) or ("failed" if len(ran) == 1 else "stopped"))
    later.watch(project, "a1b2c3", "me")
    assert len(ran) == 2 and later.list_tests(project)[0]["state"] == "stopped"


def test_no_more_than_two_at_once_and_a_cut_off_one_is_named(project, monkeypatch, at_once):
    for name in ("one", "two"):
        later.start(project, name, [sys.executable, name])
    with pytest.raises(ValueError, match="Exactly this test"):
        later.start(project, "one", [sys.executable, "one"])
    with pytest.raises(ValueError, match="2 tests run"):
        later.start(project, "three", [sys.executable, "three"])
    assert "don't start it again" in later.say_tests(project)
    monkeypatch.setattr(later, "SILENT", -1)
    assert {test["state"] for test in later.describe_tests(project)} == {"lost"} and "was cut off" in later.say_tests(project)
    with pytest.raises(ValueError, match="ended already"):
        later.stop_test(project, at_once[0])
    later.start(project, "one", [sys.executable, "one"])
    assert len(later.list_tests(project)) == 2, "the new one takes the place of the one that was cut off"


def test_a_test_that_a_person_stops_changes_nothing_in_the_plan(project, at_once):
    later.start(project, "Forever", [sys.executable, "-c", "import time; time.sleep(60)"])
    later.stop_test(project, at_once[0])
    began = time.time()
    later.watch(project, at_once[0], "me")
    assert time.time() - began < 20 and later.list_tests(project)[0]["state"] == "stopped" and not read_tasks(read_board(project))


def test_an_agent_that_waits_again_and_again_hears_it_once(project, monkeypatch):
    monkeypatch.setenv("ALLNIGHTER_AGENT", "claude")

    def run(command):
        message = {"session_id": "s1", "cwd": str(project), "tool_name": "Bash", "tool_input": {"command": command}, "tool_response": {"stdout": ""}}
        return "allnighter later" in hook.handle("claude", "PostToolUse", json.dumps(message))

    assert [run(command) for command in ("sleep 57; date", "python a.py", "sleep 2", "for i in $(seq 57); do test -f x && break; sleep 1; done", "sleep 30", "sleep 30")] == [False, False, False, False, True, False]
    monkeypatch.delenv("ALLNIGHTER_AGENT")
    assert not run("sleep 30"), "a person's own session is their own business"


# ---------- A conversation that goes on ----------

@pytest.fixture
def claude(tmp_path, monkeypatch):
    """A small program instead of Claude Code. It keeps what it was called with. Set claude["code"] to what it does."""
    seen = {"code": "", "calls": tmp_path / "calls.txt"}
    path = tmp_path / "agent.py"

    def make_command(agent, prompt, step, *_, **__):
        path.write_text(f"""import json, sys
open({str(seen["calls"])!r}, "a", encoding="utf-8").write(json.dumps([sys.argv[1:], sys.stdin.read()]) + "\\n")
def say(**line): print(json.dumps(line), flush=True)
def work(size): say(type="assistant", session_id="abc", message=dict(id="m", usage=dict(input_tokens=5, cache_read_input_tokens=size), content=[]))
def end(): say(type="result", session_id="abc", result="Done", usage=dict(input_tokens=5))
say(type="system", subtype="init", session_id="abc")
{seen["code"]}""", encoding="utf-8")
        return [sys.executable, str(path)], prompt

    monkeypatch.setattr(autopilot, "make_command", make_command)
    seen["read"] = lambda: [json.loads(line) for line in seen["calls"].read_text(encoding="utf-8").splitlines()]
    return seen


LIMIT = "work(50_000); print(\"You've hit your 5-hour limit\"); sys.exit(1)"


def test_a_step_goes_on_in_the_same_conversation_after_a_limit(project, claude):
    claude["code"] = LIMIT
    assert autopilot.run_agent(project, "claude", set(), "build", "Export")["out_of_usage"]
    claude["code"] = "work(60_000); end()"
    autopilot.run_agent(project, "claude", set(), "build", "Another task")
    autopilot.run_agent(project, "claude", set(), "build", "Export")
    autopilot.run_agent(project, "claude", set(), "build", "Export")
    first, other, second, third = claude["read"]()
    assert first[0] == other[0] == third[0] == [], "only what was cut off goes on"
    assert second[0] == ["--resume", "abc", "--fork-session"] and GO_ON in second[1] and GO_ON not in third[1]


@pytest.mark.parametrize("code", [LIMIT.replace("50_000", str(LARGEST)), "work(50_000); sys.exit(1)"])
def test_a_long_conversation_or_a_broken_one_begins_again(project, claude, code):
    claude["code"] = code
    autopilot.run_agent(project, "claude", set(), "build", "Export")
    autopilot.run_agent(project, "claude", set(), "build", "Export")
    assert claude["read"]()[1][0] == []


def test_a_conversation_that_is_gone_costs_nothing_but_a_second(project, claude):
    claude["code"] = LIMIT
    autopilot.run_agent(project, "claude", set(), "build", "Export")
    claude["code"] = "if '--resume' in sys.argv: sys.exit('No conversation found with session ID: abc')\nwork(10); end()"
    result = autopilot.run_agent(project, "claude", set(), "build", "Export")
    assert result["answer"] == "Done" and [GO_ON in text for _, text in claude["read"]()] == [False, True, False]


def test_it_is_there_too_when_the_laptop_switches_off(project):
    steps = StepsFile(project, LIVE, Conversation(project, "build/Export", STEP_LASTS))
    steps.read(json.dumps({"type": "system", "subtype": "init", "session_id": "abc"}))
    assert not Conversation(project, "build/Export", STEP_LASTS).goes_on, "nothing was said yet, so there is nothing to go on with"
    steps.read(json.dumps({"type": "assistant", "session_id": "abc", "message": {"id": "m", "usage": {"cache_creation_input_tokens": 900}, "content": []}}))
    assert Conversation(project, "build/Export", STEP_LASTS).get_options()[:2] == ["--resume", "abc"]
    assert not Conversation(project, "build/Export", -1).goes_on


def test_the_next_message_goes_into_the_same_conversation(project, claude, monkeypatch):
    monkeypatch.setattr(talk, "list_agents", lambda project: ["claude"])
    monkeypatch.setattr(talk, "push_work", lambda *_: "")
    claude["code"] = "work(50_000); end()"
    for text, mode, chat in (("one", "do", "a"), ("two", "do", "a"), ("three", "answer", "a"), ("four", "do", "b")):
        talk.answer(project, talk.say(project, text, mode=mode, chat=chat))
    assert [bool(options) for options, _ in claude["read"]()] == [False, True, False, False]


# ---------- Messages ----------

def test_a_message_that_was_cut_off_says_so_when_the_app_starts(project):
    lost, answered = talk.say(project, "Prepare it", agent="claude"), talk.say(project, "Why?", agent="claude")
    put(project, talk.make_key(project, answered), {**get(project, talk.make_key(project, answered)), "answer": "Because"})
    shown = {message["id"]: message for message in see(open_app(project))["talk"]}
    assert shown[lost]["state"] == "failed" and shown[lost]["cut"] and "closed" in shown[lost]["answer"]
    assert shown[answered]["state"] == "answered"


def test_a_rule_needs_no_agent_and_reaches_every_agent(project):
    prepare(project, TASK)
    app = open_app(project)
    press(app, "talk", text="# Testing comes after the features", agent="claude")
    [message] = see(app)["talk"]
    assert message["state"] == "answered" and message["agent"] == "allnighter" and message["tokens"] == 0
    [note] = list_values(read_board(project), "note").values()
    assert note["text"] == "Testing comes after the features" and note["by"] == "person" and note["text"] in make_board_note(project, "claude")


def test_the_menu_keeps_what_somebody_has_typed(project, real_page):  # noqa: F811
    page = real_page
    page.go("chat")
    page.fill("#talk-text", "Short sentences only")
    page.locator("#chat-more").click()
    page.get_by_text("Make a rule for every agent").click()
    assert page.locator("#talk-text").input_value() == "# Short sentences only"


def test_an_agent_sees_the_pictures_of_a_message(project, monkeypatch):
    message = talk.say(project, "Why is it red?", agent="claude", pictures=talk.read_pictures([PICTURE]))
    assert f".allnighter/talk/{message}-0.png" in talk.make_talk_text(project, message)
    app = open_app(project)
    answer = app.get(f"/api/talk/{message}/picture/0")
    assert answer.content == base64.b64decode(PICTURE.partition(",")[2]) and answer.headers["content-type"] == "image/png"
    assert app.get(f"/api/talk/{message}/picture/1").status_code == 404 and app.get("/api/talk/..%2f..%2fx/picture/0").status_code == 404
    for wrong in ([PICTURE] * 5, ["data:image/png;base64,PHN2Zz4="], ["no picture"], "x"):
        assert "icture" in press(app, "talk", 400, text="Look", agent="claude", pictures=wrong)["detail"]
    key = talk.make_key(project, message)
    put(project, key, {**get(project, key), "pictures": ["../../secret.txt"]})
    (project.parent / "secret.txt").write_text("x")
    assert app.get(f"/api/talk/{message}/picture/0").status_code == 404, "a name from elsewhere leads nowhere"


def test_the_agents_own_list_is_read_live(project):
    assert read_todo(project, LIVE) == []
    steps = StepsFile(project, LIVE)
    steps.read(json.dumps({"type": "assistant", "message": {"id": "m", "content": [{"type": "tool_use", "id": "t", "name": "TodoWrite", "input": {"todos": [{"content": "Write the export", "status": "in_progress"}]}}]}}))
    assert read_todo(project, LIVE) == [{"text": "Write the export", "state": "in_progress"}]


def test_the_real_program_runs_without_its_agent(project):
    """Once with the real command, which has to start, to wait and to save the end."""
    prepare(project, TASK)
    later.start(project, "It prints", [sys.executable, "-c", "print('fine')"])
    errors, give_up = project / ".allnighter" / "errors.log", time.time() + 25
    while later.list_tests(project)[0]["state"] == "running" and not errors.stat().st_size and time.time() < give_up:
        time.sleep(0.3)
    assert later.list_tests(project)[0]["state"] == "passed", errors.read_text(encoding="utf-8")


# ---------- In a browser ----------

def work(plan):
    plan["autopilot"].update(on=True, scope="mine", state="working", since=1, doings=["Edits app.py", "Runs the tests"])
    plan["job"] = {"name": "autopilot", "step": "build", "started": time.time() - 90, "ended": None, "result": "", "lines": [], "doing": "Runs the tests", "can_ask": False}
    plan["people"][0]["work"] = [{"agent": "claude", "step": "build", "title": "Main path", "what": "", "since": time.time() - 60, "beside": False}]
    plan["todo"] = [{"text": f"Part {number}", "state": "completed" if number < 5 else "in_progress" if number == 5 else "pending"} for number in range(12)]
    plan["tests"] = [
        {"id": "a1b2c3", "what": "Ten cut connections", "state": "running", "since": time.time() - 600, "ended": 0},
        {"id": "a1b2c4", "what": "Import of 50 files", "state": "failed", "since": time.time() - 900, "ended": time.time() - 60},
    ]


def test_now_shows_the_agents_list_and_the_tests_beside_it(project, real_page):  # noqa: F811
    prepare(project, TASK)
    page, sent = real_page, []
    page.route("**/api/plan/later/stop", lambda route: sent.append(route.request.post_data_json) or route.fulfill(json={"saved": True, "said": ""}))
    change_plan(page, work)
    page.go("tonight")
    page.locator("#background").wait_for()
    rows = page.locator("#pilot-doings li").all_inner_texts()
    assert len(rows) == 7 and rows[0] == "Part 3" and rows[2] == "Part 5: Runs the tests"
    said = page.locator("#background").inner_text()
    assert "Ten cut connections" in said and "10 min" in said and "Your agents repair it next" in said
    page.get_by_role("button", name="Stop the test: Ten cut connections").click()
    wait_for(lambda: sent == [{"id": "a1b2c3"}])


def test_autopilot_starts_on_the_page_with_the_tasks(project, worker, real_page):  # noqa: F811
    prepare(project, TASK)
    page = real_page
    page.go("build")
    page.locator("#pilot-toggle", has_text="Start Autopilot on the tasks").wait_for()
    assert not page.locator("#tasks-pilot").is_visible(), "the card with the next step stands here, and has the button"
    change_plan(page, lambda plan: plan.update(step="check", part="check"))
    page.evaluate("refresh()")
    page.locator("#tasks-pilot-act").wait_for()
    assert page.locator("#tasks-pilot").inner_text().startswith("2 tasks for your agents")
    page.locator("#tasks-pilot-act").click()
    answer(page, "Start it")
    wait_for(lambda: read_settings(project)["autopilot"].get("on"))
    change_plan(page, lambda plan: (work(plan), plan.update(step="check", part="check")))
    page.reload()
    page.get_by_text("Autopilot is at work: Main path").wait_for()
    steps = StepsFile(project, LIVE)
    steps.say("I begin with the export")
    page.get_by_role("button", name="Watch it work").click()
    page.locator(".live-steps", has_text="I begin with the export").wait_for()
    steps = StepsFile(project, LIVE)
    steps.say("Another step")
    page.locator(".live-steps", has_text="Another step").wait_for()
    assert "I begin" not in page.locator(".live-steps").inner_text()
    page.get_by_text("You can write below at any time").wait_for()
    boxes = [page.locator(place).bounding_box() for place in (".live-steps .message-steps", "#chat-last .doing-now")]
    assert boxes[0]["y"] + boxes[0]["height"] <= boxes[1]["y"], "the steps don't lie over what stands below them"
    assert page.evaluate("find('talk-list').scrollHeight - find('talk-list').scrollTop - find('talk-list').clientHeight") < 5


def test_autopilot_stands_once_on_each_page_also_on_a_phone(project, real_page):  # noqa: F811
    prepare(project, TASK, {**TASK, "title": "A task with a name that is much longer than the narrow screen of a phone"})
    page = real_page
    change_plan(page, lambda plan: (work(plan), plan.update(step="build", part="build")))
    page.set_viewport_size({"width": 390, "height": 800})
    page.go("build")
    page.get_by_text("Autopilot is working").wait_for()
    page.locator("#pilot-doings", has_text="Part 5: Runs the tests").wait_for()
    assert not page.locator("#tasks-pilot").is_visible() and not page.locator("#job").is_visible(), "its card says it already"
    page.go("rank")
    page.locator("#job").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    page.go("chat")
    send, tabs = (page.locator(place).bounding_box() for place in ("#talk-send", ".tabs"))
    assert send["y"] + send["height"] <= tabs["y"], "the bar with the pages covers the button"


def test_a_picture_is_pasted_on_any_page_and_sent(project, real_page, monkeypatch):  # noqa: F811
    monkeypatch.setattr("allnighter.plan_page.Worker", FakeWorker)
    prepare(project, TASK)
    page = real_page
    page.go("build")
    page.locator("#new-task").wait_for()
    page.evaluate("""async (address) => {
        const data = new DataTransfer();
        data.items.add(new File([await (await fetch(address)).blob()], "screen.png", { type: "image/png" }));
        document.body.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true }));
    }""", PICTURE)
    page.locator("#talk-pictures img").wait_for()
    assert page.locator("#talk").is_visible() and page.locator("#talk-send").is_enabled()
    page.locator("#talk-send").click()
    page.locator(".said img").wait_for()
    [message] = talk.list_messages(project)
    assert message["text"] == "Look at this picture." and talk.find_picture(project, message["id"], 0).is_file()
    assert not page.locator("#talk-pictures").is_visible()
