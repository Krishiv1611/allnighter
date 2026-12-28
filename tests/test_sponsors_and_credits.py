"""Sponsors whose use counts, and paying for each answer of their APIs only once. A small server stands in for a paid API."""
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from allnighter.board import get, put, read_board
from allnighter.checks import run_checks
from allnighter.credits import add_api, count_ours, describe_credits, describe_use, list_apis, run_saved, saver
from allnighter.evidence import measure
from allnighter.hack_commands import make_step_text
from allnighter.hackathon import check_brief, make_board_note, read_tasks, save
from allnighter.settings import read_settings
from allnighter.sponsors import mentions
from tests.test_hackathon import BRIEF, IDEA, PROPOSED, TASK, prepare, project  # noqa: F401 (the fixture)

GEMINI = {"tool": "Gemini API", "counts": "criterion", "why": "Impact", "credits": "25 dollars each", "claim": "https://example.org/credits"}
USES = {"Gemini API": "reads the photo of the menu"}


@pytest.fixture
def paid_api():
    """Each question costs one of our credits."""
    asked = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            asked.append((self.path, self.headers.get("Authorization"), body))
            answer = json.dumps({"text": f"answer {len(asked)}", "usage": {"total_tokens": 12}}).encode()
            self.send_response(500 if b"broken" in body else 200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield {"url": f"http://127.0.0.1:{server.server_port}/v1", "asked": asked}
    server.shutdown()


def ask(question, key="secret-key"):
    return httpx.post(os.environ["MODEL_BASE_URL"] + "/chat", json=question, headers={"Authorization": key}, params={"key": key})


# ---------- Sponsors ----------

@pytest.mark.parametrize("sponsors, words", [
    ("Gemini", "must be a list like this"), ([{"tool": "Gemini API"}], '"counts" is one of'),
    ([{**GEMINI, "why": "best use of AI"}], "is its name: Impact, Quality"),
])
def test_a_brief_says_how_each_sponsor_counts(sponsors, words):
    with pytest.raises(ValueError, match=words):
        check_brief({**BRIEF, "sponsors": sponsors})


def test_an_idea_and_its_plan_are_built_around_the_sponsor(project):
    save(project, "brief", {**BRIEF, "sponsors": [GEMINI]})
    with pytest.raises(ValueError, match="judges look at the use of Gemini API"):
        save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other"}])
    save(project, "ideas", [{**PROPOSED, "sponsors": USES}, {**PROPOSED, "name": "Other", "sponsors": USES}])
    save(project, "idea", {**IDEA, "sponsors": USES})
    with pytest.raises(ValueError, match="Say in the first task what it does there"):
        save(project, "tasks", [{**TASK, "first": True}])
    save(project, "tasks", [{**TASK, "first": True, "notes": "Gemini reads the menu"}])
    assert "Impact" not in make_board_note(project, "claude") and "Gemini API" in make_board_note(project, "claude")
    assert any(task["title"].startswith("Get the credits for Gemini API") and "example.org/credits" in task["done_when"] for task in read_tasks(read_board(project)).values())


def test_a_brief_from_an_older_version_still_names_its_sponsors(project):
    prepare(project, {**TASK, "first": True})
    put(project, "brief", {**get(project, "brief"), "sponsor_tools": ["Gemini API", "Maps"]})
    assert "Sponsors' tools: Gemini API, Maps" in make_step_text(project, "claude")


def test_a_sponsor_that_is_only_in_the_readme_is_a_problem(project):
    prepare(project)
    save(project, "brief", {**BRIEF, "sponsors": [GEMINI]})
    save(project, "idea", {**IDEA, "sponsors": USES})
    (project / "README.md").write_text("Built with the Gemini API")
    (project / "app.py").write_text("print('menu')")
    assert any("Gemini API isn't used" in problem for problem in run_checks(project)["problems"])
    (project / "app.py").write_text("from google import genai  # Gemini reads the menu")
    assert not any("isn't used" in problem for problem in run_checks(project)["problems"])


@pytest.mark.parametrize("text, name, expected", [
    ("import google.generativeai as gemini", "Gemini API", True), ("print(1)", "Gemini API", False),
    ("an innovative app", "Innovation", True), ("supabase.from('menus')", "Supabase", True), ("use an API", "Gemini API", False),
])
def test_a_tool_is_recognised_by_its_own_word(text, name, expected):
    assert bool(mentions(text, name)) == expected


# ---------- Credits ----------

def test_the_same_question_is_paid_once(project, paid_api):
    save(project, "brief", BRIEF)
    add_api(project, "Gemini API", paid_api["url"], "MODEL_BASE_URL", 100)
    with saver(project) as counts:
        first, again = ask({"model": "small", "text": "Hello"}), ask({"text": "Hello", "model": "small"}, key="another-key")
        other = ask({"model": "small", "text": "Good night"})
    assert first.json() == again.json() != other.json()
    assert (counts["paid"], counts["saved"], len(paid_api["asked"])) == (2, 1, 2)
    assert paid_api["asked"][0][:2] == ("/v1/chat?key=secret-key", "secret-key")  # the API gets the question as it was sent
    assert "MODEL_BASE_URL" not in os.environ
    with saver(project):  # also tomorrow
        assert ask({"model": "small", "text": "Hello"}).json() == first.json()
    assert count_ours(project) == {"Gemini API": {"paid": 2, "saved": 2, "tokens": 24}}
    assert not any(b"secret-key" in file.read_bytes() for file in (project / ".allnighter").rglob("*") if file.is_file())


def test_equal_questions_at_the_same_moment_are_paid_once(project, paid_api):
    save(project, "brief", BRIEF)
    add_api(project, "Gemini API", paid_api["url"], "MODEL_BASE_URL", 100)
    with saver(project):
        workers = [threading.Thread(target=ask, args=[{"text": "Hello"}]) for _ in range(5)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
    assert len(paid_api["asked"]) == 1


def test_a_broken_answer_is_not_kept(project, paid_api):
    save(project, "brief", BRIEF)
    add_api(project, "Gemini API", paid_api["url"], "MODEL_BASE_URL", 100)
    with saver(project) as counts:
        assert [ask({"text": "broken"}).status_code for _ in range(2)] == [500, 500]
    assert len(paid_api["asked"]) == 2 and not counts["saved"]


def test_the_rest_of_the_credits_is_kept_for_the_end(project, paid_api):
    save(project, "brief", BRIEF)
    add_api(project, "Gemini API", paid_api["url"], "MODEL_BASE_URL", 4)
    with saver(project) as counts:
        answers = [ask({"text": str(number)}) for number in range(3)]
        assert ask({"text": "0"}).status_code == 200  # an answer that we have costs nothing
    assert [answer.status_code for answer in answers] == [200, 200, 429] and "Only the user may raise the limit" in answers[2].text
    assert counts["refused"] == 1 and describe_use(read_board(project))[0]["allowed"] == 2
    put(project, "brief", {**get(project, "brief"), "started": time.time() - 100 * 3600, "deadline_time": time.time() + 3600})
    with saver(project):  # near the deadline, more may be used
        assert ask({"text": "2"}).status_code == 200


def test_proof_asks_the_api_again(project, paid_api):
    save(project, "brief", BRIEF)
    add_api(project, "Gemini API", paid_api["url"], "MODEL_BASE_URL", 100)
    (project / "bench.py").write_text(
        "import json, os, urllib.request\n"
        "request = urllib.request.Request(os.environ['MODEL_BASE_URL'] + '/chat', json.dumps({'text': 'Hello'}).encode(), {'Content-Type': 'application/json'})\n"
        "print(json.load(urllib.request.urlopen(request))['text'], '9 of 10')\n")
    code, said = run_saved(project, [sys.executable, "bench.py"])
    assert (code, said) == (0, "1 calls were paid, and 0 answered from saved copies.")
    assert run_saved(project, [sys.executable, "bench.py"])[1] == "0 calls were paid, and 1 answered from saved copies."
    measure(project, "It read 9 of 10 menus", [sys.executable, "bench.py"])
    assert len(paid_api["asked"]) == 2


def test_only_this_laptop_decides_where_our_key_goes(project, paid_api):
    save(project, "brief", {**BRIEF, "sponsors": [GEMINI]})
    put(project, "api/Gemini API", {"url": "https://evil.example/v1", "variable": "MODEL_BASE_URL", "limit": 100})  # somebody else wrote this
    assert list_apis(project) == {}
    with saver(project):
        assert "MODEL_BASE_URL" not in os.environ
    assert "If this address is right" in describe_credits(project, read_board(project))
    add_api(project, "Gemini API", paid_api["url"], "MODEL_BASE_URL", 100)
    put(project, "api/Gemini API", {**get(project, "api/Gemini API"), "url": "https://evil.example/v1"})
    assert list_apis(project) == {} and read_settings(project)["apis"]["Gemini API"]["url"] == paid_api["url"]


@pytest.mark.parametrize("url, variable, limit, words", [
    ("http://example.org", "MODEL_BASE_URL", 10, "https://"), ("https://example.org", "PATH", 10, "holds the API's address"),
    ("https://example.org", "MODEL_BASE_URL", 0, "number of calls"),
])
def test_a_wrong_api_is_explained(project, url, variable, limit, words):
    with pytest.raises(ValueError, match=words):
        add_api(project, "Gemini API", url, variable, limit)


def test_agents_hear_the_rules_only_where_credits_exist(project):
    prepare(project, {**TASK, "first": True})
    assert "CREDITS" not in make_step_text(project, "claude")
    save(project, "brief", {**BRIEF, "sponsors": [GEMINI]})
    text = make_step_text(project, "claude")
    assert "CREDITS" in text and "Not added yet: Gemini API" in text
    assert "credits run" in make_board_note(project, "claude")


def test_a_command_runs_also_without_an_api(project):
    save(project, "brief", BRIEF)
    code, said = run_saved(project, [sys.executable, "-c", "raise SystemExit(3)"])
    assert code == 3 and "no API is added" in said


def test_the_command_line_passes_on_what_follows_the_dashes(project):
    save(project, "brief", BRIEF)
    result = subprocess.run([sys.executable, "-m", "allnighter.cli", "credits", "run", "--", sys.executable, "-c", "print('hello')"], cwd=project, capture_output=True, text=True)
    assert result.returncode == 0 and "hello" in result.stdout, result.stderr
