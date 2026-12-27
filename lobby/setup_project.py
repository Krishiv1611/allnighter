"""`lobby on`: connect the agents to a project."""
import json
import sys
from pathlib import Path

from lobby.agents import AGENTS
from lobby.code_version import run_git

HOOK_FILE = Path(__file__).resolve().parent / "hook.py"
HOOK_TIMEOUT = 20  # seconds


# ---------- Settings ----------

def find_project(folder):
    """Look in this folder and the ones above it for a project that uses Lobby."""
    folder = Path(folder).resolve()
    for possible_project in [folder, *folder.parents]:
        if (possible_project / ".lobby" / "settings.json").exists():
            return possible_project
    return None


def read_settings(project):
    path = Path(project) / ".lobby" / "settings.json"
    return json.loads(path.read_text(encoding="utf-8"))


def find_test_commands(project):
    """Guess how this project runs its tests. The user can change the answer."""
    project = Path(project)
    commands = []

    package_file = project / "package.json"
    if package_file.exists():
        package = json.loads(package_file.read_text(encoding="utf-8-sig"))
        if "test" in package.get("scripts", {}):
            commands.append("npm test")

    pyproject = project / "pyproject.toml"
    uses_pytest = pyproject.exists() and "pytest" in pyproject.read_text(encoding="utf-8")
    has_python_tests = any(project.glob("test*.py")) or any(project.glob("tests/test*.py"))
    if uses_pytest or has_python_tests or (project / "pytest.ini").exists():
        commands += ["pytest", "python -m pytest", "python -m unittest"]

    if (project / "go.mod").exists():
        commands.append("go test")
    if (project / "Cargo.toml").exists():
        commands.append("cargo test")

    return commands


# ---------- Hooks ----------

def add_quotes(path):
    """Paths with spaces need quotes, such as C:/Program Files/python.exe."""
    text = path.as_posix()
    return f'"{text}"' if " " in text else text


def make_hook(agent, event_name):
    # -S skips installed packages (faster). -P ignores files in the user's project.
    python = add_quotes(Path(sys.executable))
    command = f"{python} -S -P {add_quotes(HOOK_FILE)} {agent} {event_name}"
    return {"type": "command", "command": command, "timeout": HOOK_TIMEOUT}


def add_grouped_hooks(settings, agent):
    """Claude Code and Codex use the same layout. Keep the user's own hooks."""
    all_hooks = settings.setdefault("hooks", {})
    for event_name in AGENTS[agent]["hook_events"]:
        groups = all_hooks.get(event_name, [])
        other_groups = [group for group in groups if "lobby/hook.py" not in json.dumps(group)]
        all_hooks[event_name] = other_groups + [{"hooks": [make_hook(agent, event_name)]}]


def add_antigravity_hooks(settings):
    """Antigravity gives every tool its own named section."""
    section = {}
    for event_name in AGENTS["antigravity"]["hook_events"]:
        hook = make_hook("antigravity", event_name)
        if event_name == "PostToolUse":
            section[event_name] = [{"matcher": "*", "hooks": [hook]}]
        else:
            section[event_name] = [hook]
    settings["lobby"] = section


def read_hook_file(path):
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} is not valid JSON. Please fix it, then try again. ({error})")


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def keep_out_of_git(project, names):
    """Use Git's private ignore list, so we don't edit the user's .gitignore."""
    ignore_file = run_git(project, "rev-parse", "--git-path", "info/exclude")
    if ignore_file is None:
        return  # not a Git project

    path = Path(project) / ignore_file.strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    missing = [name for name in names if name not in text.splitlines()]
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + "".join(name + "\n" for name in missing), encoding="utf-8")


def turn_on(project, test_commands, agents):
    project = Path(project)

    # Read every file first. If one is broken, we stop before changing anything.
    hook_files = {agent: project / AGENTS[agent]["hook_file"] for agent in agents}
    all_settings = {agent: read_hook_file(path) for agent, path in hook_files.items()}

    for agent, settings in all_settings.items():
        if agent == "antigravity":
            add_antigravity_hooks(settings)
        else:
            add_grouped_hooks(settings, agent)
        write_json(hook_files[agent], settings)

    write_json(project / ".lobby" / "settings.json", {"test_commands": test_commands})
    keep_out_of_git(project, [".lobby/"] + [AGENTS[agent]["hook_file"] for agent in agents])
