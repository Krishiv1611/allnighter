"""What Git doesn't bring to the other laptops: keys in .env, and installed packages.

Without them a teammate's tests fail, and an agent would "repair" a product that isn't broken.
"""
import hashlib
import json
import os
import re
from pathlib import Path

from allnighter.board import get, list_values, put, read_board
from allnighter.settings import find_manager, find_parts, read_package

PACKAGE_FILES = ("package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb", "requirements.txt", "pyproject.toml")
INSTALL = {"npm": ["install", "--no-save", "--no-audit", "--no-fund"], "pnpm": ["install", "--frozen-lockfile"], "yarn": ["install", "--frozen-lockfile"], "bun": ["install", "--frozen-lockfile"]}  # none may change a file that Git knows
KEY_NAME = re.compile(r"^\s*(?:export\s+)?([A-Z][A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|URL|CREDENTIALS)[A-Z0-9_]*)\s*=\s*\S", re.MULTILINE)
EXAMPLE = re.compile(r"example|sample|template", re.IGNORECASE)


# ---------- Keys ----------

def list_key_names(project):
    """Only the names. The values never leave this laptop."""
    files = [file for folder in find_parts(project) for file in folder.glob(".env*") if file.is_file() and not EXAMPLE.search(file.name)]
    return sorted({name for file in files for name in KEY_NAME.findall(file.read_text(encoding="utf-8", errors="replace"))})


def share_key_names(project, person):
    others = {name for one, names in list_values(read_board(project), "keys").items() if one != person for name in names}
    names = sorted({*list_key_names(project), *(name for name in others if os.environ.get(name))})
    if get(project, f"keys/{person}") != names:
        put(project, f"keys/{person}", names)


def find_missing_keys(board):
    """{person: {name of a key: who has it}}"""
    known, arriving = list_values(board, "keys"), {setting.rpartition("/")[2] for setting in list_values(board, "secret")}
    return {
        person: missing for person, names in known.items()
        if (missing := {name: other for other, theirs in known.items() for name in theirs if name not in names and name not in arriving})
    }


def describe_missing_keys(board):
    return [
        f"{person}'s laptop has no {', '.join(missing)}, but {' and '.join(sorted({*missing.values()}))} has. So tests and the demo can fail there although nothing is broken. "
        "If its rules allow it, a person who has it shares it with one click: page Team, Keys and settings. Otherwise everybody needs their own. Never put it into the code or a note"
        for person, missing in find_missing_keys(board).items()
    ]


# ---------- Packages ----------

def install_new(project):
    """Install what a teammate added since the last time. It uses the project's own folders, and never the Python of this computer."""
    from allnighter.checks import find_python, run_command

    project = Path(project)
    record = project / ".allnighter" / "installed.json"
    is_first = not record.exists()  # then we can't know what is new, and only note what is there
    try:
        known = json.loads(record.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        known = {}
    now = {}
    for folder in find_parts(project):
        files = [folder / name for name in PACKAGE_FILES if (folder / name).is_file()]
        if not files:
            continue
        place = folder.relative_to(project).as_posix()
        mark = hashlib.sha256(b"".join(file.read_bytes() for file in files)).hexdigest()
        package, commands = read_package(folder), []
        is_new = known.get(place, mark if is_first else "") != mark
        if package.get("dependencies") or package.get("devDependencies"):
            is_there = any((where / "node_modules").is_dir() for where in (folder, project))
            if not is_there or is_new:
                manager = find_manager(project, folder)
                commands.append([manager, *INSTALL[manager]])
        python = find_python(project, folder)
        if is_new and Path(python).is_relative_to(project):
            needed = ["-r", "requirements.txt"] if (folder / "requirements.txt").is_file() else ["-e", "."] if (folder / "pyproject.toml").is_file() else []
            commands += [[python, "-m", "pip", "install", "-q", *needed]] if needed else []
        for command in commands:
            print(f"  installing new packages{'' if place == '.' else f' in {place}'}...", flush=True)
            if problem := run_command(folder, command):
                print(f"  That didn't work: {problem[-300:]}", flush=True)
                mark = ""  # so that we try it again
        now[place] = mark
    if now != known or is_first:
        record.parent.mkdir(exist_ok=True)
        record.write_text(json.dumps(now), encoding="utf-8")
