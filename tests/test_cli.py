import json
import socket

import pytest

from lobby.cli import main
from lobby.storage import save_event


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def record_prompt(project):
    save_event(project, {
        "agent": "claude", "session_id": "s1", "kind": "prompt", "text": "Add login",
        "output": "", "passed": None, "code_version": "",
    })


def test_on_saves_the_chosen_test_command(project, capsys):
    assert main(["on", "--test", "pytest -q"]) == 0

    settings = json.loads((project / ".lobby" / "settings.json").read_text())
    assert settings["test_commands"] == ["pytest -q"]
    assert "pytest -q" in capsys.readouterr().out


def test_on_explains_what_to_do_when_no_tests_are_found(project, capsys):
    assert main(["on"]) == 0
    assert "lobby on --test" in capsys.readouterr().out


def test_continue_before_on_gives_a_helpful_message(project, capsys):
    assert main(["continue", "codex"]) == 1
    assert "lobby on" in capsys.readouterr().out


def test_continue_can_write_the_handoff_without_opening_an_agent(project, capsys):
    main(["on", "--test", "pytest"])
    record_prompt(project)

    assert main(["continue", "codex", "--no-open"]) == 0
    assert "Add login" in (project / ".lobby" / "handoff.md").read_text()


def test_continue_works_from_a_subfolder(project, monkeypatch):
    main(["on", "--test", "pytest"])
    record_prompt(project)
    (project / "src").mkdir()
    monkeypatch.chdir(project / "src")

    assert main(["continue", "codex", "--no-open"]) == 0
    assert (project / ".lobby" / "handoff.md").exists()


def test_continue_explains_when_the_agent_is_not_installed(project, capsys, monkeypatch):
    main(["on", "--test", "pytest"])
    record_prompt(project)
    monkeypatch.setenv("PATH", "")

    assert main(["continue", "codex"]) == 1
    assert "Codex is not installed" in capsys.readouterr().out


def test_open_before_on_gives_a_helpful_message(project, capsys):
    assert main(["open", "--no-browser"]) == 1
    assert "lobby on" in capsys.readouterr().out


def test_open_explains_when_the_port_is_busy(project, capsys):
    main(["on", "--test", "pytest"])
    with socket.socket() as other_program:
        other_program.bind(("127.0.0.1", 0))
        other_program.listen()
        port = other_program.getsockname()[1]

        assert main(["open", "--no-browser", "--port", str(port)]) == 1

    assert f"Port {port} is already in use" in capsys.readouterr().out
