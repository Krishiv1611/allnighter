import subprocess

import pytest

from lobby.code_version import get_code_version
from lobby.handoff import CONTINUE_PROMPT, create_handoff
from lobby.setup_project import turn_on
from lobby.storage import save_event


@pytest.fixture
def project(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "login.py").write_text("print('login')")
    turn_on(tmp_path, ["pytest"], ["claude"])
    return tmp_path


def record(project, kind, text, session="s1", agent="claude", **changes):
    event = {
        "agent": agent, "session_id": session, "kind": kind, "text": text,
        "output": "", "passed": None, "code_version": "",
    }
    event.update(changes)
    save_event(project, event)


def section(text, title):
    """Return the part of the handoff under one title."""
    return text.split(f"{title}\n")[1].split("\n\n")[0]


def test_the_goal_is_in_the_users_own_words(project):
    record(project, "prompt", "Add email login")
    record(project, "prompt", "Links should expire after 15 minutes")

    goal = section(create_handoff(project, "codex"), "GOAL")
    assert "Add email login" in goal
    assert "Links should expire after 15 minutes" in goal


def test_a_passing_test_on_the_current_code_is_proven(project):
    record(project, "prompt", "Add login")
    record(project, "command", "pytest", passed=True, code_version=get_code_version(project))

    assert "pytest" in section(create_handoff(project, "codex"), "PROVEN")


def test_editing_the_code_makes_the_proof_outdated(project):
    record(project, "prompt", "Add login")
    record(project, "command", "pytest", passed=True, code_version=get_code_version(project))
    (project / "login.py").write_text("print('changed')")

    text = create_handoff(project, "codex")
    assert "pytest" in section(text, "OUTDATED")
    assert "PROVEN\n" not in text
    assert "Run: pytest" in section(text, "START HERE")


def test_the_agents_last_message_is_only_a_claim(project):
    record(project, "prompt", "Add login")
    record(project, "claim", "Everything works perfectly.")

    assert "Everything works perfectly." in section(create_handoff(project, "codex"), "ONLY CLAIMED")


def test_failed_attempts_show_the_error_and_how_often_they_failed(project):
    record(project, "prompt", "Add login")
    for _ in range(2):
        record(project, "command", "node build.js", passed=False, output="Error: cookie not saved")

    failed = section(create_handoff(project, "codex"), "FAILED ATTEMPTS")
    assert "node build.js (failed 2 times)" in failed
    assert "Error: cookie not saved" in failed


def test_a_command_that_later_worked_is_not_a_failed_attempt(project):
    record(project, "prompt", "Add login")
    record(project, "command", "node build.js", passed=False)
    record(project, "command", "node build.js", passed=True)

    assert "FAILED ATTEMPTS\n" not in create_handoff(project, "codex")


def test_changed_files_come_from_git(project):
    record(project, "prompt", "Add login")
    assert "login.py" in section(create_handoff(project, "codex"), "CHANGED FILES")


def test_cache_files_are_not_listed_as_changes(project):
    (project / "__pycache__").mkdir()
    (project / "__pycache__" / "login.pyc").write_text("cache")
    record(project, "prompt", "Add login")

    changed = section(create_handoff(project, "codex"), "CHANGED FILES")
    assert "login.py" in changed
    assert "__pycache__" not in changed


def test_the_goal_survives_moving_to_another_agent_and_back(project):
    record(project, "prompt", "Old finished task", session="old")
    record(project, "prompt", "Add email login", session="s1")
    record(project, "prompt", CONTINUE_PROMPT, session="s2", agent="codex")
    record(project, "command", "node build.js", session="s2", agent="codex", passed=False)
    record(project, "prompt", CONTINUE_PROMPT, session="s3", agent="antigravity")

    text = create_handoff(project, "claude")
    goal = section(text, "GOAL")
    assert "Add email login" in goal
    assert "Old finished task" not in goal
    assert CONTINUE_PROMPT not in goal
    assert "node build.js" in section(text, "FAILED ATTEMPTS")


def test_the_goal_survives_when_the_user_adds_to_our_prompt(project):
    record(project, "prompt", "Add email login", session="s1")
    record(project, "prompt", CONTINUE_PROMPT + " Use short names.", session="s2", agent="codex")

    goal = section(create_handoff(project, "claude"), "GOAL")
    assert "Add email login" in goal
    assert "Use short names." in goal
    assert CONTINUE_PROMPT not in goal


def test_a_very_long_task_still_gives_a_short_handoff(project):
    for number in range(40):
        record(project, "prompt", f"request {number} " + "long text " * 300)
        record(project, "command", f"build {number}", passed=False, output="error " * 300)
    record(project, "claim", "finished " * 1000)

    text = create_handoff(project, "codex")
    assert len(text) < 6000
    assert "START HERE\n" in text
    assert "request 0" in text  # the original goal is never dropped


def test_the_next_agent_knows_it_should_finish_the_goal(project):
    # Without this, a real Codex session obeyed "leave part 2 for the next agent"
    # and stopped, because it didn't know that it was the next agent.
    record(project, "prompt", "Do part 1 and leave part 2 for the next agent")

    text = create_handoff(project, "codex")
    assert "You are the next agent" in text
    assert "Finish every part of the goal" in section(text, "START HERE")


def test_the_handoff_is_saved_as_a_file(project):
    record(project, "prompt", "Add login")
    text = create_handoff(project, "codex")
    assert (project / ".lobby" / "handoff.md").read_text(encoding="utf-8") == text


def test_nothing_recorded_gives_a_helpful_message(project):
    with pytest.raises(ValueError, match="Nothing has been recorded"):
        create_handoff(project, "codex")


def test_the_handoff_still_works_when_the_ai_summary_fails(project, monkeypatch):
    record(project, "prompt", "Add login")
    monkeypatch.setenv("PATH", "")  # now no agent can be found

    text = create_handoff(project, "codex", use_ai=True)
    assert "Add login" in section(text, "GOAL")
    assert "AI SUMMARY\n" not in text
