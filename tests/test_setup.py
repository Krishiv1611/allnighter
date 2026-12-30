import json
import subprocess
import threading

import pytest

from allnighter.settings import find_project, find_test_commands, get_test_commands, read_settings, write_settings
from allnighter.setup_project import turn_on
from allnighter.team_sync import write_json

ALL_AGENTS = ["claude", "codex", "antigravity"]


@pytest.fixture
def project(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_every_agent_is_connected(project):
    turn_on(project, ["pytest"], ALL_AGENTS)

    claude = read_json(project / ".claude" / "settings.local.json")
    codex = read_json(project / ".codex" / "hooks.json")
    antigravity = read_json(project / ".agents" / "hooks.json")

    assert claude["hooks"]["Stop"][0]["hooks"][0]["command"].replace('"', "").endswith("allnighter/hook.py claude Stop")
    assert codex["hooks"]["Stop"][0]["hooks"][0]["command"].replace('"', "").endswith("allnighter/hook.py codex Stop")
    # Antigravity groups its tool hooks, but lists its other hooks directly.
    assert antigravity["allnighter"]["PostToolUse"][0]["matcher"] == "*"
    assert antigravity["allnighter"]["Stop"][0]["command"].replace('"', "").endswith("allnighter/hook.py antigravity Stop")


def test_the_hook_starts_without_loading_installed_packages(project):
    # -S makes Python start much faster, and -P ignores files in the user's project.
    turn_on(project, ["pytest"], ["claude"])
    settings = read_json(project / ".claude" / "settings.local.json")
    assert " -S -P " in settings["hooks"]["Stop"][0]["hooks"][0]["command"]


def test_only_the_chosen_agents_are_connected(project):
    turn_on(project, ["pytest"], ["claude"])

    assert not (project / ".codex").exists()
    assert not (project / ".agents").exists()


def test_settings_are_saved(project):
    turn_on(project, ["pytest", "npm test"], ["claude"])
    assert read_settings(project)["test_commands"] == ["pytest", "npm test"]


def test_running_it_again_keeps_earlier_choices(project):
    turn_on(project, ["npm test"], ["claude"], {"codex": "reviewer"})
    turn_on(project, None, ["claude"])
    assert read_settings(project) == {"test_commands": ["npm test"], "roles": {"codex": "reviewer"}, "start_command": "", "agents": [], "apis": {}, "hackathon": "", "join": {}, "quiet": False, "remind_me": True, "autopilot": {}}


def test_tests_added_later_are_found(project):
    turn_on(project, None, ["claude"])
    assert get_test_commands(project) == []
    (project / "test_app.py").write_text("import unittest")
    assert "python -m unittest" in get_test_commands(project)


def test_a_project_inside_another_one_does_not_use_its_record(project):
    turn_on(project, ["pytest"], ["claude"])
    inner = project / "libraries" / "inner"
    inner.mkdir(parents=True)
    assert find_project(inner) == project.resolve()

    subprocess.run(["git", "init", "-q"], cwd=inner, check=True)
    assert find_project(inner) is None


def test_only_edit_tools_ask_for_permission(project):
    turn_on(project, ["pytest"], ALL_AGENTS)
    claude = read_json(project / ".claude" / "settings.local.json")
    antigravity = read_json(project / ".agents" / "hooks.json")
    assert "Edit" in claude["hooks"]["PreToolUse"][0]["matcher"]
    assert "Bash" not in claude["hooks"]["PreToolUse"][0]["matcher"]
    assert "write" in antigravity["allnighter"]["PreToolUse"][0]["matcher"]


def test_the_users_own_hooks_survive_running_twice(project):
    my_hook = {"hooks": [{"type": "command", "command": "my-own-hook"}]}
    path = project / ".claude" / "settings.local.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"model": "sonnet", "hooks": {"Stop": [my_hook]}}))

    turn_on(project, ["pytest"], ["claude"])
    turn_on(project, ["pytest"], ["claude"])

    settings = read_json(path)
    assert settings["model"] == "sonnet"
    assert settings["hooks"]["Stop"][0] == my_hook
    assert len(settings["hooks"]["Stop"]) == 2  # mine, and one from Allnighter


def test_a_broken_settings_file_is_left_alone(project):
    path = project / ".codex" / "hooks.json"
    path.parent.mkdir()
    path.write_text("{ broken")

    with pytest.raises(ValueError, match="hooks.json"):
        turn_on(project, ["pytest"], ALL_AGENTS)

    assert path.read_text() == "{ broken"
    assert not (project / ".claude").exists()  # nothing was half-finished


def test_allnighter_files_stay_out_of_git(project):
    turn_on(project, ["pytest"], ALL_AGENTS)

    status = subprocess.run(["git", "status", "--short"], cwd=project, capture_output=True, text=True)
    assert status.stdout == ""


@pytest.mark.parametrize(
    "file_name, content, expected",
    [
        ("package.json", '{"scripts": {"test": "jest"}}', "npm test"),
        ("package.json", '{"scripts": {}}', None),
        ("pyproject.toml", "[tool.pytest.ini_options]", "pytest"),
        ("test_app.py", "import unittest", "python -m unittest"),
        ("go.mod", "module app", "go test"),
    ],
)
def test_finds_the_projects_test_commands(tmp_path, file_name, content, expected):
    (tmp_path / file_name).write_text(content)
    commands = find_test_commands(tmp_path)
    assert (expected in commands) if expected else (commands == [])


def test_every_agent_gets_the_same_skill_outside_git(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    turn_on(tmp_path, ["pytest"], ALL_AGENTS)
    skills = [tmp_path / name / "skills" / "allnighter" / "SKILL.md" for name in (".claude", ".agents")]
    assert skills[0].read_text(encoding="utf-8") == skills[1].read_text(encoding="utf-8") != ""
    status = subprocess.run(["git", "status", "--porcelain"], cwd=tmp_path, capture_output=True, text=True)
    assert status.stdout == ""


def test_hooks_from_the_time_as_lobby_are_replaced(tmp_path):
    old = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python C:/x/lobby/hook.py claude Stop"}]}]}}
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.local.json").write_text(json.dumps(old))
    turn_on(tmp_path, ["pytest"], ["claude"])
    text = (tmp_path / ".claude" / "settings.local.json").read_text()
    assert "lobby/hook.py" not in text and "allnighter/hook.py" in text


def test_a_file_that_somebody_reads_right_now_is_written_a_moment_later(tmp_path):
    """Windows refuses to replace an open file. Then the button on the page failed, or the team's exchange stopped."""
    path = tmp_path / "team_state.json"
    path.write_text("{}")
    reader = open(path)
    threading.Timer(0.4, reader.close).start()
    write_json(path, {"problem": ""})
    write_settings(tmp_path, {"roles": {"codex": "reviewer"}})
    assert json.loads(path.read_text()) == {"problem": ""} and read_settings(tmp_path)["roles"] == {"codex": "reviewer"}
    assert [file.name for file in tmp_path.rglob("*") if file.is_file()] == ["team_state.json", "settings.json"]


def test_nobody_reads_half_of_the_settings(tmp_path):
    """A hook that starts while a role is saved found an empty file, and lost what its agent did."""
    problems, is_over = [], threading.Event()
    settings = read_settings(tmp_path)
    write_settings(tmp_path, settings)

    def read():
        while not is_over.is_set():
            try:
                read_settings(tmp_path)
            except (ValueError, OSError) as error:  # Windows refuses to read a file while it is swapped
                problems.append(error)

    reader = threading.Thread(target=read)
    reader.start()
    for number in range(150):
        write_settings(tmp_path, {**settings, "roles": {"codex": f"role{number}"}})
    is_over.set()
    reader.join()
    assert problems == [] and read_settings(tmp_path)["roles"] == {"codex": "role149"}
