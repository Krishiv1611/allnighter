"""Find the project and read its settings. The hook uses this, so it stays small."""
import json
from pathlib import Path


def settings_path(project):
    return Path(project) / ".lobby" / "settings.json"


def find_project(folder):
    """Look in this folder and the ones above it for a project that uses Lobby.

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


def read_settings(project):
    path = settings_path(project)
    settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {"test_commands": settings.get("test_commands", []), "roles": settings.get("roles", {})}


def write_settings(project, settings):
    path = settings_path(project)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")


def set_role(project, agent, role):
    settings = read_settings(project)
    settings["roles"][agent] = role
    write_settings(project, settings)


def get_saved_role(project, agent):
    return read_settings(project)["roles"].get(agent, "builder")


def get_test_commands(project):
    """Use the commands the person chose. Otherwise look again every time,
    because tests are often added after Lobby was turned on."""
    return read_settings(project)["test_commands"] or find_test_commands(project)


def find_test_commands(project):
    """Guess how this project runs its tests."""
    project = Path(project)
    commands = []

    package_file = project / "package.json"
    if package_file.exists():
        try:
            package = json.loads(package_file.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError:  # someone is editing it right now
            package = {}
        if "test" in package.get("scripts", {}):
            commands.append("npm test")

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
