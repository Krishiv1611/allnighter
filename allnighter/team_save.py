"""Save half-finished work on GitHub, and take a teammate's.

A save is an ordinary Git commit that isn't on any branch:
  its files    = the project folder at that moment, finished or not
  its parent   = the commit the person was on
  its message  = the handoff, as JSON
It lives at refs/allnighter/<person>/<task> in the team's private repository. Git
doesn't show such places as branches, so nobody's normal work is disturbed.
"""
import json
import os
import shutil
import time
from pathlib import Path

from allnighter.git_tools import EMPTY_FOLDER, check_name, git, wait_for_lock
from allnighter.safe_files import contains_secret, find_secret_in_commits, find_unsafe_files

def make_commit(project, person, files, message, parent=None):
    """Make a commit without touching any branch. The address hides the person's real email."""
    identity = ["-c", f"user.name={person}", "-c", f"user.email={person}@users.noreply.github.com"]
    parents = ["-p", parent] if parent else []
    return git(project, *identity, "commit-tree", files, *parents, "-F", "-", text=message)


SAVE_KEYS = ["goal", "text", "saved"]


# ---------- Saving and sending ----------

def save_work(project, me, task_id, handoff):
    """Save the folder as a commit. The branch, staged files and stash don't change."""
    check_name(me)
    left_out = find_unsafe_files(project)
    real_index = Path(project) / git(project, "rev-parse", "--git-path", "index")
    index = Path(project) / ".allnighter" / f"save-{os.getpid()}.index"  # our own list of staged files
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
    message = f"Allnighter save: task {task_id}\n\n{json.dumps(details, indent=1)}"
    commit = make_commit(project, me, files, message, parent="HEAD")
    git(project, "update-ref", f"refs/allnighter/{me}/{task_id}", commit)
    return left_out


def check_unpushed_commits(project, place):
    """A secret can also hide in a commit that isn't on GitHub yet."""
    name = find_secret_in_commits(project, [place, "--not", "--remotes"])
    # The person's own messages start at the parent. The save's own message was already filtered.
    if contains_secret(git(project, "log", "--format=%B", f"{place}^", "--not", "--remotes")):
        name = "its message"
    if name:
        raise ValueError(
            f"A commit you haven't pushed contains a secret in {name}, so Allnighter sent nothing. "
            "Remove it from that commit first."
        )


def send_work(project, team_url, me, *task_ids):
    """All in one push, because GitHub doesn't like many."""
    places = [f"refs/allnighter/{me}/{task_id}" for task_id in task_ids]
    for place in places:
        check_unpushed_commits(project, place)
    git(project, "push", "--no-verify", "--force", team_url, *(f"{place}:{place}" for place in places))


def delete_save(project, team_url, me, task_id):
    place = f"refs/allnighter/{me}/{task_id}"
    if git(project, "ls-remote", team_url, place):
        git(project, "push", "--no-verify", team_url, f":{place}")


def delete_my_saves(project, team_url, me):
    found = git(project, "ls-remote", team_url, f"refs/allnighter/{me}/*", f"refs/allnighter-claims/{me}/*", f"refs/allnighter-board/{me}/*")
    places = [line.split("\t")[1] for line in found.splitlines()]
    if places:
        git(project, "push", "--no-verify", team_url, *[f":{place}" for place in places])


# ---------- What teammates saved ----------

def fetch_team(project, team_url, timeout=120):
    """One at a time, because the app, the hook and the agents all fetch, and Git gives up when two change the same place."""
    folder = Path(project, git(project, "rev-parse", "--git-common-dir"))  # separate folders of this project share these places
    with wait_for_lock(folder / "allnighter-fetch.lock", timeout, "Another program is getting the team's work."):
        git(
            project, "fetch", "--prune", "--no-tags", "--no-write-fetch-head", team_url,
            "+refs/allnighter/*:refs/allnighter-team/*", "+refs/allnighter-claims/*:refs/allnighter-team-claims/*",
            "+refs/allnighter-board/*:refs/allnighter-team-board/*", "+refs/allnighter-locks/*:refs/allnighter-team-locks/*", timeout=timeout,
        )


def read_commits(project, places):
    """Return [(name inside `places`, commit, details)]. One Git for all of them, because a night makes many, and on Windows each Git takes time."""
    found = []
    for entry in git(project, "for-each-ref", "--format=%(refname)%00%(objectname)%00%(contents:body)%01", places).split("\1"):
        try:
            name, commit, text = entry.strip().split("\0")
            details = json.loads(text)
        except ValueError:
            continue  # not something Allnighter wrote
        if isinstance(details, dict):
            found.append((name.removeprefix(places + "/"), commit, details))
    return found


def read_messages(project, places, needed):
    """Return {(person, task): details} for every commit in one of our places."""
    found = {}
    for name, _, details in read_commits(project, places):
        person, _, task_id = name.partition("/")
        if task_id.isdecimal() and all(key in details for key in needed):
            found[person, int(task_id)] = details
    return found


def list_saves(project):
    """Return everybody's saved work, the newest first."""
    claims = read_messages(project, "refs/allnighter-team-claims", ["by"])
    saves = [
        {**details, "person": person, "task": task_id, "taken_by": claims.get((person, task_id), {}).get("by", "")}
        for (person, task_id), details in read_messages(project, "refs/allnighter-team", SAVE_KEYS).items()
    ]
    for save in saves:
        save.setdefault("last_active", save["saved"])
    return sorted(saves, key=lambda save: save["last_active"], reverse=True)


def claim_work(project, team_url, person, task_id, me):
    """Say "I have it". If two people ask at once, GitHub accepts only the first. Returns who has it."""
    check_name(person)
    place = f"refs/allnighter-claims/{person}/{task_id}"
    claim = make_commit(project, me, EMPTY_FOLDER, f"Allnighter claim\n\n{json.dumps({'by': me, 'time': time.time()})}")
    try:
        # The empty value after the colon means: only if this place doesn't exist yet.
        git(project, "push", "--no-verify", f"--force-with-lease={place}:", team_url, f"{claim}:{place}")
        return me
    except ValueError:
        fetch_team(project, team_url)
        owner = read_messages(project, "refs/allnighter-team-claims", ["by"]).get((person, task_id))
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


def switch_to(project, branch, place):
    """Open the work right here. Returns False if that would replace one of this person's ignored files."""
    try:
        git(project, "switch", "--no-overwrite-ignore", "--no-track", "-c", branch, place)
        return True
    except ValueError:
        return False


def take_work(project, person, task_id, beside=False):
    """Put a teammate's work on a new branch, still uncommitted. Returns the folder it is in. beside: always in a new folder.

    A folder with unfinished work is never touched. The work then goes into a new folder beside it.
    """
    check_name(person)
    project = Path(project)
    place = f"refs/allnighter-team/{person}/{task_id}"
    if not git(project, "for-each-ref", place):
        raise ValueError(f"There is no saved work from {person} with task number {task_id}.")

    branch = find_free_branch(project, f"allnighter/{person}-{task_id}")
    folder = project
    if beside or git(project, "status", "--porcelain") or not switch_to(project, branch, place):
        folder = project.parent / f"{project.name}-{branch.removeprefix('allnighter/')}"
        git(project, "worktree", "add", "--no-track", "-b", branch, str(folder), place)
    git(folder, "reset", "-q", f"{place}^")  # make it uncommitted again, as it was on their laptop
    return folder
