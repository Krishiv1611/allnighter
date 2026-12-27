import json
import socket

import pytest

from allnighter.cli import main, make_open_command
from allnighter.web import find_free_port
from tests.helpers import record


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def record_prompt(project):
    record(project, "prompt", "Add login")


def test_on_saves_the_chosen_test_command(project, capsys):
    assert main(["on", "--test", "pytest -q"]) == 0

    settings = json.loads((project / ".allnighter" / "settings.json").read_text())
    assert settings["test_commands"] == ["pytest -q"]
    assert "pytest -q" in capsys.readouterr().out


def test_on_explains_what_to_do_when_no_tests_are_found(project, capsys):
    assert main(["on"]) == 0
    assert "allnighter on --test" in capsys.readouterr().out


def test_continue_before_on_gives_a_helpful_message(project, capsys):
    assert main(["continue", "codex"]) == 1
    assert "allnighter on" in capsys.readouterr().out


def test_continue_can_write_the_handoff_without_opening_an_agent(project, capsys):
    main(["on", "--test", "pytest"])
    record_prompt(project)

    assert main(["continue", "codex", "--no-open"]) == 0
    assert "Add login" in (project / ".allnighter" / "handoff.md").read_text()


def test_continue_works_from_a_subfolder(project, monkeypatch):
    main(["on", "--test", "pytest"])
    record_prompt(project)
    (project / "src").mkdir()
    monkeypatch.chdir(project / "src")

    assert main(["continue", "codex", "--no-open"]) == 0
    assert (project / ".allnighter" / "handoff.md").exists()


def test_continue_explains_when_the_agent_is_not_installed(project, capsys, monkeypatch):
    main(["on", "--test", "pytest"])
    record_prompt(project)
    monkeypatch.setenv("PATH", "")

    assert main(["continue", "codex"]) == 1
    assert "Codex is not installed" in capsys.readouterr().out


def test_open_before_on_gives_a_helpful_message(project, capsys):
    assert main(["open", "--no-browser"]) == 1
    assert "allnighter on" in capsys.readouterr().out


def test_a_busy_port_is_skipped():
    with socket.socket() as other_program:
        other_program.bind(("127.0.0.1", 0))
        other_program.listen()
        port = other_program.getsockname()[1]
        assert find_free_port(port) > port


def test_on_says_exactly_what_happens(project, capsys):
    main(["on", "--test", "pytest", "--role", "codex=reviewer"])
    output = capsys.readouterr().out
    assert f"Allnighter is set up in {project}. Recording starts when an agent sends its first message." in output
    assert json.loads((project / ".allnighter" / "settings.json").read_text())["roles"] == {"codex": "reviewer"}


@pytest.mark.parametrize("role", ["codex", "codex=king", "word=reviewer"])
def test_a_wrong_role_is_explained(project, capsys, role):
    assert main(["on", "--role", role]) == 1
    answer = capsys.readouterr().out
    assert "--role codex=reviewer" in answer or "Choose from: builder, reviewer" in answer


@pytest.fixture
def two_tasks(project):
    main(["on", "--test", "pytest"])
    first = record(project, "prompt", "Add login", session="a")
    record(project, "edit", "login.py", session="a")
    record(project, "prompt", "Fix the footer", session="b")
    record(project, "edit", "footer.py", session="b")
    return first


def test_continue_asks_when_there_are_two_tasks(project, two_tasks, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda question: "2")

    assert main(["continue", "codex", "--no-open"]) == 0
    assert f"Continuing task {two_tasks}: Add login" in capsys.readouterr().out


def test_continue_never_guesses_without_a_person(project, two_tasks, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert main(["continue", "codex", "--no-open"]) == 1
    assert "--task" in capsys.readouterr().out


def test_continue_can_name_the_task(project, two_tasks):
    assert main(["continue", "codex", "--no-open", "--task", str(two_tasks)]) == 0
    assert "Add login" in (project / ".allnighter" / "handoff.md").read_text()


def test_continue_says_that_it_skipped_a_question(project, capsys):
    main(["on", "--test", "pytest"])
    record(project, "prompt", "Add login", session="a")
    record(project, "edit", "login.py", session="a")
    record(project, "prompt", "What does enumerate do?", session="b")

    assert main(["continue", "codex", "--no-open"]) == 0
    output = capsys.readouterr().out
    assert "Add login" in output
    assert "Skipped a newer question: What does enumerate do?" in output


def test_continue_keeps_the_role_you_saved(project):
    main(["on", "--test", "pytest", "--role", "codex=reviewer"])
    record_prompt(project)

    main(["continue", "codex", "--no-open"])
    assert "Your role is Reviewer" in (project / ".allnighter" / "handoff.md").read_text()

    main(["continue", "codex", "--no-open", "--role", "builder"])
    assert "Your role is Builder" in (project / ".allnighter" / "handoff.md").read_text()


@pytest.mark.parametrize("agent, role, expected", [
    ("claude", "builder", ["claude"]),
    ("claude", "reviewer", ["claude", "--disallowedTools=Edit,Write,NotebookEdit"]),
    ("codex", "reviewer", ["codex", "--sandbox", "read-only"]),
    ("antigravity", "reviewer", ["agy", "-i"]),
])
def test_how_each_agent_is_opened(agent, role, expected):
    command = make_open_command(expected[0], agent, 12, role, may_edit=role == "builder")
    assert command[:-1] == expected
    assert command[-1].endswith(f"This is Allnighter task 12. Your role is {role.capitalize()}.")
