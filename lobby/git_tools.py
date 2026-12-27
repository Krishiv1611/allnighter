"""Run Git for team mode, quietly and safely."""
import os
import re
import subprocess

# Nobody may be watching, so Git must fail instead of waiting for a password.
QUIET = {
    "GIT_TERMINAL_PROMPT": "0",
    "GCM_INTERACTIVE": "0",
    "GIT_SSH_COMMAND": "ssh -o BatchMode=yes",
    "GIT_OPTIONAL_LOCKS": "0",
}
EMPTY_FOLDER = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # Git's fixed ID for a folder without files


def git(project, *arguments, text=None, index=None, timeout=120):
    """Run Git and return its output. A problem becomes a ValueError with Git's own words."""
    environment = {**os.environ, **QUIET}
    if index:
        environment["GIT_INDEX_FILE"] = str(index)
    try:
        result = subprocess.run(
            ["git", "-c", "core.quotepath=false", *arguments], cwd=project, env=environment, timeout=timeout,
            input=None if text is None else text.encode("utf-8"), capture_output=True,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("GitHub didn't answer in time.")
    if result.returncode != 0:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout.decode("utf-8", errors="replace").strip()


def check_name(person):
    """GitHub names contain only letters, numbers and dashes, so they are safe in a path."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", person):
        raise ValueError(f'"{person}" isn\'t a GitHub name.')
