"""Save half-finished work on GitHub, and take a teammate's.

A save is an ordinary Git commit that isn't on any branch:
  its files    = the project folder at that moment, finished or not
  its parent   = the commit the person was on
  its message  = the handoff, as JSON
It lives at refs/lobby/<person>/<task> in the team's private repository. Git
doesn't show such places as branches, so nobody's normal work is disturbed.
"""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from lobby.safe_files import contains_secret, find_unsafe_files, has_secret_name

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


def make_commit(project, person, files, message, parent=None):
    """Make a commit without touching any branch. The address hides the person's real email."""
    identity = ["-c", f"user.name={person}", "-c", f"user.email={person}@users.noreply.github.com"]
    parents = ["-p", parent] if parent else []
    return git(project, *identity, "commit-tree", files, *parents, "-F", "-", text=message)


# ---------- Saving and sending ----------

def save_work(project, me, task_id, handoff):
    """Save the folder as a commit. The branch, staged files and stash don't change."""
    check_name(me)
    left_out = find_unsafe_files(project)
    real_index = Path(project) / git(project, "rev-parse", "--git-path", "index")
    index = Path(project) / ".lobby" / f"save-{os.getpid()}.index"  # our own list of staged files
    try:
        if real_index.exists():
            shutil.copy(real_index, index)  # Git then knows what hasn't changed, which is much faster
        git(project, "read-tree", "--reset", "HEAD", index=index)
        skip = [f":(top,exclude,literal){file['name']}" for file in left_out]
        git(project, "-c", "core.safecrlf=false", "add", "--all", "--", ":/", *skip, index=index)
        files = git(project, "write-tree", index=index)
    finally:
        index.unlink(missing_ok=True)

    details = {**handoff, "left_out": left_out, "saved": time.time()}
    message = f"Lobby save: task {task_id}\n\n{json.dumps(details, indent=1)}"
    commit = make_commit(project, me, files, message, parent="HEAD")
    git(project, "update-ref", f"refs/lobby/{me}/{task_id}", commit)
    return left_out


def check_unpushed_commits(project, place):
    """A secret can also hide in a commit that isn't on GitHub yet."""
    new_commits = [place, "--not", "--remotes"]
    names = git(project, "log", "--name-only", "--format=", *new_commits).splitlines()
    if any(has_secret_name(name) for name in names) or contains_secret(git(project, "log", "-p", *new_commits)):
        raise ValueError(
            "A commit you haven't pushed contains a secret, so Lobby sent nothing. Remove it from that commit first."
        )


def send_work(project, team_url, me, task_id):
    place = f"refs/lobby/{me}/{task_id}"
    check_unpushed_commits(project, place)
    git(project, "push", "--no-verify", "--force", team_url, f"{place}:{place}")


def delete_my_saves(project, team_url, me):
    found = git(project, "ls-remote", team_url, f"refs/lobby/{me}/*")
    places = [line.split("\t")[1] for line in found.splitlines()]
    if places:
        git(project, "push", "--no-verify", team_url, *[f":{place}" for place in places])


# ---------- What teammates saved ----------

def fetch_team(project, team_url, timeout=120):
    git(
        project, "fetch", "--prune", "--no-tags", "--no-write-fetch-head", team_url,
        "+refs/lobby/*:refs/lobby-team/*", "+refs/lobby-claims/*:refs/lobby-team-claims/*", timeout=timeout,
    )


def read_messages(project, places):
    """Return {(person, task): details} for every commit in one of our places."""
    found = {}
    names = git(project, "for-each-ref", "--format=%(refname)", places).splitlines()
    for name in names:
        person, task_id = name.removeprefix(places + "/").split("/")
        try:
            found[person, int(task_id)] = json.loads(git(project, "log", "-1", "--format=%b", name))
        except ValueError:
            continue  # not something Lobby wrote
    return found


def list_saves(project):
    """Return everybody's saved work, the newest first."""
    claims = read_messages(project, "refs/lobby-team-claims")
    saves = [
        {**details, "person": person, "task": task_id, "taken_by": claims.get((person, task_id), {}).get("by", "")}
        for (person, task_id), details in read_messages(project, "refs/lobby-team").items()
    ]
    return sorted(saves, key=lambda save: save["saved"], reverse=True)


def claim_work(project, team_url, person, task_id, me):
    """Say "I have it". If two people ask at once, GitHub accepts only the first. Returns who has it."""
    check_name(person)
    place = f"refs/lobby-claims/{person}/{task_id}"
    claim = make_commit(project, me, EMPTY_FOLDER, f"Lobby claim\n\n{json.dumps({'by': me, 'time': time.time()})}")
    try:
        # The empty value after the colon means: only if this place doesn't exist yet.
        git(project, "push", "--no-verify", f"--force-with-lease={place}:", team_url, f"{claim}:{place}")
        return me
    except ValueError:
        fetch_team(project, team_url)
        owner = read_messages(project, "refs/lobby-team-claims").get((person, task_id))
        if owner is None:
            raise
        return owner["by"]


# ---------- Taking ----------

def find_free_branch(project, branch):
    number, free = 1, branch
    while git(project, "branch", "--list", free):
        number += 1
        free = f"{branch}-{number}"
    return free


def take_work(project, person, task_id):
    """Put a teammate's work on a new branch, still uncommitted. Returns the folder it is in.

    A folder with unfinished work is never touched. The work then goes into a new folder beside it.
    """
    check_name(person)
    project = Path(project)
    place = f"refs/lobby-team/{person}/{task_id}"
    if not git(project, "for-each-ref", place):
        raise ValueError(f"There is no saved work from {person} with task number {task_id}.")

    branch = find_free_branch(project, f"lobby/{person}-{task_id}")
    if git(project, "status", "--porcelain"):
        folder = project.parent / f"{project.name}-{branch.removeprefix('lobby/')}"
        git(project, "worktree", "add", "--no-track", "-b", branch, str(folder), place)
    else:
        folder = project
        git(project, "switch", "--no-track", "-c", branch, place)
    git(folder, "reset", "-q", f"{place}^")  # make it uncommitted again, as it was on their laptop
    return folder
