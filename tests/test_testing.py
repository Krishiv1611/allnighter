"""The steps "test" and "jury", and the browser that testers use."""
import json
import time

import pytest

from allnighter import autopilot
from allnighter.board import get, put, read_board
from allnighter.browse import browse
from allnighter.cli import main
from allnighter.hack_commands import make_step_text
from allnighter.hackathon import choose_step, finish_task, read_tasks, save
from allnighter.testing import LOOKS, count_rounds, find_looks, is_asked
from tests.test_hackathon import BRIEF, TASK, list_work, prepare, project  # noqa: F401 (a fixture)

BUG = {"title": "An empty menu ends in a crash", "severity": "serious", "steps": "Press Check without a text", "expected": "It asks for a menu", "happened": "KeyError: 'text'", "where": "app.py:12"}
FOUND = {"summary": "Good, but it crashes.", "tried": [f"{number}. OK: tried it twice, it worked" for number in range(1, 9)]}


@pytest.fixture
def built(project, monkeypatch):
    """A project whose tasks are done and whose check has passed. Set built["code"] to change the code."""
    now = {"code": "v1"}
    monkeypatch.setattr("allnighter.code_version.get_code_version", lambda _: now["code"])
    for place in ("hackathon", "hack_commands"):
        monkeypatch.setattr(f"allnighter.{place}.get_code_version", lambda _: now["code"])
    prepare(project, TASK)
    finish_everything(project)
    put(project, "check", {"code_version": "v1", "problems": [], "skipped": ["the demo"]})
    now["next"] = lambda: choose_step(read_board(project), now["code"])
    return now


def finish_everything(project):
    for task_id, task in read_tasks(read_board(project)).items():
        if task["status"] == "open" and task["kind"] != "submit":
            finish_task(project, task_id, "works now")


def do_round(project, *bugs):
    for number in range(3):
        save(project, "test", {**FOUND, "bugs": list(bugs) if number == 0 else []})


def test_three_agents_look_and_bugs_become_tasks(project, built):
    put(project, "pace", "thorough")  # tests/test_pace.py has the other choices
    assert built["next"]() == "test" and "YOUR LOOK: the user" in make_step_text(project, "claude")
    said = save(project, "test", {**FOUND, "bugs": [{**BUG, "severity": "small"}, BUG, *[{**BUG, "severity": "better"}] * 3]})
    tasks = sorted((task for task in list_work(project) if task.get("found_by")), key=lambda task: task["order"])
    assert "4 findings are tasks now, 1 of them serious" in said, "at most two wishes"
    assert [(task["severity"], task["kind"]) for task in tasks] == [("serious", "fix"), ("small", "fix"), ("better", "feature"), ("better", "feature")]
    assert "Press Check without a text" in tasks[0]["notes"] and "app.py:12" in tasks[0]["notes"]
    assert built["next"]() == "build", "repairs come first"
    assert "see it go wrong yourself" in make_step_text(project, "claude"), "the one who repairs it is told how"
    finish_everything(project)
    text = make_step_text(project, "claude")
    assert "YOUR LOOK: the attacker" in text and "An empty menu ends in a crash (repaired: works now)" in text and "Python couldn't check: the demo" in text
    save(project, "test", FOUND)
    assert find_looks(read_board(project), "v1") == ["code"]
    save(project, "test", FOUND)
    assert built["next"]() == "rank" and get(project, "test")["serious"] == 1


def test_agents_look_again_until_nothing_serious_is_found(project, built):
    put(project, "pace", "thorough")
    def repair(version):
        finish_everything(project)
        built["code"] = version
        put(project, "check", {"code_version": version, "problems": []})

    do_round(project, BUG)
    repair("v2")
    assert built["next"]() == "test", "a repair can break something else"
    do_round(project)
    built["code"] = "v3"
    put(project, "check", {"code_version": "v3", "problems": []})
    assert get(project, "test")["round"] == 2 and built["next"]() == "rank", "only words changed"

    for name in LOOKS:
        put(project, f"look/{name}", {**get(project, f"look/{name}"), "round": 3, "serious": 1})
    assert built["next"]() == "rank", "a tester always finds something, so it ends after three rounds"
    save(project, "tasks", [{**TASK, "title": "A new page"}])
    repair("v4")
    assert built["next"]() == "test", "new work is tested again"
    do_round(project)
    assert get(project, "test")["round"] == 1


@pytest.mark.parametrize("hours, rounds", [(6, 1), (24, 3), (100, 3), (13, 2)])
def test_a_short_hackathon_has_fewer_rounds(hours, rounds):
    assert count_rounds({"started": time.time(), "deadline_time": time.time() + hours * 3600 + 1}) == rounds


def test_shortly_before_the_end_nobody_starts_to_look_for_bugs(project, built):
    put(project, "brief", {**get(project, "brief"), "deadline_time": time.time() + 1.5 * 3600})
    assert built["next"]() != "test"


def test_a_person_can_ask_for_testing_at_any_time(project, built, monkeypatch):
    save(project, "tasks", [{**TASK, "title": "Still open"}])
    monkeypatch.chdir(project)
    did = []
    monkeypatch.setattr(autopilot, "run_agent", lambda *_: save(project, "test", FOUND) and did.append(1) or {"tokens": 1, "answer": "ok", "failed": False, "out_of_usage": False})
    monkeypatch.setattr("allnighter.hack_commands.list_installed_agents", lambda: ["claude"])
    main(["run", "--test"])
    assert len(did) == 3 and not is_asked(read_board(project)) and built["next"]() == "build"


@pytest.mark.parametrize("change, words", [
    ({"tried": ["one"]}, "Try at least 8"), ({"tried": ["1. OK: it worked twice"] * 9 + ["- 2) SKIP: it has no input"]}, "says nothing about these points(.|\n)*3. Be clumsy"),
    ({"tried": [*FOUND["tried"], "9. It worked"]}, "This one doesn't: 9. It worked"), ({"tried": [*FOUND["tried"], "9. BUG: it crashed at once"]}, "1 lines of .tried. say BUG, but .bugs. has only 0"), ({"summary": ""}, "Missing: summary"), ({"bugs": [{**BUG, "severity": "bad"}]}, "The severity"),
    ({"bugs": [{**BUG, "steps": ""}]}, "Missing: steps"), ({"bugs": "none"}, "must be a list"),
])
def test_a_finding_that_nobody_can_repeat_is_refused(project, built, change, words):
    with pytest.raises(ValueError, match=words):
        save(project, "test", {**FOUND, **change})
    assert get(project, "test") is None


def test_the_agent_that_built_the_least_tests_and_each_look_gets_another(project, monkeypatch):
    monkeypatch.setattr(autopilot, "sort_judges", lambda _, agents: sorted(agents, key=["codex", "antigravity", "claude"].index))
    every = ["claude", "codex", "antigravity"]
    assert autopilot.pick_tester(project, every, {}) == "codex"
    put(project, "test", {"looks": {"user": {"agent": "codex"}}})
    assert autopilot.pick_tester(project, every, {}) == "antigravity"
    assert autopilot.pick_tester(project, every, {"antigravity": time.time() + 99}) == "claude"
    assert autopilot.pick_tester(project, ["claude"], {"claude": time.time() + 99}) is None


def test_the_jury_never_sees_a_password_in_the_projects_address(project, monkeypatch):
    """Some people clone with a token in the address. It would go to the company behind each agent."""
    from allnighter import hack_commands

    prepare(project)
    monkeypatch.setattr(hack_commands, "run_git", lambda *_: "https://krish:made-up-token@github.com/krish/shop.git\n")
    said = hack_commands.describe_jury(project, read_board(project))
    assert "The repository: https://github.com/krish/shop.git" in said and "made-up-token" not in said


def test_the_jury_judges_at_the_end_and_once_more_after_repairs(project, built):
    do_round(project)
    put(project, "skipped", ["evidence", "rank", "improve", "video"])
    put(project, "submission", {"must": {"public repository": "https://github.com/asha/x"}, "text": "What it does"})
    put(project, "final", {"code_version": "v1", "problems": ["It isn't public"]})
    text = make_step_text(project, "claude")
    assert "STEP: Be the jury" in text and "don't report it: It isn't public" in text and "What it does" in text
    save(project, "jury", {**FOUND, "bugs": [BUG]})
    assert built["next"]() == "build"
    finish_everything(project)
    built["code"] = "v2"
    for name in ("check", "final"):
        put(project, name, {"code_version": "v2", "problems": []})
    assert built["next"]() == "jury"
    save(project, "jury", {**FOUND, "bugs": [BUG]})
    finish_everything(project)
    built["code"] = "v3"
    for name in ("check", "final"):
        put(project, name, {"code_version": "v3", "problems": []})
    assert built["next"]() == "done" and get(project, "jury")["round"] == 2


def test_a_tester_sees_what_a_person_would_see(project):
    (project / "index.html").write_text(
        "<title>Menus</title><button onclick=\"document.body.append('Too short ' + (window.n = (window.n || 0) + 1))\">Check</button>"
        "<button onclick=\"broken()\">Save</button>")
    address = (project / "index.html").as_uri()
    text = browse(project, [{"click": "Check"}, {"click": "Check"}, {"run": "document.title"}, {"reload": True}, {"click": "Save"}], address)
    assert 'OK      {"run": "document.title"}: "Menus"' in text and "TROUBLE error in the page: broken is not defined" in text
    assert "Too short" not in text, "a reload begins again"
    assert (project / ".allnighter" / "check" / "browse.png").is_file()
    assert '"wait" counts seconds' in browse(project, [{"wait": 1200}], address), "it would wait for 20 minutes"
    text = browse(project, [{"click": "Check"}, {"go": "/nowhere-to-be-found"}, {"click": "Never"}], address, is_phone=True)
    assert "FAILED" in text and "Never" not in text, "after a step that failed, the next ones say nothing"
    with pytest.raises(ValueError, match="Say where the project runs"):
        browse(project, [])


def test_an_agent_may_search_the_web_only_when_it_is_asked_to(monkeypatch):
    from types import SimpleNamespace

    from allnighter import agent_model

    commands = []
    monkeypatch.setattr(agent_model.shutil, "which", lambda program: program)
    monkeypatch.setattr(agent_model, "run_program", lambda command, *_: commands.append(command) or SimpleNamespace(stdout="ok", stderr="", returncode=0))
    for agent in ("claude", "codex"):
        agent_model.ask_agent(agent, "Does this exist?", think=True, search=True)
        agent_model.ask_agent(agent, "Score this", think=True)
    claude, claude_alone, codex, codex_alone = commands
    assert claude[claude.index("--tools") + 1] == "WebSearch,WebFetch" and "--allowedTools=WebSearch,WebFetch" in claude
    assert claude_alone[claude_alone.index("--tools") + 1] == "" and not any("Web" in part for part in claude_alone)
    assert 'web_search="live"' in codex and codex.index('web_search="live"') < codex.index("exec") and 'web_search="live"' not in codex_alone
