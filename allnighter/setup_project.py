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
    all_hooks = settings.setdefault("hooks", {})
    for event_name in AGENTS[agent]["hook_events"]:
        groups = all_hooks.get(event_name, [])
        other_groups = [group for group in groups if not any(name in json.dumps(group) for name in OUR_HOOKS)]
        group = {"hooks": [make_hook(agent, event_name)]}
        if event_name == "PreToolUse":  # only ask us about tools that edit files
            group["matcher"] = AGENTS[agent]["edit_tools"]
        all_hooks[event_name] = other_groups + [group]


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
        name = ".claude/skills/allnighter" if agent == "claude" else ".agents/skills/allnighter"  # Codex and Antigravity share one
        names.append(name + "/")
        (project / name).mkdir(parents=True, exist_ok=True)
        shutil.copy(SKILL_FILE, project / name / "SKILL.md")
    return names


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
