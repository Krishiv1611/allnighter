"""`allnighter on`: connect the agents to a project."""
import json
import shutil
import sys
from pathlib import Path

from allnighter.agents import AGENTS
from allnighter.code_version import run_git
from allnighter.settings import read_settings, write_settings

HOOK_FILE = Path(__file__).resolve().parent / "hook.py"
SKILL_FILE = Path(__file__).resolve().parent / "steps" / "SKILL.md"
SKILL_FOLDERS = (".claude/skills/allnighter", ".agents/skills/allnighter")  # Codex and Antigravity share the second one
HOOK_TIMEOUT = 20  # seconds
OUR_HOOKS = ("allnighter/hook.py", "lobby/hook.py")  # this project used to be called Lobby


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
    remove_hooks(settings)
    all_hooks = settings.setdefault("hooks", {})
    for event_name in AGENTS[agent]["hook_events"]:
        group = {"hooks": [make_hook(agent, event_name)]}
        if event_name == "PreToolUse":  # only ask us about tools that edit files
            group["matcher"] = AGENTS[agent]["edit_tools"]
        all_hooks[event_name] = [*all_hooks.get(event_name, []), group]


def remove_hooks(settings):
    """Leave only the user's own hooks."""
    settings.pop("allnighter", None)  # Antigravity's section
    for event_name, groups in settings.get("hooks", {}).items():
        settings["hooks"][event_name] = [group for group in groups if not any(name in json.dumps(group) for name in OUR_HOOKS)]


def add_antigravity_hooks(settings):
    """Antigravity gives every tool its own named section."""
    section = {}
    for event_name in AGENTS["antigravity"]["hook_events"]:
        hook = make_hook("antigravity", event_name)
        if event_name == "PostToolUse":
            section[event_name] = [{"matcher": "*", "hooks": [hook]}]
        elif event_name == "PreToolUse":
            section[event_name] = [{"matcher": AGENTS["antigravity"]["edit_tools"], "hooks": [hook]}]
        else:
            section[event_name] = [hook]
    settings.pop("lobby", None)
    settings["allnighter"] = section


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


def add_skill(project, agents):
    """One short skill for all agents. They only read its first lines until the person asks for hackathon work."""
    names = []
    for agent in agents:
        name = SKILL_FOLDERS[0] if agent == "claude" else SKILL_FOLDERS[1]
        names.append(name + "/")
        (project / name).mkdir(parents=True, exist_ok=True)
        shutil.copy(SKILL_FILE, project / name / "SKILL.md")
    return names


def projects_path():
    return Path.home() / ".allnighter" / "projects.json"


def read_projects():
    """The folders on this laptop that use Allnighter, the last used one first."""
    try:
        return json.loads(projects_path().read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):  # two programs wrote at the same moment. A project returns when it's opened again
        return []


def remember_project(project, forget=False):
    others = [folder for folder in read_projects() if folder != str(project)]
    write_json(projects_path(), others if forget else [str(project), *others])


def turn_off(project):
    """Disconnect the agents, for example before Allnighter is removed. The project's record stays."""
    for agent in AGENTS.values():
        path = Path(project) / agent["hook_file"]
        if path.exists():
            settings = read_hook_file(path)
            remove_hooks(settings)
            write_json(path, settings)
    for name in SKILL_FOLDERS:
        shutil.rmtree(Path(project) / name, ignore_errors=True)


def turn_on(project, test_commands, agents, roles=None, start_command=None):
    """Connect the agents. Running it again keeps earlier choices unless new ones are given."""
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

    settings = read_settings(project)
    settings["test_commands"] = test_commands or settings["test_commands"]
    settings["roles"].update(roles or {})
    settings["start_command"] = start_command or settings["start_command"]
    write_settings(project, settings)
    (project / ".allnighter" / ".gitignore").write_text("*\n", encoding="utf-8")  # works even before git init
    keep_out_of_git(project, [".allnighter/"] + [AGENTS[agent]["hook_file"] for agent in agents] + add_skill(project, agents))
