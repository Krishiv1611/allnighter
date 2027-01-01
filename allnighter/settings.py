"""Find the project and read its settings. The hook uses this, so it stays small."""
import json
import time
from pathlib import Path

WRITE_TRIES = 40  # in 2 seconds


def settings_path(project):
    return Path(project) / ".allnighter" / "settings.json"


def find_project(folder):
    """Look in this folder and the ones above it for a project that uses Allnighter.

    We stop at the top of the Git project, so a project inside another project
    never uses the wrong one's record.
    """
    folder = Path(folder).resolve()
    for possible_project in [folder, *folder.parents]:
        if settings_path(possible_project).exists():
            return possible_project
        if (possible_project / ".git").exists():
            return None
    return None


def write_file(path, text):
    """Swap in a finished file, because an agent or a hook can read it at any moment. Windows refuses that while somebody has the old one open."""
    new_path = path.with_name(f"{path.name}-{time.time_ns()}.new")  # two programs can write at the same moment
    try:
        new_path.write_text(text, encoding="utf-8")
    except OSError:  # the disk is full. An empty file must not stay behind each time
        new_path.unlink(missing_ok=True)
        raise
    for tries_left in reversed(range(WRITE_TRIES)):
        try:
            new_path.replace(path)
            return
        except PermissionError:
            if not tries_left:
                new_path.unlink()
                raise
            time.sleep(0.05)


def read_file(path):
    """Returns "" if there is none. Windows refuses also to read a file in the moment it is swapped."""
    for tries_left in reversed(range(WRITE_TRIES)):
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""
        except PermissionError:
            if not tries_left:
                raise
            time.sleep(0.05)


def read_settings(project):
    settings = json.loads(read_file(settings_path(project)) or "{}")
    return {
        "test_commands": settings.get("test_commands", []), "roles": settings.get("roles", {}),
        "start_command": settings.get("start_command", ""), "agents": settings.get("agents", []),
        "apis": settings.get("apis", {}), "hackathon": settings.get("hackathon", ""), "join": settings.get("join", {}), "autopilot": settings.get("autopilot", {}),
        "quiet": settings.get("quiet", False), "remind_me": settings.get("remind_me", True),
    }


def write_settings(project, settings):
    path = settings_path(project)
    path.parent.mkdir(exist_ok=True)
    write_file(path, json.dumps(settings, indent=2) + "\n")


def set_role(project, agent, role):
    settings = read_settings(project)
    settings["roles"][agent] = role
    write_settings(project, settings)


def get_saved_role(project, agent):
    return read_settings(project)["roles"].get(agent, "builder")


def get_test_commands(project):
    """Use the commands the person chose. Otherwise look again every time,
    because tests are often added after Allnighter was turned on."""
    return read_settings(project)["test_commands"] or find_test_commands(project)


def find_parts(project):
    """The project's folder, and the folders inside it that can be projects of their own, such as frontend."""
    project = Path(project)
    parents = [folder for folder in (project, project / "apps", project / "packages") if folder.is_dir()]
    inside = [
        folder for parent in parents for folder in sorted(parent.iterdir())
        if folder.is_dir() and not folder.name.startswith(".") and folder.name not in ("node_modules", "venv")
    ]
    return [project, *inside]


def read_package(folder):
    """Return package.json, or {} if there is none or someone is editing it right now."""
    try:
        return json.loads((folder / "package.json").read_text(encoding="utf-8-sig"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


LOCKS = {"pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn", "bun.lock": "bun", "bun.lockb": "bun"}


def find_manager(project, folder):
    """The program that this part of the project uses for its packages."""
    return next((LOCKS[lock] for place in (folder, Path(project)) for lock in LOCKS if (place / lock).exists()), "npm")


def find_test_commands(project):
    """Guess how this project, and each part of it, runs its tests."""
    commands = [command for part in find_parts(project) for command in find_tests_in(part)]
    return list(dict.fromkeys(commands))


def find_tests_in(project):
    commands = []

    package = read_package(project)
    if "test" in package.get("scripts", {}):
        commands += ["npm test", "pnpm test", "yarn test", "bun run test"]
    libraries = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    runners = {"vitest": "vitest run", "jest": "jest", "@playwright/test": "playwright test"}
    commands += [command for library, command in runners.items() if library in libraries]
    if package and any((project / lock).exists() for lock in ("bun.lock", "bun.lockb")):
        commands.append("bun test")

    pyproject = project / "pyproject.toml"
    uses_pytest = pyproject.exists() and "pytest" in pyproject.read_text(encoding="utf-8")
    has_python_tests = any(project.glob("test*.py")) or any(project.glob("*/test*.py"))
    if uses_pytest or has_python_tests or (project / "pytest.ini").exists():
        commands += ["pytest", "python -m pytest", "python -m unittest"]

    if (project / "go.mod").exists():
        commands.append("go test")
    if (project / "Cargo.toml").exists():
        commands.append("cargo test")

    return commands
