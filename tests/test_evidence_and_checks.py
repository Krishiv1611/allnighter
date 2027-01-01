"""Evidence, checks, the story of the video and the automatic loop."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from allnighter import autopilot, checks, evidence, final_check, fresh_eyes, video
from allnighter.board import claim, get, list_values, put, read_board, read_rows
from allnighter.browser import make_address
from allnighter.cli import main
from allnighter.hack_commands import describe_submit, make_step_text
from allnighter.hackathon import add_note, choose_idea, choose_step, finish_task, list_waiting, read_tasks, save, skip_step, take_next
from allnighter.look import look_folder, pick_directions, start_look
from allnighter.music import play, read_chord
from allnighter.own_app import answers
from allnighter.settings import set_role, write_settings
from allnighter.setup_project import turn_on
from allnighter.proof import is_test_command, result_is_clear
from allnighter.settings import find_test_commands
from allnighter.storage import read_events
from allnighter.tasks import NAMES_STEP, RUN_PROMPT, find_tasks
from allnighter.web import find_free_port
from allnighter.git_tools import git
from tests.helpers import record, run_git
from tests.test_hackathon import BRIEF, IDEA, PROPOSED, TASK, WINNERS, list_work, prepare, project  # noqa: F401 (a fixture)

SECOND = 1 / 3600  # in hours


# ---------- Evidence ----------

@pytest.mark.parametrize("pull, verified, words", [
    ({"merged": True, "merged_by": {"login": "maintainer"}}, True, "maintainer merged krish's"),
    ({"merged": True, "merged_by": {"login": "krish"}}, True, "its own author"),
    ({"merged": False, "merged_by": None}, False, "open, not merged"),
])
def test_a_pull_request_counts_only_when_merged(project, monkeypatch, pull, verified, words):
    put(project, "person/krish", {"agents": []})
    monkeypatch.setattr(evidence, "ask", lambda *_: {"user": {"login": "krish"}, "state": "open", "merged_at": "2026-01-01T00:00:00Z", **pull})
    _, result, how = evidence.add(project, "merged", "https://github.com/a/b/pull/7")
    assert result is verified and words in how


@pytest.mark.parametrize("repository, author, merged_at, verified, attached, words", [
    ("a/b", "stranger", "2098-01-01T00:00:00Z", False, True, "isn't somebody we know"),
    ("us/app", "krish", "2098-01-01T00:00:00Z", False, False, "our own repository"),
    ("a/b", "krish", "2020-01-01T00:00:00Z", False, True, "before the hackathon began"),
    ("a/b", "Krish", "2098-01-01T00:00:00Z", True, False, "maintainer merged"),
])
def test_a_pull_request_must_be_ours_new_and_for_strangers(project, monkeypatch, repository, author, merged_at, verified, attached, words):
    save(project, "brief", {**BRIEF, "begins": "2097-12-30"})
    put(project, "person/krish", {"agents": []})
    monkeypatch.setattr(evidence, "get_own_name", lambda _: "us/app")
    monkeypatch.setattr(evidence, "ask", lambda *_: {"user": {"login": author}, "merged": True, "merged_by": {"login": "maintainer"}, "state": "closed", "merged_at": merged_at})
    evidence_id, _, how = evidence.add(project, "merged", f"https://github.com/{repository}/pull/7")
    item = get(project, f"evidence/{evidence_id}")
    assert (item["verified"], item["attached"]) == (verified, attached) and words in how


def test_numbers_that_no_proof_shows_are_named(project):
    put(project, "evidence/1", {"claim": "97% of 200 menus", "how": "measured", "proof": "evidence/a.md", "verified": True})
    text = "It found 97% of the allergens, 3x faster. It took 41 parents and 200 documents. Version 2 uses GPT-4 and runs 24/7."
    assert evidence.find_unproven_numbers(project, text) == ["3x", "41 parents"]
    (project / "evidence").mkdir()
    (project / "evidence" / "a.md").write_text("Speed: 3 times faster")
    assert evidence.find_unproven_numbers(project, text) == ["41 parents"]


def test_a_file_counts_only_after_a_person_read_it(project):
    evidence_id, _, _ = evidence.add(project, "5 vets tried it", "app.py")
    saved = get(project, f"evidence/{evidence_id}")
    assert (saved["verified"], evidence.describe_state(saved)) == (False, "ATTACHED, nobody confirmed it yet")
    evidence.confirm(project, evidence_id, "asha")
    assert get(project, f"evidence/{evidence_id}")["verified"] and "asha confirmed" in get(project, f"evidence/{evidence_id}")["how"]
    assert evidence.check_proof(project, "missing.md")[0] is False
    with pytest.raises(ValueError, match="nothing to confirm"):
        evidence.confirm(project, "nothing", "asha")


def test_a_file_that_judges_cannot_open_is_refused(project):
    (project.parent / "outside.txt").write_text("x")
    for place in ("../outside.txt", ".allnighter/settings.json"):
        with pytest.raises(ValueError, match="Judges can't open"):
            evidence.add(project, "users liked it", place)


def test_a_repeated_run_that_hangs_has_failed(project, monkeypatch):
    monkeypatch.setattr(evidence, "HANGS", 0.3)
    evidence_id, how = evidence.run_long(project, "answers", [sys.executable, "-c", "import time; time.sleep(60)"], 1.5 * SECOND, 0.1)
    assert get(project, f"evidence/{evidence_id}")["verified"] is False and "0 of" in how


@pytest.mark.parametrize("code, every, verified, words", [
    ("import time; time.sleep(60)", 0, True, "without stopping"),
    ("import sys; sys.exit(3)", 0, False, "exit code 3"),
    ("pass", 0.1, True, "runs passed"),
    ("import sys; sys.exit(1)", 0.1, False, "0 of"),
])
def test_a_long_run_records_what_really_happened(project, code, every, verified, words):
    evidence_id, how = evidence.run_long(project, "runs", [sys.executable, "-c", code], 1.5 * SECOND, every)
    saved = get(project, f"evidence/{evidence_id}")
    assert saved["verified"] is verified and words in how, how


@pytest.mark.parametrize("claim, hours, is_fine", [
    ("Ran alone for 6 hours without a crash", SECOND, False), ("A 6-hour run", 5.9, False), ("Up for 2 days", 9, False), ("Ran 90 minutes", 1, False),
    ("Ran alone for 6 hours", 6, True), ("Ran 90 minutes", 1.5, True), ("Ran 20 minutes", 0.333333, True), ("Answers 500 questions without a crash", SECOND, True), ("Works in 3 hospitals", SECOND, True),
])
def test_a_run_must_last_as_long_as_its_claim_says(claim, hours, is_fine):
    if is_fine:
        return evidence.check_time(claim, hours)
    with pytest.raises(ValueError, match="change the claim"):
        evidence.check_time(claim, hours)


def test_no_run_needs_a_laptop_for_longer_than_ten_hours(project):
    with pytest.raises(ValueError, match="several shorter runs"):
        evidence.run_long(project, "Ran alone for 48 hours", [sys.executable, "-c", "open('started.txt', 'w')"], 48)
    assert not (project / "started.txt").exists()
    evidence.check_time("Ran alone for 10 hours", 10)


def test_a_claim_of_hours_is_refused_before_the_run_starts(project):
    with pytest.raises(ValueError, match="6 hours"):
        evidence.run_long(project, "Ran alone for 6 hours", [sys.executable, "-c", "open('started.txt', 'w')"], SECOND)
    assert not (project / "started.txt").exists() and not list_values(read_board(project), "evidence")


def test_a_run_that_was_stopped_early_is_not_proof(project, monkeypatch):
    def press_ctrl_c(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(evidence.time, "sleep", press_ctrl_c)
    with pytest.raises(KeyboardInterrupt):
        evidence.run_long(project, "runs", [sys.executable, "-c", "import time; time.sleep(60)"], 1)
    assert [item["verified"] for item in list_values(read_board(project), "evidence").values()] == [False]


def test_the_command_after_two_dashes_is_run(project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    assert main(["evidence", "run", "works", "--hours", str(SECOND), "--every", "0.1", "--", sys.executable, "-c", "pass"]) == 0
    assert "runs passed" in capsys.readouterr().out


# ---------- Tests in every part of a project ----------

def test_tests_in_subfolders_and_other_tools_are_found(tmp_path):
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "package.json").write_text('{"scripts": {"test": "vitest"}, "devDependencies": {"vitest": "1"}}')
    (tmp_path / "backend" / "tests").mkdir(parents=True)
    (tmp_path / "backend" / "tests" / "test_a.py").write_text("")
    commands = find_test_commands(tmp_path)
    for command in ("cd frontend && npm test", "pnpm --filter web test", "npx vitest run", "yarn run test", "npm --prefix frontend test", "cd backend && pytest -q"):
        assert is_test_command(command, commands) and result_is_clear(command, commands), command
    for command in ("npx vitest list", "npm run build", "pnpm install", "npx vitest --help"):
        assert not is_test_command(command, commands), command


# ---------- Checks ----------

def test_checks_find_broken_tests_and_leaked_keys(project):
    (project / "tests").mkdir()
    (project / "tests" / "test_app.py").write_text("def test_app():\n    assert 1 == 2\n")
    (project / "config.py").write_text("KEY = 'sk-abcdefghijklmnopqrstuvwxyz'\n")
    result = checks.run_checks(project)
    text = checks.describe_checks(result)
    assert "assert 1 == 2" in text and "config.py contains a secret and isn't ignored by Git: line 1." in text and "Missing license" in text
    assert "sk-abc" not in text
    assert sum("pytest" in problem for problem in result["problems"]) == 1  # the tests folder isn't its own project


def test_only_a_repair_that_did_not_help_counts_as_a_try(project):
    """A real agent checked 3 times while it built, and its small problem was given up before anyone tried to repair it."""
    prepare(project, TASK)
    finish_task(project, take_next(project, "me", "claude")[1]["id"], "works")
    for text in ("x = 2\n", "x = 3\n", "x = 4\n"):  # its own checks while it works
        (project / "app.py").write_text(text)
        assert checks.run_checks(project)["tries"]["Missing license"] == 1
    assert take_next(project, "me", "claude")[0] == "fix"
    time.sleep(0.02)  # Windows' clock moves in steps
    assert checks.run_checks(project)["tries"]["Missing license"] == 2
    time.sleep(0.02)
    (project / "LICENSE").write_text("MIT")
    assert "Missing license" not in checks.run_checks(project)["tries"]


def test_nothing_passes_silently(project):
    prepare(project)
    result = checks.run_checks(project)
    assert any("I found no tests" in text for text in result["skipped"])
    assert any(text.startswith("No demo is saved") for text in result["problems"])


def test_a_stopped_app_is_a_plain_problem(project):
    prepare(project)
    save(project, "demo", {"url": "http://localhost:3999", "steps": [{"click": "Go"}, {"see": "Done"}]})
    result = checks.run_checks(project)
    assert any("Demo: nothing answers at http://localhost:3999" in text for text in result["problems"])
    assert "only works on a laptop" in result["person"][0]
    assert "I couldn't read the project's design" in start_look(project, different=True)


def test_the_check_starts_the_app_and_stops_it_again(project):
    pytest.importorskip("playwright")
    port = find_free_port(8980)
    write_settings(project, {"start_command": f'"{sys.executable}" -c "import http.server, os; http.server.test(http.server.SimpleHTTPRequestHandler, port=int(os.environ[\'PORT\']))"'})
    (project / "index.html").write_text("<h1>Hello</h1>")
    save(project, "demo", {"url": f"http://localhost:{port}", "starts_alone": True, "steps": [{"see": "Hello"}]})
    result = checks.run_checks(project)
    assert "the demo, on a computer and on a phone" in result["passed"], result
    assert not answers(f"http://localhost:{port}")


def test_a_product_that_needs_a_camera_can_be_checked(project):
    """Nobody could test or film a product that begins with a camera."""
    pytest.importorskip("playwright")
    port = find_free_port(8990)
    write_settings(project, {"start_command": f'"{sys.executable}" -c "import http.server, os; http.server.test(http.server.SimpleHTTPRequestHandler, port=int(os.environ[\'PORT\']))"'})
    (project / "index.html").write_text("""<meta name="viewport" content="width=device-width"><h1>Sign</h1><video id="v" width="200" autoplay muted></video><p id="said"></p><script>
        navigator.mediaDevices.getUserMedia({video: true, audio: true}).then((stream) => { v.srcObject = stream; v.onplaying = () => { said.textContent = "Camera on"; }; }, (error) => { said.textContent = error.name; });
    </script>""")
    save(project, "demo", {"url": f"http://localhost:{port}", "starts_alone": True, "steps": [{"see": "Camera on"}]})
    result = checks.run_checks(project)
    assert "the demo, on a computer and on a phone" in result["passed"], result


@pytest.mark.skipif(os.name != "nt", reason="only Windows needs taskkill")
def test_a_program_ends_with_its_children_when_taskkill_hangs(tmp_path, monkeypatch):
    """In an agent's sandbox taskkill never ended, and Autopilot stood still for 45 minutes."""
    from allnighter import git_tools

    waits = "import time; time.sleep(60)"
    code = f"import subprocess, sys; child = subprocess.Popen([sys.executable, '-c', '{waits}']); print(child.pid, flush=True); child.wait()"
    other = subprocess.Popen([sys.executable, "-c", waits])
    process = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    child = int(process.stdout.readline())
    assert child in git_tools.list_started(process.pid) and other.pid not in git_tools.list_started(process.pid)

    def hang(command, timeout, **_):
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(git_tools.subprocess, "run", hang)
    git_tools.stop(process)
    monkeypatch.undo()
    for _ in range(50):
        if child not in [int(line.split(",")[1].strip('"')) for line in subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout.splitlines() if line.count(",") > 1]:
            break
        time.sleep(0.1)
    else:
        pytest.fail("the child goes on")
    assert other.poll() is None, "nobody else's program ends"
    other.kill()


def test_a_test_that_never_ends_is_stopped(project, monkeypatch):
    monkeypatch.setattr(checks, "COMMAND_TIMEOUT", 1)
    started = time.time()
    endless = f'"{sys.executable}" -c "import subprocess, sys; subprocess.run([sys.executable, \'-c\', \'import time; time.sleep(60)\'])"'
    assert "didn't finish" in checks.run_command(project, endless)
    assert time.time() - started < 15  # also the program that it had started


def test_our_private_plan_is_never_published(project):
    run_git(project, "init", "-q")
    turn_on(project, ["pytest"], [])
    run_git(project, "add", "-A")
    assert checks.find_leaks(project) == []
    run_git(project, "add", "-f", ".allnighter/settings.json")
    assert "private plan" in checks.find_leaks(project)[0]


# ---------- What a judge gets ----------

@pytest.fixture
def published(project, monkeypatch, tmp_path_factory):
    """A committed project whose GitHub is a local folder. Returns the statuses of links that don't work."""
    prepare(project)
    github = tmp_path_factory.mktemp("github")
    run_git(github, "init", "-q", "--bare", "-b", "main")
    run_git(project, "init", "-q", "-b", "main")
    run_git(project, "remote", "add", "origin", str(github))
    (project / ".allnighter" / ".gitignore").write_text("*\n")
    (project / "test_app.py").write_text("import app\n\ndef test_app():\n    assert app.x == 1\n")
    (project / "README.md").write_text("# SafePlate\n[the code](app.py) and [help](#help)\n")
    commit_all(project)
    run_git(project, "push", "-q", "origin", "main")
    broken = {}
    monkeypatch.setattr(final_check, "get_own_name", lambda _: "us/app")
    monkeypatch.setattr(final_check, "open_link", lambda link: broken.get(link, ""))
    return broken


def commit_all(project):
    run_git(project, "add", "-A")
    run_git(project, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-q", "-m", "work")


def test_a_project_that_strangers_can_use_passes(project, published):
    assert final_check.run_final_check(project)["problems"] == []


def test_the_links_that_opened_are_remembered(project, published):
    put(project, "submission", {"must": {"video": "https://youtu.be/x", "demo": "https://app.example"}, "text": ""})
    published["https://youtu.be/x"] = "isn't a video on YouTube"
    assert final_check.run_final_check(project)["opened"] == ["https://app.example"]


def test_a_fresh_copy_runs_the_persons_own_test_command(project, published, monkeypatch, capfd):
    # Without downloading anything
    monkeypatch.setattr(final_check, "install", lambda _, folder: checks.run_command(folder, [sys.executable, "-m", "venv", "--without-pip", ".venv"]))
    (project / ".allnighter" / "settings.json").write_text(json.dumps({"test_commands": ["python show.py"]}))
    (project / "show.py").write_text("import sys\nassert '.venv' in sys.prefix, sys.prefix\n")
    (project / "requirements.txt").write_text("")
    (project / "docs").mkdir()
    (project / "docs" / "a.md").write_text("x")
    commit_all(project)
    run_git(project, "push", "-q", "origin", "main")
    assert final_check.run_final_check(project)["problems"] == []
    said = capfd.readouterr().out
    assert "python show.py, in the fresh copy" in said and "copy of docs" not in said


def test_a_judge_finds_what_only_works_on_our_laptop(project, published):
    put(project, "submission", {"must": {"demo": "http://localhost:3000"}, "text": "Video: https://youtu.be/x."})
    published.update({"https://github.com/us/app": "answers 404", "https://youtu.be/x": "answers 401"})
    (project / "helper.py").write_text("y = 1\n")
    (project / "app.py").write_text("import helper\nx = helper.y\n")
    run_git(project, "add", "app.py")
    run_git(project, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-q", "-m", "forgot the helper")
    text = final_check.describe_final(final_check.run_final_check(project))
    for words in ("1 changed files aren't committed, such as helper.py", "Make it public", "isn't the code of this laptop",
                  "http://localhost:3000 only works on this laptop", "https://youtu.be/x answers 401", "In a fresh copy, python -m pytest -q fails"):
        assert words in text, text


def test_what_a_reader_of_the_readme_would_find_broken(project, published):
    (project / "README.md").write_text(
        "![screen](docs/screen.png) [app](./app.py) [demo](https://demo.example) [local](http://localhost:3000)\n"
        '<img src="logo.png">\n```\ngit clone https://github.com/x/y\n[no link](here.png)\n```\nTODO: team\n')
    problems, links = final_check.check_readme(project)
    assert [words for words in ("docs/screen.png", "logo.png", "TODO") if not any(words in problem for problem in problems)] == []
    assert len(problems) == 3 and links == ["https://demo.example"]
    result = final_check.run_final_check(project)
    assert len(result["repairable"]) == 3 and "https://demo.example" not in str(result["repairable"])


@pytest.mark.parametrize("status, words", [(200, ""), (400, "isn't a video"), (404, "isn't a video"), (401, "answers 401")])
def test_a_missing_youtube_video_is_noticed(monkeypatch, status, words):
    asked = []
    monkeypatch.setattr(final_check.httpx, "get", lambda address, **_: asked.append(address) or SimpleNamespace(status_code=status))
    assert words in final_check.open_link("https://youtu.be/abc?t=1") and bool(words) == bool(final_check.open_link("https://youtu.be/abc"))
    assert asked[0].startswith("https://www.youtube.com/oembed?") and "youtu.be%2Fabc" in asked[0]


@pytest.mark.parametrize("address", ["http://localhost:PORT", "https://example..com/", "https://a b.com:x/"])
def test_an_address_that_is_none_is_a_plain_problem(project, address):
    """A README said http://localhost:PORT, and the last check ended with an error of its own, again and again until the night was over."""
    from allnighter.evidence import check_proof
    from allnighter.explore import find_real_address
    from allnighter.own_app import answers
    from allnighter.sources import download

    assert "can't be reached" in final_check.open_link(address)
    assert check_proof(project, address)[0] is False
    assert not answers(address)
    with pytest.raises(ValueError, match="couldn't be reached"):
        download(address)
    assert find_real_address(address + "/grounding-api-redirect").startswith(address)


def test_a_click_finds_the_button_and_a_text_that_was_there_proves_nothing(project):
    pytest.importorskip("playwright")
    (project / "index.html").write_text(
        "<title>x</title><h1>Try it</h1><p>Results</p><button style='display:none'>Try it</button>"
        "<button onclick=\"document.querySelector('p').after('It is safe')\">Try it</button>")
    (project / ".allnighter" / "check").mkdir()
    demo = {"url": (project / "index.html").as_uri(), "steps": [{"click": "Try it"}, {"see": "It is safe"}]}
    assert checks.try_demo(project, demo) == ([], [])
    problems, weak = checks.try_demo(project, {**demo, "steps": [{"click": "Try it"}, {"see": "Results"}]})
    assert len(problems) == 1 and "Results" in problems[0] and "proves nothing" in problems[0] and weak == []


def test_buttons_outside_of_the_demo_are_clicked_too(project):
    pytest.importorskip("playwright")
    (project / "index.html").write_text(
        "<title>x</title><style>button:focus{outline:4px solid red}</style><p>Hello</p>"
        "<button>Export</button><button onclick=\"document.querySelector('p').textContent='Hi'\">Greet</button>"
        "<button onclick=\"alert('ok')\">Explain</button><button onclick=\"location.hash='more'\">More</button>"
        "<button>Delete all</button><button disabled>Later</button><button onclick=\"document.querySelector('input').focus()\">Search</button><input>")
    (project / ".allnighter" / "check").mkdir()
    problems, weak = checks.try_demo(project, {"url": (project / "index.html").as_uri(), "steps": [{"see": "Hello"}]})
    assert len(problems) == 1 and '"Export" does nothing' in problems[0]
    assert weak == []


# ---------- Fresh eyes ----------

SEEN = json.dumps({"what": "An app about food", "who": "unclear", "confused": "the word triage", "weaknesses": [{"problem": "No example", "fix": "Show a menu at the start"}]})


def test_what_a_stranger_finds_in_the_product_becomes_a_task(project, monkeypatch):
    prepare(project, TASK)
    (project / ".allnighter" / "check").mkdir()
    for name in ("desktop", "phone"):
        (project / ".allnighter" / "check" / f"{name}.png").write_bytes(b"x")
    asked = []
    monkeypatch.setattr("allnighter.agent_model.ask_agent", lambda agent, question, pictures, **_: asked.append((question, [path.name for path in pictures])) or SEEN)
    what, seen = fresh_eyes.look_with_fresh_eyes(project, "codex")
    assert what == "app" and asked[0][1] == ["desktop.png", "phone.png"] and "Impact" in asked[0][0]
    assert list_work(project)[-1]["kind"] in ("fix", "feature") and any(task["title"] == "Show a menu at the start" for task in list_work(project))
    assert "unclear" in fresh_eyes.describe_eyes(what, seen)


def test_pictures_on_another_laptop_hold_up_nobody(project):
    prepare(project)
    put(project, "video", {"time": 1})
    with pytest.raises(ValueError, match="aren't on this laptop"):
        fresh_eyes.look_with_fresh_eyes(project, "claude")
    assert choose_step({**read_board(project), "submission": {}}, "v", ["evidence", "rank"]) != "eyes"


def test_the_work_of_teammates_is_joined_before_a_check(project, capsys):
    run_git(project, "init", "-q", "-b", "main")
    (project / ".allnighter" / ".gitignore").write_text("*\n")
    commit_all(project)
    run_git(project, "config", "user.name", "a"), run_git(project, "config", "user.email", "a@example.com")
    prepare(project)

    def finish_elsewhere(friend, name, text):
        run_git(project, "checkout", "-q", "-b", friend)
        (project / name).write_text(text)
        commit_all(project)
        put(project, f"task/{friend}", {**TASK, "order": 1, "status": "done", "by": friend, "time": 1, "commit": git(project, "rev-parse", "HEAD").strip()})
        run_git(project, "checkout", "-q", "main")

    finish_elsewhere("krish", "api.py", "new = 1\n")
    finish_elsewhere("asha", "app.py", "x = 3\n")
    (project / "app.py").write_text("x = 2\n")
    autopilot.join_team_work(project, "me")
    assert (project / "api.py").exists() and (project / "app.py").read_text() == "x = 2\n"  # we are in the middle of something, in another file
    assert git(project, "status", "--porcelain").split() == ["M", "app.py"], "what we changed stays open, and nobody commits it for us"
    commit_all(project)
    autopilot.join_team_work(project, "me")
    said = capsys.readouterr().out
    assert (project / "api.py").exists() and (project / "app.py").read_text() == "x = 2\n" and "Joined krish's" in said and "same lines" in said
    assert not git(project, "status", "--porcelain").strip()


def test_a_merge_that_a_person_is_solving_stays(project):
    """Git refuses a second merge, and undoing that one would throw away what they have solved so far."""
    run_git(project, "init", "-q", "-b", "main")
    (project / ".allnighter" / ".gitignore").write_text("*\n")
    run_git(project, "config", "user.name", "a"), run_git(project, "config", "user.email", "a@example.com")
    commit_all(project)
    prepare(project)
    for friend, name in (("krish", "app.py"), ("asha", "api.py")):
        run_git(project, "checkout", "-q", "-b", friend, "main")
        (project / name).write_text(f"{friend} = 1\n")
        commit_all(project)
    put(project, "task/asha", {**TASK, "order": 1, "status": "done", "by": "asha", "time": 1, "commit": git(project, "rev-parse", "HEAD").strip()})
    run_git(project, "checkout", "-q", "main")
    (project / "app.py").write_text("ours = 1\n")
    commit_all(project)
    assert autopilot.run_git(project, "merge", "--no-edit", "krish") is None
    (project / "app.py").write_text("ours = 1\nkrish = 1\n")
    autopilot.join_team_work(project, "me")
    assert (project / "app.py").read_text() == "ours = 1\nkrish = 1\n" and git(project, "rev-parse", "--verify", "MERGE_HEAD")


def test_build_and_test_use_the_projects_package_manager(project):
    (project / "web").mkdir()
    (project / "pnpm-lock.yaml").write_text("")
    (project / "web" / "package.json").write_text('{"scripts": {"build": "x", "test": "y"}}')
    (project / "package.json").write_text('{"scripts": {"test": "echo \\"Error: no test specified\\" && exit 1"}}')
    assert checks.find_commands(project) == [(project / "web", ["pnpm", "run", "build"]), (project / "web", ["pnpm", "run", "test"])]


@pytest.mark.parametrize("place, expected", [
    ("/", "https://us.github.io/app"), ("/help", "https://us.github.io/app/help"), ("https://x.example/a", "https://x.example/a"),
])
def test_a_demo_inside_a_folder_stays_there(place, expected):
    assert make_address("https://us.github.io/app", place) == expected


# ---------- The story ----------

def scene(part, say, show="card", **details):
    return {"part": part, "say": say, "show": show, "headline": "x", **details}


def make_story():
    return [
        scene("hook", "Your daughter is allergic and the menu is silent."),
        scene("demo", "Paste the menu and see at once which dishes to avoid tonight. " * 3, "demo", steps=[{"wait": 1}], covers=["menu check"]),
        scene("limits", "Two allergens today, more next."),
        scene("close", "SafePlate."),
    ]


def find_problems(project, scenes, **story):
    return " ".join(video.check_story(project, {"scenes": scenes, **story}, read_board(project)))


def test_a_good_story_passes(project):
    prepare(project)
    assert find_problems(project, make_story()) == ""


STYLE = [
    (lambda scenes: scenes.insert(1, scene("feature", "word " * 26)), "Show the real product"),
    (lambda scenes: scenes.pop(2), "exactly one limits scene"),
    (lambda scenes: scenes[1].update(covers=[]), "No scene covers: Menu check"),
    (lambda scenes: scenes[0].update(say="word " * 30), "hook of at most 22 words"),
]


@pytest.mark.parametrize("change, words", STYLE)
def test_weak_storytelling_needs_a_reason(project, change, words):
    prepare(project)
    scenes = make_story()
    change(scenes)
    assert words in find_problems(project, scenes)
    assert find_problems(project, scenes, on_purpose="a silent film") == ""


@pytest.mark.parametrize("change, words", [
    (lambda scenes: scenes[1].update(say="word " * 600), "are allowed"),
    (lambda scenes: scenes.insert(2, scene("feature", "It ran.", number="6 h", evidence="nope")), "isn't verified"),
    (lambda scenes: scenes.insert(2, scene("feature", "It ran.", number="6 h")), "shows a result"),
    (lambda scenes: scenes.insert(2, scene("evidence", "It ran.")), "shows a result"),
    (lambda scenes: scenes.insert(2, scene("feature", "See.", "image", file="missing.png")), "there is no file missing.png"),
    (lambda scenes: scenes[1].pop("steps"), 'needs "steps"'),
    (lambda scenes: scenes.pop(1), "No scene shows the real product"),
])
def test_no_reason_excuses_a_false_claim(project, change, words):
    prepare(project)
    scenes = make_story()
    change(scenes)
    assert words in find_problems(project, scenes, on_purpose="because")


def test_captions_follow_sentences_and_keep_punctuation():
    words = [(0, 1, "Skip"), (1, 2, "it"), (2, 3, "Eat"), (3, 4, "fish"), (4, 5, "or"), (5, 6, "rice"), (6, 7, "today"), (7, 8, "ok")]
    captions = video.make_captions(video.add_punctuation(words, "Skip it. Eat fish, or rice today ok!"))
    assert [" ".join(word for _, word in caption["words"]) for caption in captions] == ["Skip it.", "Eat fish, or rice today", "ok!"]
    assert (captions[0]["start"], captions[0]["end"]) == (0, 2) and captions[-1]["end"] == pytest.approx(8.2)


# ---------- The look ----------

LOOK = """<!doctype html><link rel="stylesheet" href="design.css"><body style="margin:0;background:var(--accent)"><script>
window.draw = (scene) => {
  if (scene.show === "demo") { document.body.innerHTML = '<img data-product style="width:50vw">'; return; }
  if (scene.show !== "card") throw new Error("unknown kind " + scene.show);
  const text = document.createElement("p");
  text.textContent = scene.headline;
  document.body.append(text);
};
window.frame = (time) => { document.body.style.opacity = Math.min(1, 0.5 + time); };
</script></body>"""


@pytest.fixture
def filmed(project):
    """A project with a page to record, a look of its own and a short story."""
    pytest.importorskip("playwright")
    if shutil.which("ffmpeg") is None:
        pytest.skip("needs ffmpeg")
    prepare(project)
    page = project / "index.html"
    page.write_text('<style>body{background:#f3f8f4;color:#222}button{background:#12663b;color:#fff;border-radius:7px;padding:20px 60px}</style>'
                    '<label>Menu <input></label><button onclick="document.body.append(\'Avoid it\')">Check</button>')
    save(project, "demo", {"url": page.as_uri(), "steps": [{"click": "Check"}, {"see": "Avoid it"}]})
    scenes = make_story()
    scenes[1].update(say="Paste the menu, and see at once what to avoid tonight.", steps=[{"type": "Pad thai", "into": "Menu"}, {"click": "Check"}, {"see": "Avoid it"}])
    scenes[2]["say"] = "More next."
    return project, {"scenes": scenes}


def test_the_look_takes_the_projects_own_design(filmed):
    project, _ = filmed
    text = start_look(project, different=False)
    design = (look_folder(project) / "design.css").read_text()
    assert "--accent: #12663b" in design and "--background: #f3f8f4" in design and "--radius: 7px" in design
    assert "feel like a part of the product" in text
    (look_folder(project) / "index.html").write_text("mine")
    start_look(project, different=True)
    assert (look_folder(project) / "index.html").read_text() == "mine"  # an agent's design is never replaced


def test_different_directions_have_nothing_in_common():
    directions = pick_directions()
    for part in ("world", "layout", "motion", "captions"):
        assert len({direction[part] for direction in directions}) == 3


def test_a_whole_video_is_built_with_its_own_look_and_size(filmed):
    project, story = filmed
    start_look(project, different=False)
    (look_folder(project) / "index.html").write_text(LOOK)
    file, seconds = video.make_video(project, {**story, "size": [540, 960], "music": {"tempo": 120}}, silent=True)
    assert file.stat().st_size > 10_000 and 8 < seconds < 40
    shape = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(file)], capture_output=True, text=True)
    assert shape.stdout.strip().strip(",") == "540,960"
    assert "Paste the menu, and see" in (file.parent / "captions.srt").read_text()
    assert get(project, "video")["silent"] is True and "free to use" in get(project, "video")["music"]
    volume = subprocess.run(["ffmpeg", "-i", str(file), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    assert -40 < float(re.search(r"mean_volume: (\S+) dB", volume)[1]) < -10  # there is music, and it isn't too loud


def test_the_preview_finds_text_that_is_cut_off(filmed):
    project, story = filmed
    look_folder(project).mkdir(parents=True)
    (look_folder(project) / "index.html").write_text(LOOK.replace('document.createElement("p")', 'Object.assign(document.createElement("p"), {style: "position:absolute;left:95vw;white-space:nowrap;font-size:90px"})'))
    story["scenes"][0]["headline"] = "a very long headline"
    put(project, "brief", {**get(project, "brief"), "ai_judges": "yes"})
    picture, hints = video.make_preview(project, story)
    assert picture.exists() and hints == ['Scene 1: "a very long headline" is cut off by the edge', "The video never mentions: Impact (a criterion), Quality (a criterion)"]


def test_a_mistake_in_the_look_is_explained(filmed):
    project, story = filmed
    with pytest.raises(ValueError, match="allnighter look"):
        video.make_preview(project, story)
    look_folder(project).mkdir(parents=True)
    (look_folder(project) / "index.html").write_text(LOOK)
    story["scenes"][0]["show"] = "hologram"
    with pytest.raises(ValueError, match="unknown kind hologram"):
        video.make_preview(project, story)


# ---------- Music ----------

@pytest.mark.parametrize("music, words", [
    ({"chords": ["H"]}, "isn't a chord"), ({"tempo": 500}, "from 40 to 180"), ({"sounds": ["kazoo"]}, "Unknown sounds: kazoo"),
    ({"file": "song.mp3"}, "There is no music file"), ({"file": "app.py"}, "Say why we may use this music"), ("jazz", "Write the music as"),
])
def test_wrong_music_is_explained(project, music, words):
    (project / "app.py").write_text("x = 1")
    prepare(project)
    assert words in find_problems(project, make_story(), music=music)


def test_two_projects_do_not_sound_the_same(tmp_path):
    first, again, other = [play(tmp_path / f"{number}.wav", {}, seed).read_bytes() for number, seed in enumerate(["SafePlate", "SafePlate", "Orbit"])]
    assert first == again and first != other
    assert len(first) > 32_000


def test_chords_become_notes():
    assert read_chord("C") == [48, 52, 55] and read_chord("F#m7") == [54, 57, 61, 64] and read_chord("Bb") == [58, 62, 65]


# ---------- The automatic loop ----------

@pytest.mark.parametrize("output, expected", [
    ('{"result": "done", "usage": {"input_tokens": 10, "cache_creation_input_tokens": 5, "cache_read_input_tokens": 900, "output_tokens": 2}}', (17, "done")),
    ('{"type":"thread.started"}\n{"type":"item.completed","item":{"type":"agent_message","text":"done"}}\n'
     '{"type":"turn.completed","usage":{"input_tokens":24763,"cached_input_tokens":24448,"output_tokens":122}}', (437, "done")),
    ('{"status": "SUCCESS", "response": "done", "usage": {"input_tokens": 20941, "output_tokens": 1354, "cache_read_tokens": 35130, "total_tokens": 22295}}', (22295, "done")),
    ("no json at all", (0, "")),
])
def test_the_tokens_of_all_three_agents_are_counted(output, expected):
    assert autopilot.read_result(output) == expected


@pytest.fixture
def loop(project, monkeypatch):
    """A project with one task. Set loop["agent"] to what an agent does."""
    prepare(project, TASK)
    calls = {"names": [], "agent": lambda name: {"tokens": 10, "answer": "ok", "out_of_usage": False}}

    def run_agent(_, name, skip, step, title):
        calls["title"] = title
        calls["names"].append(name)
        calls["skip"] = skip
        return calls["agent"](name)

    monkeypatch.setattr(autopilot, "run_agent", run_agent)
    monkeypatch.setattr(autopilot, "run_checks", lambda project: put(project, "check", {"code_version": "never", "problems": []}) or {"passed": [], "problems": [], "skipped": [], "person": [], "pictures": []})
    calls["run"] = lambda **changes: autopilot.run(project, ["claude", "codex"], "me", **{"rounds": 10, "hours": 1, "max_tokens": 1000, **changes})
    return calls


def test_the_loop_leaves_a_task_that_nobody_touches_to_a_person(project, loop):
    assert "always outdated" in loop["run"]()  # and here the check never fits the code, so it doesn't go on for ever either
    assert loop["names"] == ["claude", "codex"]
    assert [task["by_hand"] for task in list_work(project)] == [True]


def test_the_loop_stops_when_nothing_changes(project, monkeypatch):
    save(project, "brief", BRIEF)
    skip_step(project, "adopt")
    put(project, "rivals", [])
    put(project, "longlist", [])
    save(project, "winners", WINNERS)
    names = []
    monkeypatch.setattr(autopilot, "run_agent", lambda _, name, *_rest: names.append(name) or {"tokens": 1, "answer": "ok", "out_of_usage": False})
    assert "changed nothing" in autopilot.run(project, ["claude", "codex", "antigravity"], "me", 10, 1, 1000)
    assert names == ["claude", "codex", "antigravity"]  # each agent gets a try


def test_an_agent_that_crashes_leaves_the_work_to_the_others(project, loop):
    broken = {"tokens": 0, "answer": "not signed in", "failed": True, "out_of_usage": False}
    loop["agent"] = lambda name: broken if name == "claude" else put(project, "demo", len(loop["names"])) or {"tokens": 1, "answer": "ok", "out_of_usage": False}
    loop["run"](rounds=3)
    assert loop["names"] == ["claude", "codex", "codex"]


def test_one_step_that_failed_says_so(project, loop, monkeypatch, capsys):
    monkeypatch.chdir(project)
    monkeypatch.setattr("allnighter.hack_commands.list_installed_agents", lambda: ["claude"])
    loop["agent"] = lambda name: {"tokens": 3, "answer": "You've hit your session limit", "failed": True, "out_of_usage": True}
    assert main(["run", "--rounds", "1", "--agents", "claude"]) == 1
    assert capsys.readouterr().out.strip().splitlines()[-1] == "Claude Code didn't finish: You've hit your session limit"
    assert get(project, "usage/me/claude") == 3  # what it used still counts


def test_one_step_that_worked_ends_with_the_agents_own_words(project, loop, monkeypatch, capsys):
    monkeypatch.chdir(project)
    add_note(project, "x")
    assert any(task.get("by_hand") for task in read_tasks(read_board(project)).values())  # a person has something to do, but that is no result of this step
    loop["agent"] = lambda name: put(project, "demo", 1) or {"tokens": 3, "answer": "The menu check works.", "failed": False, "out_of_usage": False}
    assert main(["run", "--rounds", "1", "--agents", "claude"]) == 0
    assert "The menu check works." in capsys.readouterr().out.strip().splitlines()[-1]


def test_one_step_that_saved_nothing_is_not_called_finished(project, loop):
    loop["agent"] = lambda name: {"tokens": 3, "answer": "Which database do you want?", "failed": False, "out_of_usage": False}
    with pytest.raises(ValueError, match="saved nothing, so this step is still open. It said: Which database"):
        loop["run"](rounds=1)


def test_the_team_reads_which_step_was_finished(project, loop, monkeypatch):
    monkeypatch.setattr(autopilot, "choose_free_step", lambda *_: ("fix", ""))
    monkeypatch.setattr(autopilot, "take_next", lambda *_, **__: ("fix", None, ""))
    loop["agent"] = lambda name: {"tokens": 1, "answer": "Nothing to do", "failed": False, "out_of_usage": False}
    with pytest.raises(ValueError):
        loop["run"](rounds=1)
    assert get(project, "did/me/fix") is None, "it changed nothing"
    loop["agent"] = lambda name: put(project, "demo", 1) or {"tokens": 1, "answer": "The login works again", "failed": False, "out_of_usage": False}
    loop["run"](rounds=1)
    assert get(project, "did/me/fix") == {"agent": loop["names"][-1], "said": "The login works again"}


def test_one_question_that_nobody_answered_says_so(project, loop, monkeypatch):
    monkeypatch.setattr(autopilot, "choose_free_step", lambda *_: ("eyes", ""))
    monkeypatch.setattr(autopilot, "take_next", lambda *_, **__: ("eyes", None, ""))
    monkeypatch.setattr(autopilot, "look_with_fresh_eyes", lambda *_: (_ for _ in ()).throw(RuntimeError("not signed in")))
    with pytest.raises(ValueError, match="not signed in"):
        loop["run"](rounds=1)


def test_an_agent_that_crashed_does_not_look_busy(project, loop):
    put(project, "active/me/claude", True)
    put(project, "active/me/app", True)
    loop["agent"] = lambda name: put(project, "demo", 1) or {"tokens": 1, "answer": "ok", "out_of_usage": False}
    loop["run"](rounds=1)
    assert not get(project, "active/me/claude") and get(project, "active/me/app")


@pytest.fixture
def clock(monkeypatch):
    """Hours pass in no time. Every look at the clock is a little later than the last one, as in real life."""
    clock = {"now": time.time()}
    monkeypatch.setattr(autopilot.time, "time", lambda: clock.update(now=clock["now"] + 0.001) or clock["now"])
    monkeypatch.setattr(autopilot.time, "sleep", lambda seconds: clock.update(now=clock["now"] + max(seconds, 1)))
    return clock


def test_building_does_not_wait_for_a_plan_for_proof(project, loop):
    put(project, "proof_plan", None)
    loop["agent"] = lambda name: put(project, "demo", 1) or {"tokens": 1, "answer": "ok", "out_of_usage": False}
    loop["run"](rounds=1, skip=("evidence", "name"))
    assert loop["title"] == TASK["title"] and {"evidence", "name"} <= loop["skip"]


def test_an_outage_does_not_end_the_night(project, loop, clock, monkeypatch):
    """The internet is gone for a while. Nobody gives up on the step, and the work goes on afterwards."""
    back = clock["now"] + 20 * 60
    monkeypatch.setattr(autopilot, "can_answer", lambda _: clock["now"] >= back)

    def agent(name):
        clock["now"] += 60
        if clock["now"] < back:
            return {"tokens": 0, "answer": "connection error", "failed": True, "out_of_usage": False}
        take_next(project, "me", name)
        return {"tokens": 600, "answer": "ok", "out_of_usage": False}

    loop["agent"] = agent
    assert "token limit" in loop["run"](hours=8) and clock["now"] > back


def test_the_loop_waits_for_a_teammate_without_a_session(project, loop, monkeypatch):
    task_id = next(key for key, task in read_tasks(read_board(project)).items() if task["kind"] != "submit")
    claim(project, f"claim/{task_id}", "krish/claude", 60)
    looks = []
    monkeypatch.setattr(autopilot, "fetch_everything", lambda _: looks.append(1) or len(looks) == 3 and finish_task(project, task_id, "works"))
    monkeypatch.setattr(autopilot, "LOOK_AGAIN", 0)
    assert "krish/claude is already doing" in loop["run"](rounds=1) and loop["names"] == []
    loop["run"](rounds=1 + 1)
    assert len(looks) == 3 and not any(name for name in loop["names"][:-1])


def test_a_task_that_always_takes_too_long_is_set_aside(project, loop, clock):

    def agent(name):
        take_next(project, "me", name)
        clock["now"] += 45 * 60
        return {"tokens": 100, "answer": "It didn't finish in 45 minutes.", "failed": True, "out_of_usage": False}

    loop["agent"] = agent
    loop["run"](rounds=2, hours=8)
    assert [task["by_hand"] for task in list_work(project)] == [True]


def test_a_task_that_gets_further_each_time_stays_with_the_agents(project, loop, clock):
    """The main path can need more than two sessions. What an earlier one noted has to stay."""
    task_id = next(name for name, task in read_tasks(read_board(project)).items() if task["title"] == TASK["title"])
    put(project, f"task/{task_id}", {**get(project, f"task/{task_id}"), "notes": "Use the camera."})

    def agent(name):
        take_next(project, "me", name)
        put(project, "demo", len(loop["names"]))
        return {"tokens": 100, "answer": "The camera works, the rest is open.", "out_of_usage": False}

    loop["agent"] = agent
    loop["run"](rounds=4, hours=8)
    assert [task.get("by_hand", False) for task in list_work(project)] == [False]
    loop["run"](rounds=5, hours=8)
    assert [(task["by_hand"], task["notes"].startswith("Use the camera.")) for task in list_work(project)] == [(True, True)]


def test_a_night_goes_on_after_many_errors_but_not_longer_than_agreed(project, loop, monkeypatch, clock):
    monkeypatch.setattr(autopilot, "get_code_version", lambda _: (_ for _ in ()).throw(PermissionError("locked")))
    begin = clock["now"]
    with pytest.raises(PermissionError):
        loop["run"](hours=6)
    assert 6 * 3600 <= clock["now"] - begin < 7 * 3600


def test_an_error_of_our_own_does_not_end_the_night(project, loop, monkeypatch):
    errors = iter([PermissionError("locked"), PermissionError("locked")])

    def get_version(_):
        for error in errors:
            raise error
        return "v1"

    monkeypatch.setattr(autopilot, "LOOK_AGAIN", 0)
    monkeypatch.setattr(autopilot, "get_code_version", get_version)
    assert "always outdated" in loop["run"]() and loop["names"] == ["claude", "codex"]


def test_only_one_run_works_in_a_folder(project, loop):
    assert "Nothing is running" in autopilot.stop_running(project)
    with autopilot.only_one(project):
        with pytest.raises(ValueError, match="already working"):
            loop["run"]()
        assert "a few seconds" in autopilot.stop_running(project)
        assert autopilot.stop_file(project).exists()
    loop["agent"] = lambda name: autopilot.stop_file(project).touch() or {"tokens": 1, "answer": "ok", "out_of_usage": False}
    assert "you asked for it" in loop["run"]() and len(loop["names"]) == 1


def test_a_program_that_is_left_running_does_not_hold_up_the_work(project, monkeypatch):
    """The agent ends at once, but the server that it started goes on for 20 seconds."""
    (project / "agent.py").write_text(
        "import json, subprocess, sys\nsubprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])\nprint(json.dumps({'result': 'ok', 'usage': {'input_tokens': 7}}))")
    monkeypatch.setattr(autopilot, "make_command", lambda agent, prompt, step: ([sys.executable, "agent.py"], prompt))
    started = time.time()
    assert autopilot.run_agent(project, "claude", set()) == {"taken": False, "tokens": 7, "answer": "ok", "failed": False, "slept": 0, "trouble": "", "out_of_usage": False, "cut": False}
    assert checks.run_command(project, [sys.executable, "agent.py"]) == "" and time.time() - started < 15


def run_stand_in(project, monkeypatch, code, title="Main path"):
    """A small program in the agent's place. Returns (what run_agent says, the prompt that the program got)."""
    (project / "agent.py").write_text(f"import json, sys, time\nopen('prompt.txt', 'w').write(sys.stdin.read())\n{code}\n")
    monkeypatch.setattr(autopilot, "make_command", lambda agent, prompt, step: ([sys.executable, "agent.py"], prompt))
    result = autopilot.run_agent(project, "claude", set(), "build", title)
    return result, (project / "prompt.txt").read_text()


def test_an_agent_is_told_the_name_of_its_step(project, loop, monkeypatch):
    with pytest.raises(ValueError, match="saved nothing"):
        loop["run"](rounds=1)
    assert loop["title"] == TASK["title"]
    monkeypatch.undo()
    _, prompt = run_stand_in(project, monkeypatch, "print(json.dumps({'result': 'ok'}))", "Save two allergies")
    record(project, "prompt", prompt)
    assert find_tasks(read_events(project))[0]["goal"] == "Save two allergies"


def test_a_person_sees_what_the_agent_does_while_it_works(project, monkeypatch):
    """The stand-in ends well only if its first line was shown before it went on."""
    said = []

    def show(text, **_):
        said.append(text)
        if "menu" in text:
            (project / "seen.txt").touch()

    monkeypatch.setattr("builtins.print", show)
    result, _ = run_stand_in(project, monkeypatch, f"""
import os
def say(text): print(json.dumps({{"type": "assistant", "message": {{"content": [{{"type": "text", "text": text}}]}}}}), flush=True)
say("I read the menu")
end = time.time() + 15
while not os.path.exists("seen.txt") and time.time() < end: time.sleep(0.05)
sys.stdout.write('{{"type": "assistant", "message": {{"content": [{{"type": "tool_use", "name": "Edit", ')  # half a line
sys.stdout.flush()
time.sleep(0.6)
print('"input": {{"file_path": ' + json.dumps(os.path.join(os.getcwd(), "app.py")) + '}}}}]}}}}')
print(json.dumps({{"type": "result", "result": "seen" if os.path.exists("seen.txt") else "nobody saw it", "usage": {{"input_tokens": 7}}}}))""")
    assert result == {"taken": False, "tokens": 7, "answer": "seen", "failed": False, "slept": 0, "trouble": "", "out_of_usage": False, "cut": False}
    assert said == ["  I read the menu", "  Edit app.py"]


def test_words_in_a_tests_output_are_no_usage_limit(project, monkeypatch):
    code = """print(json.dumps({"type": "user", "text": "test_login: usage limit reached " + "x" * 3000}))
print(json.dumps({"type": "result", "result": "The internet is gone."})); sys.exit(1)"""
    result, _ = run_stand_in(project, monkeypatch, code)
    assert result["failed"] and not result["out_of_usage"]
    result, _ = run_stand_in(project, monkeypatch, code.replace("The internet is gone.", "You've hit your usage limit"))
    assert result["out_of_usage"]


@pytest.mark.parametrize("events, is_told", [
    ([("edit", "app.py")], True),
    ([("edit", "app.py"), ("claim", "I couldn't finish it.")], True),  # the task is still open, so its next agent needs to know
    ([], False),  # nothing was done
])
def test_the_next_agent_goes_on_where_the_last_one_stopped(project, events, is_told):
    prepare(project, TASK)
    number = record(project, "prompt", f"{RUN_PROMPT}: allnighter next claude\n{NAMES_STEP}{TASK['title']}")
    for kind, text in events:
        record(project, kind, text)
    text = make_step_text(project, "codex")
    assert (f"Read .allnighter/tasks/{number}.md" in text) is is_told
    assert (project / ".allnighter" / "tasks" / f"{number}.md").exists() is is_told


def test_the_loop_stops_at_the_token_limit(project, loop):
    loop["agent"] = lambda name: put(project, "demo", name) or {"tokens": 600, "answer": "ok", "out_of_usage": False}
    assert "token limit" in loop["run"]()
    assert get(project, "usage/me/claude") == 600


def test_an_agent_that_reached_its_limit_rests(project, loop):
    loop["agent"] = lambda name: {"tokens": 0, "answer": "usage limit", "out_of_usage": True} if name == "claude" else (
        put(project, "demo", len(loop["names"])) or {"tokens": 1, "answer": "ok", "out_of_usage": False})
    loop["run"](rounds=3)
    assert loop["names"] == ["claude", "codex", "codex"]


def test_a_step_is_free_again_when_its_agent_ends(project, loop):
    claim(project, "claim/other", "krish/codex", 60)
    loop["agent"] = lambda name: take_next(project, "me", name) and {"tokens": 1, "answer": "ok", "out_of_usage": False}
    with pytest.raises(ValueError, match="saved nothing, so this step is still open. It said: ok"):
        loop["run"](rounds=1)
    claims = {key: value for key, value in read_board(project).items() if key.startswith("claim/")}
    assert len(claims) == 2 and claims.pop("claim/other") == "krish/codex" and set(claims.values()) == {""}
    assert take_next(project, "krish", "codex")[1]["title"] == TASK["title"]


def test_an_agent_that_may_not_edit_gets_no_steps(project, loop):
    set_role(project, "claude", "reviewer")
    loop["run"]()
    assert set(loop["names"]) == {"codex"}
    set_role(project, "codex", "reviewer")
    with pytest.raises(ValueError, match="none of these agents may edit"):
        loop["run"]()


def test_an_agent_reads_the_hackathon_once_its_page_is_saved(project, monkeypatch):
    calls = []
    monkeypatch.setattr(autopilot, "run_agent", lambda project, agent, *_: calls.append(agent) or save(project, "brief", BRIEF) and {"tokens": 1, "answer": "ok", "out_of_usage": False})
    assert "Give me the hackathon's page" in autopilot.run(project, ["claude"], "me", 1, 1, 1000) and calls == []
    (project / ".allnighter" / "sources").mkdir()
    (project / ".allnighter" / "sources" / "page.txt").write_text("rules")
    autopilot.run(project, ["claude"], "me", 1, 1, 1000)
    assert calls == ["claude"]


def test_only_an_agent_that_can_use_github_leads_the_hunt(project, monkeypatch):
    calls = []
    monkeypatch.setattr(autopilot, "run_agent", lambda project, agent, *_: calls.append(agent) or {"tokens": 1, "answer": "ok", "out_of_usage": False})
    monkeypatch.setattr(autopilot, "scan", lambda _: calls.append("scan"))
    save(project, "brief", BRIEF)
    skip_step(project, "adopt")
    with pytest.raises(ValueError, match="Claude Code ended, but saved nothing"):
        autopilot.run(project, ["codex", "claude"], "me", 1, 1, 1000)
    assert calls == ["claude"]
    with pytest.raises(ValueError, match="Claude Code or Antigravity must lead"):
        autopilot.run(project, ["codex"], "me", 1, 1, 1000)
    calls.clear()
    autopilot.run(project, ["codex"], "me", 2, 1, 1000)
    assert calls[:2] == ["scan", "codex"], "the night goes on with the next step"


def test_a_person_chooses_the_idea(project, monkeypatch, clock, capsys):
    save(project, "brief", BRIEF)
    skip_step(project, "adopt")
    put(project, "rivals", [])
    save(project, "winners", WINNERS)
    save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other"}])
    put(project, "answered", 1)
    monkeypatch.setattr(autopilot, "run_agent", lambda *_: pytest.fail("no agent may choose the idea"))
    monkeypatch.setattr("allnighter.agent_model.ask_agent", lambda agent, question, **_: json.dumps(
        {number: {"scores": {"Impact": 9, "Quality": 4}, "loses": "ten others built it", "test_first": "read a menu"} for number in "12"}))
    assert "1 hours are over" in autopilot.run(project, ["claude"], "me", 5, 1, 1000)
    assert capsys.readouterr().out.count("Choosing the idea is your decision") == 1, "it waits, and says so once"
    assert "your decision" in autopilot.run(project, ["claude"], "me", 1, 1, 1000), "a single step has nothing to wait for"
    assert "idea" not in read_board(project)
    assert get(project, "council")["Other"]["total"] == 70.0 and "ten others built it" in make_step_text(project, "claude")
    choose_idea(project, "other", "Asha")
    assert get(project, "idea")["council"][0]["test_first"] == "read a menu"  # the plan starts with the riskiest part
    assert get(project, "idea")["name"] == "Other" and get(project, "idea")["approved_by"] == "Asha"


def test_a_task_that_nobody_can_finish_is_left_to_a_person(project, loop):
    save(project, "tasks", [{**TASK, "title": "second"}])

    def agent(name):
        task = take_next(project, "me", name)[1]
        if task["title"] == "second":
            finish_task(project, task["id"], "works")
        else:
            add_note(project, "I can't do this without an account")
        return {"tokens": 1, "answer": "I need an account", "out_of_usage": False}

    loop["agent"] = agent
    loop["run"](rounds=3)
    tasks = list_work(project)
    assert {task["title"]: (task["status"], task.get("by_hand", False)) for task in tasks} == {"Main path": ("open", True), "second": ("done", False)}
    assert "I need an account" in next(task["notes"] for task in tasks if task.get("by_hand"))


@pytest.mark.parametrize("hours_left", [3, 40])
def test_a_night_where_everything_fails_still_ends_with_a_video_and_a_submission(project, loop, monkeypatch, hours_left, clock):
    """The check never passes, no judge has usage left, and nobody is there to help."""
    put(project, "brief", {**get(project, "brief"), "started": time.time() - 30 * 3600, "deadline_time": time.time() + hours_left * 3600})
    versions = iter(range(1000))
    now = {"version": "v0"}
    monkeypatch.setattr(autopilot, "get_code_version", lambda _: now["version"])
    monkeypatch.setattr("allnighter.hackathon.get_code_version", lambda _: now["version"])

    def run_checks(project):
        problems = ["npm test failed: always"]
        put(project, "check", {"code_version": now["version"], "problems": problems, "tries": checks.count_tries(read_rows(project), problems)})
        return {"passed": [], "problems": problems, "skipped": [], "pictures": []}

    def agent(name):
        step, task, _ = take_next(project, "me", name, skip=loop["skip"])
        if task:
            finish_task(project, task["id"], "works")
        elif step in ("video", "submit"):
            put(project, {"video": "video", "submit": "submission"}[step], {"must": dict.fromkeys(get(project, "brief")["must"], "yes, see the README"), "code_version": now["version"]})
        now["version"] = f"v{next(versions)}"
        return {"tokens": 1, "answer": "ok", "out_of_usage": False}

    loop["agent"] = agent
    monkeypatch.setattr(autopilot, "run_checks", run_checks)
    monkeypatch.setattr(autopilot, "rank", lambda *_: (_ for _ in ()).throw(ValueError("Write a README first.")))
    put(project, "proof_plan", None)  # and the agents never save proof, bugs or a judgement
    monkeypatch.setattr(autopilot, "run_final_check", lambda project: put(project, "final", {"code_version": now["version"], "problems": []}) or {"problems": []})
    said = loop["run"](rounds=90)
    assert "it isn't ready" in said and "jury" in said, "nobody submits it because we said that everything is ready"
    board = read_board(project)
    assert "video" in board and "submission" in board
    assert any("npm test failed" in item for item in list_waiting({**board, "final": {}}, now["version"]))  # nobody hides what is broken


@pytest.mark.parametrize("words, expected", [
    ("You've hit your session limit", True), ("You've hit your weekly limit", True), ("Claude usage limit reached", True), ('{"status": 429}', True),
    ("Your credit balance is too low", True), ("SyntaxError: line 429", False),
])
def test_a_used_up_limit_is_recognised(words, expected):
    assert bool(autopilot.OUT_OF_USAGE.search(words)) is expected


# ---------- The link that judges open ----------

def test_the_live_link_belongs_into_the_readme_and_the_answers(project, monkeypatch):
    """The demo keeps its address on the laptop, because the checks must try the newest code and not what is online."""
    monkeypatch.setattr(final_check, "open_link", lambda link: "")
    prepare(project)
    put(project, "demo", {"url": "http://localhost:3000", "steps": []})
    put(project, "check", {"code_version": "v", "problems": [], "person": [f"{checks.ONLY_HERE}: http://localhost:3000. Put the project online"]})
    assert any("only works on a laptop" in text for text in list_waiting(read_board(project), "v"))
    with pytest.raises(ValueError, match="Only this laptop"):
        final_check.save_online(project, "http://127.0.0.1:3000")
    put(project, "final", {"code_version": "v", "problems": []})
    assert final_check.save_online(project, "menu.example.app") == "Saved. A stranger can open it."
    assert get(project, "final") is None, "the last look didn't know this link, so somebody has to look again"
    put(project, "final", {"code_version": "v", "problems": []})
    final_check.save_online(project, "https://menu.example.app")
    assert get(project, "final"), "nothing is new"
    board = read_board(project)
    assert not any("only works on a laptop" in text for text in list_waiting(board, "v")) and board["demo"]["url"] == "http://localhost:3000"
    assert "The live link, for the README and the form: https://menu.example.app" in describe_submit(project, board)

    (project / "README.md").write_text("# Menu\n[Try it](https://menu.example.app/)")
    assert final_check.check_links(project)[0] == [], "nothing is written for the form yet"
    put(project, "submission", {"text": "Our answers", "must": {}})
    assert [problem for problem in final_check.check_links(project)[0] if problem.startswith(final_check.REPAIRABLE)] == [
        "Judges can't find the live project: its link https://menu.example.app must be in the README and in the answers for the form"]
    put(project, "submission", {"text": "Our answers", "must": {"live demo": "https://menu.example.app"}})
    assert final_check.check_links(project) == ([], ["https://menu.example.app", "https://menu.example.app/"])
