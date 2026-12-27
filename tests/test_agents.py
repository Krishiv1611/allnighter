"""These tests use messages that the real agents sent to our hook."""
import json
from pathlib import Path

import pytest

from lobby.agents import read_message

REAL_MESSAGES = Path(__file__).parent / "real_messages"


def read_real_messages(agent):
    """Pass every real message through Lobby and keep the events it finds."""
    events = []
    for line in (REAL_MESSAGES / f"{agent}.jsonl").read_text(encoding="utf-8").splitlines():
        message = json.loads(line)
        event = read_message(agent, message["event"], message["data"])
        if event:
            events.append(event)
    return events


def find(events, kind):
    return [event for event in events if event["kind"] == kind]


@pytest.mark.parametrize("agent", ["claude", "antigravity"])
def test_finds_the_users_request(agent):
    prompts = find(read_real_messages(agent), "prompt")

    assert prompts[0]["text"].startswith("This is a quick tool check.")
    assert prompts[0]["agent"] == agent
    assert prompts[0]["session_id"] == "test-session"


@pytest.mark.parametrize("agent", ["claude", "antigravity"])
def test_finds_the_passing_test_and_the_failing_command(agent):
    commands = find(read_real_messages(agent), "command")

    assert commands[0]["text"] == "python -m unittest test_calc -v"
    assert commands[0]["passed"] is True
    assert "Ran 1 test" in commands[0]["output"]
    assert commands[1]["passed"] is False


@pytest.mark.parametrize("agent", ["claude", "antigravity"])
def test_finds_the_edited_file(agent):
    edits = find(read_real_messages(agent), "edit")

    assert edits[0]["text"].endswith(f"notes_{agent}.txt")


def test_claude_final_message_is_a_claim():
    assert find(read_real_messages("claude"), "claim")[0]["text"] == "Done."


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


@pytest.mark.parametrize("agent", ["claude", "codex", "antigravity"])
def test_unneeded_messages_are_ignored(agent):
    assert read_message(agent, "SessionStart", {}) is None
