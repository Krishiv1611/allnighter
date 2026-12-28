"""Each person can choose the model and the effort of each agent, and the defaults stay as they are."""
import json

import pytest

from allnighter import agent_model, autopilot, cli, models
from allnighter.models import describe_choices, describe_models, get_choice, list_models, read_antigravity_models, read_choices, read_claude_models, read_codex_models, save_choice
from allnighter.setup_project import turn_on


@pytest.fixture
def asked(monkeypatch):
    """The questions that went to an agent, as (its command, the time it got). Every one is answered."""
    asked = []
    for module in (agent_model, autopilot, models):
        monkeypatch.setattr(module.shutil, "which", lambda program: program)
    answer = type("Result", (), {"stdout": "ready", "stderr": "", "returncode": 0})
    run = agent_model.subprocess.run

    def stand_in(command, timeout=None, **options):
        if command[0] == "git":
            return run(command, timeout=timeout, **options)
        asked.append((command, timeout))
        return answer

    monkeypatch.setattr(agent_model.subprocess, "run", stand_in)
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
    monkeypatch.setattr(agent_model.subprocess, "run", lambda *_, **__: refusal)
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
    monkeypatch.setattr(models.subprocess, "run", lambda *_, **__: type("Result", (), {"stdout": "signed out"}))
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
