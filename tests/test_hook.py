"""These tests start the hook as a separate program, like a real agent does."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from allnighter.storage import read_events

REAL_MESSAGES = Path(__file__).parent / "real_messages"
HOOK_FILE = Path(__file__).parent.parent / "allnighter" / "hook.py"


@pytest.fixture
def project(tmp_path):
    (tmp_path / ".allnighter").mkdir()
    settings = {"test_commands": ["python -m unittest"]}
    (tmp_path / ".allnighter" / "settings.json").write_text(json.dumps(settings))
    (tmp_path / "app.py").write_text("print('hello')")
    return tmp_path


def run_hook(agent, event_name, text, folder):
    return subprocess.run(
        [sys.executable, "-S", "-P", str(HOOK_FILE), agent, event_name],
        input=text.encode("utf-8"),
        cwd=folder,
        capture_output=True,
    )


def send_real_messages(agent, project):
    for line in (REAL_MESSAGES / f"{agent}.jsonl").read_text(encoding="utf-8").splitlines():
        message = json.loads(line)
        message["data"]["cwd"] = str(project)
        result = run_hook(agent, message["event"], json.dumps(message["data"]), project)
        assert result.returncode == 0
        assert result.stderr == b""


def test_a_real_claude_session_is_recorded(project):
    send_real_messages("claude", project)

    kinds = [event["kind"] for event in read_events(project)]
    assert kinds == ["prompt", "command", "command", "edit", "claim"]


def test_antigravity_repeats_its_prompt_but_we_save_it_once(project):
    send_real_messages("antigravity", project)

    kinds = [event["kind"] for event in read_events(project)]
    assert kinds == ["prompt", "command", "command", "edit", "edit"]


def test_a_request_with_a_password_in_it_is_saved_once_too(project):
    """We hide the password before saving. So the repeated request looked like a new one, and each of them began a new task."""
    message = {"conversationId": "c1", "cwd": str(project), "invocationNum": 0, "lastUserInput": "Log in with password: hunter22"}
    for _ in range(3):
        assert run_hook("antigravity", "PreInvocation", json.dumps(message), project).returncode == 0
    assert [event["text"] for event in read_events(project)] == ["Log in with password: [hidden]"]


def test_only_test_commands_get_a_code_version(project):
    send_real_messages("claude", project)

    commands = [event for event in read_events(project) if event["kind"] == "command"]
    assert commands[0]["code_version"] != ""  # the unittest command
    assert commands[1]["code_version"] == ""  # the command that isn't a test


def test_the_hook_finds_the_project_from_a_subfolder(project):
    (project / "src").mkdir()
    message = {"session_id": "s1", "prompt": "hello", "cwd": str(project / "src")}

    run_hook("claude", "UserPromptSubmit", json.dumps(message), project / "src")

    assert read_events(project)[0]["text"] == "hello"


@pytest.mark.parametrize("bad_input", ["this is not json", "", "[]", '{"tool_name": "Bash"}'])
def test_bad_input_never_breaks_the_agent(project, bad_input):
    result = run_hook("claude", "PostToolUse", bad_input, project)

    assert result.returncode == 0
    assert result.stdout == b""
    assert result.stderr == b""
    assert (project / ".allnighter" / "errors.log").exists()


def test_nothing_happens_in_a_project_without_allnighter(tmp_path):
    message = {"session_id": "s1", "prompt": "hello", "cwd": str(tmp_path)}

    result = run_hook("claude", "UserPromptSubmit", json.dumps(message), tmp_path)

    assert result.returncode == 0
    assert list(tmp_path.iterdir()) == []


def test_antigravity_always_gets_json_back(project):
    assert json.loads(run_hook("antigravity", "Stop", "not json", project).stdout) == {}


def test_the_hook_does_not_load_langgraph():
    code = "import sys, allnighter.hook; print('langgraph' in sys.modules or 'langchain_core' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.stdout.strip() == "False"
