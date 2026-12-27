"""Decide which files may leave this computer by themselves.

Git's ignore list isn't enough, because beginners often forget to ignore .env.
This can't recognise every secret, so the person is told that before they agree.
"""
import re
from pathlib import Path

from lobby.secrets_filter import KNOWN_KEYS, PASSWORD_IN_ADDRESS, PRIVATE_KEY

MAX_SIZE = 5 * 1024 * 1024
EXAMPLE_FILES = {".env.example", ".env.sample", ".env.template"}
SECRET_NAME = re.compile(r"\.env(\..+)?|.+\.(pem|key|p12|pfx)|id_(rsa|dsa|ecdsa|ed25519)", re.IGNORECASE)


def has_secret_name(name):
    file_name = Path(name).name
    return bool(SECRET_NAME.fullmatch(file_name)) and file_name not in EXAMPLE_FILES


def contains_secret(text):
    """Only clear secrets count. A line like password = form["password"] is normal code."""
    return any(pattern.search(text) for pattern in (KNOWN_KEYS, PRIVATE_KEY, PASSWORD_IN_ADDRESS))


def list_changed_files(project):
    from lobby.team_save import git

    changed = git(project, "diff", "--name-only", "-z", "HEAD")
    new = git(project, "ls-files", "-z", "--others", "--exclude-standard")
    return sorted({name for name in (changed + "\0" + new).split("\0") if name})


def find_unsafe_files(project):
    """Return the changed files that must stay here, and why."""
    unsafe = []
    for name in list_changed_files(project):
        path = Path(project) / name
        if not path.is_file():
            continue  # a deleted file can't leak anything
        if has_secret_name(name):
            unsafe.append({"name": name, "why": "secret file"})
        elif path.stat().st_size > MAX_SIZE:
            unsafe.append({"name": name, "why": "larger than 5 MB"})
        elif contains_secret(path.read_text(encoding="utf-8", errors="replace")):
            unsafe.append({"name": name, "why": "contains a key or password"})
    return unsafe
