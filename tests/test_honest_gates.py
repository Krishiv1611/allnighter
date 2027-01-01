"""An agent can be tired, lazy or too optimistic. A bad project must not get through with nice words."""
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from allnighter import checks, evidence, final_check, own_app
from allnighter.board import get, put, read_board
from allnighter.git_tools import git
from allnighter.hack_commands import describe_test, run_done, run_evidence
from allnighter.hackathon import HOUR, add_tasks, finish_task, list_waiting, read_tasks, save
from allnighter.settings import write_settings
from allnighter.testing import check_findings
from tests.helpers import run_git
from tests.test_hackathon import TASK, prepare, project  # noqa: F401
from tests.test_testing import BUG, FOUND

GOOD = {"url": "http://localhost:3000", "steps": [{"type": "Pad Thai", "into": "Menu"}, {"click": "Check"}, {"see": "Danger"}]}


@pytest.fixture
def saved(project):  # noqa: F811
    """A project with its first commit."""
    run_git(project, "init", "-q")
    (project / ".gitignore").write_text(".allnighter\n__pycache__/\n")
    run_git(project, "config", "user.email", "a@example.com")
    run_git(project, "config", "user.name", "a")
    commit(project, "app.py", "x = 1\n")
    prepare(project)
    return project


def commit(project, name, text):  # noqa: F811
    (project / name).write_text(text)
    run_git(project, "add", "-A")
    run_git(project, "commit", "-qm", name)


def list_check_problems(project):  # noqa: F811
    return checks.run_checks(project)["problems"]


# ---------- The demo ----------

@pytest.mark.parametrize("steps, problem", [
    ([{"see": "MenuGuard"}], "does nothing"),
    ([{"type": "Pad Thai", "into": "Menu"}, {"click": "Check"}], 'After the last click, "see"'),
    ([{"click": "Start"}, {"see": "Menu"}, {"click": "Check"}], 'After the last click, "see"'),
])
def test_a_demo_that_shows_nothing_is_refused(project, steps, problem):  # noqa: F811
    with pytest.raises(ValueError, match=problem):
        save(project, "demo", {**GOOD, "steps": steps})


def test_an_easier_demo_after_a_failure_does_not_stay_a_secret(project):  # noqa: F811
    prepare(project)
    save(project, "demo", GOOD)
    put(project, "check", {"problems": ["Demo on a computer: it didn't work"], "code_version": "v", "time": 1})
    save(project, "demo", {**GOOD, "steps": [*GOOD["steps"], {"see": "peanuts"}]})
    assert not get(project, "demo_changed"), "a stricter demo is no trick"
    save(project, "demo", {**GOOD, "steps": [{"click": "About"}, {"see": "Our team"}]})
    assert any("changed its steps" in text and "Danger" in text for text in list_waiting(read_board(project), "v"))
    assert "Try the old ones too" in describe_test(project, read_board(project))
    save(project, "test", {**FOUND, "look": "user"})
    assert not get(project, "demo_changed"), "another agent has tried the old steps now"


def test_what_was_there_before_the_click_proves_nothing(project):  # noqa: F811
    pytest.importorskip("playwright")
    page = project / "index.html"
    page.write_text('<meta name="viewport" content="width=device-width"><button>Check</button><p>Danger</p>')
    prepare(project)
    save(project, "demo", {"url": page.as_uri(), "steps": [{"click": "Check"}, {"see": "Danger"}]})
    assert any(problem.startswith("Demo that proves nothing") for problem in list_check_problems(project))


def test_deleted_tests_are_missed(saved):
    commit(saved, "test_menu.py", "def test_menu(): pass\n")
    put(saved, "good", git(saved, "rev-parse", "HEAD"))
    run_git(saved, "mv", "test_menu.py", "test_dishes.py")
    assert checks.find_lost_tests(saved) == [], "a new name is fine"
    run_git(saved, "rm", "-qf", "test_dishes.py")
    assert checks.find_lost_tests(saved) == ["test_menu.py"]
    assert any(problem.startswith("Tests are gone: test_menu.py") for problem in list_check_problems(saved))


# ---------- An old server, and the live project ----------

def test_a_server_from_before_the_newest_code_is_no_test(saved, monkeypatch):
    write_settings(saved, {"start_command": "python app.py"})
    monkeypatch.setattr(own_app, "answers", lambda address: True)
    monkeypatch.setattr(own_app, "find_listener", lambda port: ("4711", 3600))
    save(saved, "demo", GOOD)
    assert any("was started before the newest code" in problem and "4711" in problem for problem in list_check_problems(saved))
    monkeypatch.setattr(own_app, "find_listener", lambda port: ("4711", 0))
    assert own_app.find_old_server(saved, GOOD["url"]) == ""
    monkeypatch.setattr(own_app, "find_listener", lambda port: ("4711", 3600))
    write_settings(saved, {"start_command": "npm run dev"})
    assert own_app.find_old_server(saved, GOOD["url"]) == "", "this one takes new code by itself"


@pytest.fixture
def server():
    """A page that answers every menu as `server.said` says."""
    class Page(BaseHTTPRequestHandler):
        said = "Danger: nuts"

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(f'<label>Menu <input></label><button onclick="document.body.append(\'{Page.said}\')">Check</button>'.encode())

        def log_message(self, *_):
            pass

    running = HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    yield SimpleNamespace(page=Page, port=running.server_port)
    running.shutdown()


def test_we_know_when_a_server_was_started(server):
    process, seconds = own_app.find_listener(server.port)
    assert process.isdigit() and 0 <= seconds < HOUR


def test_the_live_project_is_used_and_not_only_opened(project, server, monkeypatch):  # noqa: F811
    pytest.importorskip("playwright")
    prepare(project)
    save(project, "demo", GOOD)
    put(project, "online", f"http://localhost:{server.port}")
    assert final_check.try_online(project) == []
    server.page.said = "Error: no key"
    [problem] = final_check.try_online(project)
    assert "judges see it broken" in problem and "key is missing" in problem


# ---------- Testers, bugs and finished tasks ----------

def test_a_tester_who_skips_everything_tested_nothing():
    points = {}
    with pytest.raises(ValueError, match="says nothing"):
        check_findings({**FOUND, "tried": [f"{number}. SKIP" for number in range(1, 9)]}, points)
    with pytest.raises(ValueError, match="Almost everything was skipped"):
        check_findings({**FOUND, "tried": [f"{number}. SKIP: the app didn't start" for number in range(1, 9)]}, points)


def test_a_serious_bug_that_is_only_talked_away_comes_to_a_person(saved):
    save(saved, "test", {**FOUND, "look": "user", "bugs": [{**BUG, "title": "Satay is called safe", "severity": "serious"}, {**BUG, "title": "Two satays"}]})
    bugs = {task["title"]: task_id for task_id, task in read_tasks(read_board(saved)).items()}
    finish_task(saved, bugs["Satay is called safe"], "Couldn't reproduce it, so the tester is wrong")
    assert any("Satay is called safe" in text and "Couldn't reproduce" in text for text in list_waiting(read_board(saved), "v"))
    commit(saved, "app.py", "x = 2\n")
    finish_task(saved, bugs["Two satays"], "Repaired, with a test")
    assert not any("Two satays" in text for text in list_waiting(read_board(saved), "v"))


def test_done_with_a_red_test_is_refused_once_and_then_leads_to_a_check(saved, capsys):
    commit(saved, "test_menu.py", "def test_menu(): assert False\n")
    write_settings(saved, {"test_commands": [f'"{sys.executable}" -m pytest -q test_menu.py']})
    [task] = add_tasks(saved, [TASK])
    done = SimpleNamespace(task=task, result="All tests pass", unsure="")
    with pytest.raises(ValueError, match="this fails"):
        run_done(saved, done)
    assert read_tasks(read_board(saved))[task]["status"] == "open"
    run_done(saved, done)
    assert "tests still fail" in capsys.readouterr().out and time.time() - get(saved, "repairing") < 60


# ---------- Proof ----------

@pytest.mark.parametrize("claim, command, problem", [
    ("40 parents tried it and 38 would use it again", ["python", "bench.py"], "No program can measure that people"),
    ("49 of 50 menus right", ["python", "-c", "print('49 50')"], "no line typed here"),
])
def test_invented_proof_is_refused(project, claim, command, problem):  # noqa: F811
    with pytest.raises(ValueError, match=problem):
        evidence.measure(project, claim, command)


def test_an_agent_never_confirms_a_proof(project, monkeypatch):  # noqa: F811
    monkeypatch.setenv("ALLNIGHTER_AGENT", "claude")
    with pytest.raises(ValueError, match="Only a person confirms"):
        run_evidence(project, SimpleNamespace(action="confirm", id="abc", command=[]))


def test_claims_without_proof_reach_the_last_look(project):  # noqa: F811
    prepare(project)
    (project / "README.md").write_text("500 parents use it, with 98% accuracy.")
    (project / "evidence").mkdir()
    (project / "evidence" / "run.md").write_text("# Ran\n\n- Finished: 28 December 2026, 05:00 +0530\n- Code: commit 500\n")
    [problem] = final_check.find_claims(project)
    assert "500 parents" in problem and "98%" in problem and problem.startswith(final_check.REPAIRABLE)

