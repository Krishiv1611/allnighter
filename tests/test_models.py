"""Each person can choose the model and the effort of each agent, and the defaults stay as they are."""
import json
import os
import subprocess
import sys
import time

import pytest

from allnighter import agent_model, autopilot, cli, models
from allnighter.git_tools import run_program
from allnighter.models import describe_choices, describe_models, get_choice, list_models, read_antigravity_models, read_choices, read_claude_models, read_codex_models, save_choice
from allnighter.setup_project import turn_on


@pytest.fixture
def asked(monkeypatch):
    """The questions that went to an agent, as (its command, the time it got). Every one is answered."""
    asked = []
    for module in (agent_model, autopilot, models):
        monkeypatch.setattr(module.shutil, "which", lambda program: program)
    answer = type("Result", (), {"stdout": "ready", "stderr": "", "returncode": 0})

    def stand_in(command, text, folder, timeout):
        asked.append((command, timeout))
        return answer

    monkeypatch.setattr(agent_model, "run_program", stand_in)
    monkeypatch.setattr(models, "known", {})
    return asked


def test_without_a_choice_everything_keeps_its_default():
    assert [get_choice("claude", kind) for kind in models.KINDS] == [{"effort": "high"}, {}, {"model": "sonnet"}]
    assert [get_choice("codex", kind) for kind in models.KINDS] == [get_choice("antigravity", kind) for kind in models.KINDS] == [{"effort": "high"}, {}, {"effort": "low"}]


def test_a_choice_counts_for_its_agent_and_its_kind_of_work_only(asked):
    save_choice("claude", "work", "opus", "xhigh")
    save_choice("claude", "quick", "", "low")
    save_choice("codex", "think", "gpt-6-luna")
    assert autopilot.make_command("claude", "go", "build")[0][1:5] == ["--model", "opus", "--effort", "xhigh"]
    assert autopilot.make_command("claude", "go", "plan")[0][1:4] == ["--effort", "high", "-p"]
    assert autopilot.make_command("codex", "go", "idea")[0][1:6] == ["-c", "model=gpt-6-luna", "-c", "model_reasoning_effort=high", "exec"]
    assert autopilot.make_command("codex", "go", "build")[0][1] == "exec"
    agent_model.ask_agent("claude", "Score this")
    assert asked[-1][0][1:6] == ["--model", "sonnet", "--effort", "low", "-p"], "the default model stays if only the effort is chosen"


def test_a_choice_is_tried_with_exactly_what_will_be_used(asked):
    save_choice("antigravity", "think", "gemini-helium")
    assert asked[0][0][1:5] == ["--model", "gemini-helium", "--effort", "high"]
    save_choice("antigravity", "think")
    assert len(asked) == 1 and read_choices()["antigravity"]["think"] == {}, "the default needs no test"


def test_a_choice_that_does_not_work_changes_nothing(asked, monkeypatch):
    save_choice("claude", "work", "opus")
    refusal = type("Result", (), {"stdout": "Fable 5.2 requires usage credits.", "stderr": "[a line for programmers]", "returncode": 1})
    monkeypatch.setattr(agent_model, "run_program", lambda *_: refusal)
    with pytest.raises(ValueError, match="Nothing was changed.*requires usage credits"):
        save_choice("claude", "work", "fable")
    assert get_choice("claude", "work") == {"model": "opus"}


@pytest.mark.parametrize("choice", [
    ("claude", "work", "--dangerously-skip-permissions"), ("claude", "work", "opus & calc"), ("claude", "work", "", "huge"),
    ("antigravity", "work", "", "max"), ("nobody", "work", "opus"), ("claude", "sleep", "opus"),
])
def test_names_that_could_be_something_else_are_refused(asked, choice):
    with pytest.raises(ValueError):
        save_choice(*choice)
    assert not asked and read_choices() == {}


def test_more_effort_gets_more_time(asked):
    agent_model.ask_agent("claude", "Find an idea", timeout=100, think=True)
    save_choice("claude", "think", "", "max")
    agent_model.ask_agent("claude", "Find an idea", timeout=100, think=True)
    assert [asked[0][1], asked[-1][1]] == [100, 300]


def test_antigravity_gets_a_long_question_through_its_input(monkeypatch):
    """Windows starts no program with a command of more than 32,767 characters. The question about 39 ideas was longer."""
    ran = []
    lines = [{"event": "init"}, {"event": "result", "result": {"status": "SUCCESS", "response": "KITE\n"}}]
    monkeypatch.setattr(agent_model.shutil, "which", lambda program: program)
    monkeypatch.setattr(agent_model, "run_program", lambda command, text, *_: ran.append((command, text)) or type("Result", (), {
        "stdout": "\n".join(map(json.dumps, lines)) if text else "KITE", "stderr": "", "returncode": 0}))
    question = 'Say "KITE"\n' * 3000
    assert agent_model.ask_agent("antigravity", question) == agent_model.ask_agent("antigravity", "Say KITE") == "KITE"
    (long, sent), (short, nothing) = ran
    assert json.loads(sent) == {"event": "user", "message": {"role": "user", "content": question}} and sent.count("\n") == 1
    assert long[-2:] == ["-p", ""] and len(agent_model.subprocess.list2cmdline(long)) < 2000
    assert short[-2:] == ["-p", "Say KITE"] and nothing == ""
    assert long[long.index("--settings") + 1] == short[short.index("--settings") + 1], "the same rights are denied"


def test_the_reason_of_a_failure_is_kept_when_the_question_was_long(monkeypatch):
    """Otherwise nobody notices that the usage limit is reached, and the same agent is asked again and again."""
    lines = ["7", json.dumps({"event": "result", "result": {"status": "ERROR", "error": "RESOURCE_EXHAUSTED: quota"}})]
    monkeypatch.setattr(agent_model.shutil, "which", lambda program: program)
    monkeypatch.setattr(agent_model, "run_program", lambda *_: type("Result", (), {"stdout": "\n".join(lines), "stderr": "", "returncode": 1}))
    with pytest.raises(RuntimeError, match="RESOURCE_EXHAUSTED"):
        agent_model.ask_agent("antigravity", "x" * 40_000)


def test_an_agent_that_cannot_start_does_not_stop_the_others(monkeypatch):
    def refuse(*_, **__):
        raise FileNotFoundError("[WinError 206] The filename or extension is too long")

    monkeypatch.setattr(agent_model.shutil, "which", lambda program: program)
    monkeypatch.setattr(agent_model, "run_program", refuse)
    with pytest.raises(RuntimeError, match="Antigravity couldn't be started"):
        agent_model.ask_agent("antigravity", "Score this")


def test_the_models_come_from_the_programs(asked, monkeypatch, tmp_path):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    listed = [("default", "claude-opus-5-6", "Default (recommended)"), ("opus", "claude-opus-5-6", "Opus 5.6"), ("haiku", "claude-haiku-5-5", "Haiku 5.5")]
    claude = {"type": "control_response", "response": {"response": {"models": [{"value": value, "resolvedModel": model, "displayName": name} for value, model, name in listed]}}}
    assert read_claude_models("a warning\n" + json.dumps(claude)) == [{"id": "opus", "name": "Opus 5.6", "default": True}, {"id": "haiku", "name": "Haiku 5.5", "default": False}]
    codex = json.dumps({"models": [{"slug": "gpt-6-luna", "display_name": "GPT-6-Luna", "visibility": "list"}, {"slug": "secret", "display_name": "S", "visibility": "hide"}]})
    assert read_codex_models(codex) == [{"id": "gpt-6-luna", "name": "GPT-6-Luna", "default": False}]
    (tmp_path / "config.toml").write_text('model = "gpt-6-luna"')
    assert read_codex_models(codex) == [{"id": "gpt-6-luna", "name": "GPT-6-Luna", "default": True}]
    (tmp_path / "config.toml").write_text('model = "gpt-5.5"')
    assert read_codex_models(codex)[1:] == [{"id": "gpt-5.5", "name": "GPT-5.5", "default": True}], "an older model that is no longer listed"
    listed = "Fetching available models...\ngemini-helium-high\tGemini Helium (High)\ngemini-helium-xhigh\tGemini Helium (XHigh)\ngemini-4-hydrogen-low\tGemini Hydrogen (Low)\nother-model\tOther Model\n"
    assert [(model["id"], model["name"]) for model in read_antigravity_models(listed)] == [("gemini-helium", "Gemini Helium"), ("gemini-4-hydrogen", "Gemini 4 Hydrogen"), ("other-model", "Other Model")]
    monkeypatch.setattr(models, "run_program", lambda *_: type("Result", (), {"stdout": "signed out"}))
    assert list_models("codex") == list_models("claude") == list_models("antigravity") == []
    assert [agent["id"] for agent in describe_models()["agents"]] == ["claude", "antigravity"], "Codex is left out for now"


def test_the_command_changes_one_thing_and_keeps_the_rest(asked, tmp_path, monkeypatch, capsys):
    (tmp_path / ".git").mkdir()
    turn_on(tmp_path, [], [])
    monkeypatch.chdir(tmp_path)

    def run(*words):
        monkeypatch.setattr("sys.argv", ["allnighter", "models", *words])
        return cli.main()

    run("claude", "work", "--model", "opus")
    run("claude", "work", "--effort", "medium")
    assert get_choice("claude", "work") == {"model": "opus", "effort": "medium"}
    assert "Claude Code: model opus, effort medium (your choice)" in describe_choices()
    run("claude", "work", "--default")
    assert get_choice("claude", "work") == {}


def test_one_step_can_have_its_own_model_and_effort(asked):
    save_choice("claude", "think", "opus")
    save_choice("claude", "plan", "", "max")
    assert get_choice("claude", "think", "plan") == {"model": "opus", "effort": "max"}, "what a step doesn't say comes from its kind of work"
    assert autopilot.make_command("claude", "go", "plan")[0][1:5] == ["--model", "opus", "--effort", "max"]
    assert autopilot.make_command("claude", "go", "idea")[0][1:5] == ["--model", "opus", "--effort", "high"]
    save_choice("claude", "council", "haiku")
    agent_model.ask_agent("claude", "Judge this", think=True, step="council")
    assert asked[-1][0][1:3] == ["--model", "haiku"]
    assert "only the step plan: max (your choice)" in describe_choices()
    shown = {step["id"] for stage in describe_models()["stages"] for step in stage["steps"]}
    assert shown == {*models.STEPS} and {*autopilot.TESTERS, "build", "video"} <= shown


def test_a_time_limit_also_ends_what_the_agents_program_started(tmp_path, monkeypatch):
    """npm installs Claude Code and Codex as a .cmd file that starts another program. Only the first one was ended, and we waited for the other one, all night if it hung."""
    sleep = f'"{sys.executable}" -c "import time; time.sleep(25)"'
    program = tmp_path / ("agent.cmd" if os.name == "nt" else "agent")
    program.write_text(f"@{sleep}\r\n" if os.name == "nt" else f"#!/bin/sh\n{sleep}\n")
    program.chmod(0o755)
    monkeypatch.setattr(agent_model.shutil, "which", lambda name: str(program))
    monkeypatch.setattr(models, "known", {})
    monkeypatch.setattr(models, "LIST_TIMEOUT", 1)
    start = time.time()
    with pytest.raises(RuntimeError, match="did not answer"):
        agent_model.ask_agent("claude", "Are you there?", timeout=1)
    assert list_models("claude") == []
    assert time.time() - start < 15


def test_a_program_that_never_reads_its_question_is_stopped_in_time():
    """On Python 3.13 the time limit began only after the whole question was handed over, so an agent that hung kept us waiting."""
    began = time.time()
    with pytest.raises(subprocess.TimeoutExpired):
        run_program([sys.executable, "-c", "import time; time.sleep(20)"], "x" * 200_000, None, 1)
    assert time.time() - began < 10


def test_half_an_emoji_in_a_question_is_no_problem():
    said = run_program([sys.executable, "-c", "print(len(input()))"], "a \ud83d b", None, 30)
    assert said.returncode == 0 and said.stdout.strip() == "5"
