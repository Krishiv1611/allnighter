"""Run Git for team mode, quietly and safely."""
import os
import re
import shutil
import subprocess
from functools import cache

# Nobody may be watching, so Git must fail instead of waiting for a password.
QUIET = {
    "GIT_TERMINAL_PROMPT": "0",
    "GCM_INTERACTIVE": "0",
    "GIT_SSH_COMMAND": "ssh -o BatchMode=yes",
    "GIT_OPTIONAL_LOCKS": "0",
}
EMPTY_FOLDER = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # Git's fixed ID for a folder without files


@cache
def get_options():
    """Options for every Git command: show names as they are, and sign in to GitHub through gh."""
    options = ["-c", "core.quotepath=false"]
    gh = shutil.which("gh")
    if gh:
        helper = "credential.https://github.com.helper"
        # The empty value first removes other sign-ins, which could belong to a different account.
        gh = gh.replace("\\", "/")
        options += ["-c", f"{helper}=", "-c", f'{helper}=!"{gh}" auth git-credential']
    return options


def stop(process):
    """Stop a program and everything it started. Git uses helper programs that would keep us waiting."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, 9)
    process.communicate()


def git(project, *arguments, text=None, index=None, timeout=120):
    """Run Git and return its output. A problem becomes a ValueError with Git's own words."""
    environment = {**os.environ, **QUIET}
    if index:
        environment["GIT_INDEX_FILE"] = str(index)
    process = subprocess.Popen(
        ["git", *get_options(), *arguments], cwd=project, env=environment, start_new_session=os.name != "nt",
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        output, problem = process.communicate(None if text is None else text.encode("utf-8"), timeout)
    except subprocess.TimeoutExpired:
        stop(process)
        raise ValueError("GitHub didn't answer in time.")
    if process.returncode != 0:
        raise ValueError(problem.decode("utf-8", errors="replace").strip() or "Git stopped without a reason.")
    return output.decode("utf-8", errors="replace").strip()


def check_name(person):
    """GitHub names contain only letters, numbers and dashes, so they are safe in a path."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", person):
        raise ValueError(f'"{person}" isn\'t a GitHub name.')
