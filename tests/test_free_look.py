"""What a fresh pair of eyes found: a device that nobody filmed, a key on one laptop, a live link that died, saved answers that hide a dead key."""
import functools
import http.server
import json
import subprocess
import sys
import threading
import time

import pytest

from allnighter import browser, checks, credits, final_check, laptops, video
from allnighter.board import get, put, read_board
from allnighter.git_tools import git
from allnighter.hack_commands import describe_problems
from allnighter.hackathon import HOUR, choose_step, finish_task, list_waiting, read_tasks, save
from allnighter.look import look_folder
from allnighter.push import push_work
from allnighter.settings import read_settings, write_settings
from allnighter.web import find_free_port
from tests.test_evidence_and_checks import LOOK, commit_all, filmed, published  # noqa: F401 (the fixtures)
from tests.helpers import run_git
from tests.test_hackathon import IDEA, TASK, prepare, project  # noqa: F401
from tests.test_locks import no_program_in_the_background, sync  # noqa: F401
from tests.test_push import commit, name_for_commits  # noqa: F401
from tests.test_team import api, both_in_team, no_background  # noqa: F401

FIRST = {**TASK, "first": True}
PAGE = "<meta name=viewport content='width=device-width'><title>t</title><h1>SafePlate</h1><button onclick=\"document.body.append('Avoid it')\">Check</button>"


def get_id(folder, title=TASK["title"]):
    return next(name for name, task in read_tasks(read_board(folder)).items() if task["title"] == title)


@pytest.fixture
def serve(tmp_path_factory):
    """Puts a page online, as far as this test knows."""
    servers = []

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

    def start(text):
        folder = tmp_path_factory.mktemp("host")
        (folder / "index.html").write_text(text)
        servers.append(http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder))))
        threading.Thread(target=servers[-1].serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{servers[-1].server_port}"

    yield start
    for server in servers:
        server.shutdown()


# ---------- A product that no browser shows ----------

@pytest.mark.parametrize("frontend", [False, True])
def test_somebody_films_what_python_cannot_record(project, frontend):  # noqa: F811
    prepare(project, FIRST)
    put(project, "idea", {**IDEA, "frontend": frontend})
    assert not any("Film" in item for item in checks.run_checks(project)["person"])  # there is nothing to film yet
    finish_task(project, get_id(project), "works")
    result = checks.run_checks(project)
    if frontend:
        assert any("a person films it instead" in problem for problem in result["problems"])
    else:
        assert any("Film the product now" in item for item in list_waiting(read_board(project), result["code_version"]))
    (project / "video-clips").mkdir()
    (project / "video-clips" / "one.mp4").write_bytes(b"x")
    result = checks.run_checks(project)
    assert "ilm" not in str([result["person"], [item for item in result["problems"] if "demo" in item]])


def test_no_reason_makes_up_for_a_video_without_the_product(project):  # noqa: F811
    scenes = [{"part": part, "show": "card", "say": "SafePlate."} for part in ("hook", "limits", "close")]
    assert "No scene shows the real product" in str(video.check_story(project, {"scenes": scenes, "on_purpose": "no recording exists"}, read_board(project)))


# ---------- What only one laptop has ----------

def test_only_the_names_of_keys_are_shared(both_in_team):  # noqa: F811
    krish, asha = both_in_team
    (krish / ".env.local").write_text("GEMINI_API_KEY=hidden1\nexport DB_URL='x'\nPORT=3000\nEMPTY_TOKEN=\n")
    (krish / ".env.example").write_text("OTHER_KEY=put-yours-here\n")
    laptops.share_key_names(krish, "krish")
    assert get(krish, "keys/krish") == ["DB_URL", "GEMINI_API_KEY"] and "hidden1" not in json.dumps(read_board(krish))
    laptops.share_key_names(asha, "asha")
    sync(krish, asha)
    prepare(asha, TASK)
    [said] = [item for item in list_waiting(read_board(asha), "v") if "asha's laptop has no DB_URL, GEMINI_API_KEY, but krish has" in item]
    assert "Keys and settings" in said
    (asha / ".env").write_text("GEMINI_API_KEY=a\nDB_URL=b\n")
    laptops.share_key_names(asha, "asha")
    assert not laptops.describe_missing_keys(read_board(asha))


def test_a_missing_key_here_does_not_spoil_the_good_result_of_a_teammate(both_in_team, monkeypatch):  # noqa: F811
    krish, asha = both_in_team
    prepare(krish, TASK)
    finish_task(krish, get_id(krish), "works", "krish")
    monkeypatch.setattr(checks, "get_code_version", lambda _: "same")
    monkeypatch.setattr(checks, "find_commands", lambda folder, *_: [(folder, "test")])
    monkeypatch.setattr(checks, "run_command", lambda *_: "")
    (krish / ".env").write_text("GEMINI_API_KEY=x\n")
    put(krish, "keys/krish", ["GEMINI_API_KEY"])
    good = {"code_version": "same", "problems": ["Missing license"], "passed": ["pytest"], "skipped": [], "person": [], "pictures": False, "tested": True, "time": time.time(), "tries": {}}
    put(krish, "check", good)
    sync(krish, asha)
    monkeypatch.setattr(checks, "run_command", lambda *_: "FileNotFoundError: .env")
    assert "FileNotFoundError" in str(checks.run_checks(asha)["problems"])  # who asked still sees it
    assert get(asha, "check") == good
    put(asha, "check", {**good, "problems": ["pytest failed: no key"]})  # nobody had a good result
    assert "First see if this is the reason: asha's laptop has no GEMINI_API_KEY" in describe_problems(asha, read_board(asha))
    (asha / ".env").write_text("GEMINI_API_KEY=y\n")
    checks.run_checks(asha)
    assert "FileNotFoundError" in str(get(asha, "check")["problems"])  # now it is a real problem


def test_a_package_of_a_teammate_is_installed_before_our_work_is_tested(both_in_team, monkeypatch):  # noqa: F811
    krish, asha = both_in_team
    subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", "--without-pip", str(asha / ".venv")], check=True)
    commit(krish, ".gitignore", ".venv\nignored.txt\n")
    commit(krish, "requirements.txt", "leftish\n")
    commit(asha, "other.py", "y = 1\n")
    ran, real = [], checks.run_command

    def run(folder, command, *rest):
        ran.append(command)
        return "" if "pip" in command else real(folder, command, *rest)

    monkeypatch.setattr(checks, "run_command", run)
    monkeypatch.setattr(checks, "find_commands", lambda _: [])
    push_work(krish, "krish")
    assert not any("pip" in command for command in ran)  # no Python of its own there, and we never touch the computer's
    assert "Pushed" in push_work(asha, "asha")
    assert [command[1:] for command in ran] == [["-m", "pip", "install", "-q", "-r", "requirements.txt"]]
    before = len(ran)
    laptops.install_new(asha)
    assert len(ran) == before  # once is enough


def test_node_packages_are_installed_again_only_after_a_change(project, monkeypatch):  # noqa: F811
    ran = []
    monkeypatch.setattr(checks, "run_command", lambda folder, command, *_: ran.append(command) or ("no internet" if len(ran) == 1 else ""))
    (project / "package.json").write_text('{"dependencies": {"react": "19"}}')
    laptops.install_new(project)
    (project / "node_modules").mkdir()
    laptops.install_new(project)  # the first try had no internet
    laptops.install_new(project)
    assert ran == [["npm", "install", "--no-save", "--no-audit", "--no-fund"]] * 2
    (project / "package.json").write_text('{"dependencies": {"react": "19", "zod": "4"}}')
    laptops.install_new(project)
    assert len(ran) == 3


# ---------- The link that judges open ----------

def test_an_old_version_online_is_seen(project, published, serve, monkeypatch):  # noqa: F811
    online = serve(PAGE)
    monkeypatch.setattr("allnighter.own_app.is_local", lambda _: False)
    monkeypatch.setattr(final_check, "is_local", lambda _: False)
    (project / "index.html").write_text(PAGE + "<button onclick=\"document.body.append('Saved')\">Save two allergies</button>")
    (project / "README.md").write_text(f"# SafePlate\n[live]({online})\n")
    commit_all(project)
    run_git(project, "push", "-q", "origin", "main")
    save(project, "demo", {"url": (project / "index.html").as_uri(), "steps": [{"click": "Check"}, {"see": "Avoid it"}]})
    put(project, "online", online)
    [problem] = [item for item in final_check.run_final_check(project)["problems"] if "older version" in item]
    assert "Its first page lacks: Save two allergies." in problem
    put(project, "online", serve((project / "index.html").read_text()))
    assert not final_check.try_online(project)


def test_a_link_that_dies_later_is_heard_even_after_the_deadline(project, published):  # noqa: F811
    link = "https://app.example"
    put(project, "online", link)
    assert not final_check.watch_online(project)
    published[link] = "answers 503"
    published[final_check.SURELY_UP] = "can't be reached"  # our own internet is down
    assert not final_check.watch_online(project)
    del published[final_check.SURELY_UP]
    assert final_check.watch_online(project) and not final_check.watch_online(project)  # it's news only once
    put(project, "submitted", {"by": "krish", "link": "", "time": time.time()})
    for hours in (5, -30):
        put(project, "brief", {**get(project, "brief"), "started": time.time() - 40 * HOUR, "deadline_time": time.time() + hours * HOUR})
        assert "answers 503" in list_waiting(read_board(project), "v")[0]
    del published[link]
    assert final_check.watch_online(project) and "503" not in str(list_waiting(read_board(project), "v"))
    published[link] = "answers 503"
    put(project, "brief", {**get(project, "brief"), "deadline_time": time.time() - 15 * 24 * HOUR})
    assert not final_check.watch_online(project)  # nobody judges any more


SERVER = """
import http.server, json, os, urllib.error, urllib.request

class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        text = '<meta name=viewport content="width=device-width"><h1>SafePlate</h1><button onclick="fetch(`/ask`).then(r => r.text()).then(t => document.body.append(t))">Check</button>'
        if self.path.startswith('/ask'):
            ask = urllib.request.Request(os.environ['GEMINI_BASE_URL'] + '/v1', data=b'{"menu": "Pad thai"}', headers={'content-type': 'application/json'})
            try:
                text = json.load(urllib.request.urlopen(ask))['text']
            except urllib.error.HTTPError as error:
                text = 'Sorry: ' + error.read().decode()
        self.send_response(200)
        self.send_header('content-type', 'text/html')
        self.send_header('content-length', str(len(text.encode())))
        self.end_headers()
        self.wfile.write(text.encode())

http.server.ThreadingHTTPServer(('127.0.0.1', int(os.environ['PORT'])), Page).serve_forever()
"""


def test_saved_answers_do_not_hide_a_dead_key(project, monkeypatch):  # noqa: F811
    monkeypatch.setattr(browser, "SLOW_ANSWER", 3000)
    alive = [True]

    class Api(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            body = b'{"text": "Avoid it"}' if alive[0] else b'{"error": "API key expired"}'
            self.send_response(200 if alive[0] else 401)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (project / "server.py").write_text(SERVER)
    prepare(project)
    credits.add_api(project, "Gemini API", f"http://127.0.0.1:{server.server_port}", "GEMINI_BASE_URL", 100)
    write_settings(project, {**read_settings(project), "start_command": f'"{sys.executable}" server.py'})
    save(project, "demo", {"url": f"http://localhost:{find_free_port(8950)}", "steps": [{"click": "Check"}, {"see": "Avoid it"}]})
    assert not final_check.try_real_api(project)  # this answer is saved, so the usual check would stay green
    alive[0] = False
    assert "works only with saved answers" in final_check.try_real_api(project)[0]
    put(project, "online", "https://app.example")  # there the demo asks the real API already, so we don't pay twice
    assert not final_check.try_real_api(project)
    server.shutdown()


# ---------- Late, and slow ----------

def test_people_hear_that_the_main_path_is_late(project):  # noqa: F811
    prepare(project, FIRST)
    for gone, is_late in ((20, False), (34, True)):
        put(project, "brief", {**get(project, "brief"), "started": time.time() - gone * HOUR, "deadline_time": time.time() + (48 - gone) * HOUR})
        assert any("main path still doesn't work" in item for item in list_waiting(read_board(project), "v")) == is_late
    finish_task(project, get_id(project), "works")
    assert "main path still" not in str(list_waiting(read_board(project), "v"))


def answer_after(folder, seconds):
    (folder / "index.html").write_text(
        '<meta name=viewport content="width=device-width"><h1>SafePlate</h1><label>Menu <input></label>'
        f"<button onclick=\"b.textContent='Thinking...'; setTimeout(() => document.body.append('Avoid it'), {seconds * 1000})\">Check</button><p id=b></p>")


def test_a_slow_answer_is_slow_and_not_broken(filmed, monkeypatch):  # noqa: F811
    folder, _ = filmed
    answer_after(folder, 2)
    monkeypatch.setattr(checks, "PATIENCE", 1)
    problems, _ = checks.try_demo(folder, get(folder, "demo"))
    slow = [problem for problem in problems if problem.startswith("Slow demo")]
    assert len(slow) == 2 and not any("didn't work" in problem for problem in problems) and not checks.is_broken(slow[0])


def test_the_agent_hears_about_a_silent_wait_in_the_video(filmed, capsys):  # noqa: F811
    folder, story = filmed
    answer_after(folder, 10)
    look_folder(folder).mkdir(parents=True)
    (look_folder(folder) / "index.html").write_text(LOOK)
    video.make_video(folder, story, silent=True)
    assert "This scene is silent for" in capsys.readouterr().out
