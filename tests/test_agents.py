"""These tests use messages that the real agents sent to our hook."""
import json
from pathlib import Path

import pytest

from allnighter.agents import describe_line, read_message

REAL_MESSAGES = Path(__file__).parent / "real_messages"
CODEX_SESSION = str(REAL_MESSAGES / "codex_session.jsonl")
ALL_AGENTS = ["claude", "codex", "antigravity"]


def read_real_messages(agent):
    """Pass every real message through Allnighter and keep the events it finds."""
    events = []
    for line in (REAL_MESSAGES / f"{agent}.jsonl").read_text(encoding="utf-8").splitlines():
        message = json.loads(line)
        if agent == "codex":
            message["data"]["transcript_path"] = CODEX_SESSION
        event = read_message(agent, message["event"], message["data"])
        if event:
            events.append(event)
    return events


def find(events, kind):
    return [event for event in events if event["kind"] == kind]


@pytest.mark.parametrize("agent", ALL_AGENTS)
def test_finds_the_users_request(agent):
    prompts = find(read_real_messages(agent), "prompt")

    assert "quick tool check" in prompts[0]["text"].lower()
    assert prompts[0]["agent"] == agent
    assert prompts[0]["session_id"] == "test-session"


@pytest.mark.parametrize("agent", ALL_AGENTS)
def test_finds_the_passing_test_and_the_failing_command(agent):
    commands = find(read_real_messages(agent), "command")

    assert commands[0]["text"] == "python -m unittest test_calc -v"
    assert commands[0]["passed"] is True
    assert "Ran 1 test" in commands[0]["output"]
    assert commands[1]["passed"] is False


@pytest.mark.parametrize(
    "agent, file_name",
    [("claude", "notes_claude.txt"), ("codex", "tokens.py"), ("antigravity", "notes_antigravity.txt")],
)
def test_finds_the_edited_file(agent, file_name):
    edits = find(read_real_messages(agent), "edit")

    assert edits[0]["text"].endswith(file_name)


def test_antigravitys_two_edit_tools_are_understood():
    names = [Path(edit["text"]).name for edit in find(read_real_messages("antigravity"), "edit")]
    assert names == ["notes_antigravity.txt", "tokens.py"]


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_the_final_message_is_a_claim(agent):
    assert find(read_real_messages(agent), "claim")[0]["text"] == "Done."


@pytest.mark.parametrize(
    "session_file, tool_use_id",
    [
        ("does-not-exist.jsonl", "exec-1"),  # the file is missing
        (None, "exec-1"),                    # Codex sent no file
        (CODEX_SESSION, "exec-not-there"),   # the result hasn't been written yet
    ],
)
def test_a_codex_result_we_cannot_find_is_unknown(session_file, tool_use_id):
    data = {
        "session_id": "s1",
        "transcript_path": session_file,
        "tool_use_id": tool_use_id,
        "tool_name": "Bash",
        "tool_input": {"command": "pytest"},
        "tool_response": "1 passed",
    }
    assert read_message("codex", "PostToolUse", data)["passed"] is None


def test_antigravity_final_message_comes_from_its_transcript(tmp_path):
    # Antigravity's Stop message has no final reply, but its transcript does.
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        '{"source":"MODEL","type":"GENERIC","content":"Created file."}\n'
        '{"source":"MODEL","type":"PLANNER_RESPONSE","content":"Done."}\n',
        encoding="utf-8",
    )
    data = {"conversationId": "s1", "transcriptPath": str(transcript)}

    event = read_message("antigravity", "Stop", data)

    assert event["kind"] == "claim"
    assert event["text"] == "Done."


def test_a_missing_antigravity_transcript_is_not_an_error():
    data = {"conversationId": "s1", "transcriptPath": "does-not-exist.jsonl"}
    assert read_message("antigravity", "Stop", data) is None


def test_an_interrupted_claude_command_has_an_unknown_result():
    data = {
        "session_id": "s1",
        "tool_name": "Bash",
        "tool_input": {"command": "pytest"},
        "error": "Interrupted by user",
        "is_interrupt": True,
    }
    assert read_message("claude", "PostToolUseFailure", data)["passed"] is None


def test_an_antigravity_command_without_an_exit_code_is_unknown():
    data = {
        "conversationId": "s1",
        "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
        "result": "Command is still running in the background.",
    }
    assert read_message("antigravity", "PostToolUse", data)["passed"] is None


@pytest.mark.parametrize("agent", ALL_AGENTS)
def test_unneeded_messages_are_ignored(agent):
    assert read_message(agent, "SessionStart", {}) is None


def test_every_claude_edit_tool_is_recorded():
    for tool, name in (("MultiEdit", "file_path"), ("NotebookEdit", "notebook_path")):
        event = read_message("claude", "PostToolUse", {"tool_name": tool, "tool_input": {name: "a.ipynb"}})
        assert (event["kind"], event["text"]) == ("edit", "a.ipynb")


@pytest.mark.parametrize("line, words", [
    ({"type": "assistant", "message": {"content": [{"type": "text", "text": "I read the task."}]}}, "I read the task."),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"description": "Run tests", "command": "pytest"}}]}}, "> pytest ⇒ Run tests"),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"replace_all": False, "file_path": "app.py"}}]}}, "Edit app.py"),
    ({"type": "assistant", "message": {"content": [{"type": "thinking", "thinking": "hm"}]}}, ""),
    ({"type": "user", "message": {"content": [{"type": "tool_result", "content": "1 passed"}]}}, ""),
    ({"type": "user", "message": {"content": "do the step"}}, ""),
    ({"type": "result", "result": "Done."}, ""),  # `allnighter run` says this itself
    ({"type": "item.completed", "item": {"type": "agent_message", "text": "I read the task."}}, "I read the task."),
    ({"type": "item.started", "item": {"type": "command_execution", "command": "pytest", "aggregated_output": ""}}, "> pytest"),
    ({"type": "item.completed", "item": {"type": "command_execution", "command": "pytest", "aggregated_output": "1 passed"}}, ""),  # shown when it started
    ({"type": "item.completed", "item": {"type": "file_change", "changes": [{"path": "a.py", "kind": "add"}, {"path": "b.py", "kind": "update"}]}}, "Edit a.py, b.py"),
    ({"type": "turn.completed", "usage": {"input_tokens": 1}}, ""),
    ("just text", ""), (["a list"], ""), (None, ""),
])
def test_a_person_can_read_what_a_running_agent_does(line, words):
    assert describe_line(json.dumps(line)) == words


def test_output_that_is_no_json_is_left_out():
    assert describe_line("Warning: something") == "" and describe_line("") == ""
