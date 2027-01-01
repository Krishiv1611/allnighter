"""`allnighter push`: finished work goes to the project's own repository on GitHub by itself.

Python pushes and not the agent, because a push can't be taken back. It looks for keys in every
new commit, joins what teammates pushed, and never replaces anything on GitHub.
"""
import re
import time
from pathlib import Path

from allnighter.board import get, put, read_board
from allnighter.code_version import run_git
from allnighter.dates import is_early
from allnighter.git_tools import git
from allnighter.hackathon import get_phase, one_line
from allnighter.laptops import install_new
from allnighter.safe_files import find_secret_in_commits
from allnighter.secrets_filter import hide_secrets
from allnighter.shared_handoff import hide_home_folder

SLOW = 900  # seconds, because clips are big
TRIES = 3  # a teammate can push at the same moment
SOMEBODY_WAS_QUICKER = re.compile(r"\[rejected\]|cannot lock ref|incorrect old value")  # before our push, or in the same second


IS_PROTECTED = re.compile(r"protected branch|GH006|GH013|hook declined", re.IGNORECASE)


class OnlyOnBranch(ValueError):
    """The work is on GitHub, but only a person can bring it into main."""


class Solvable(ValueError):
    """The next agent can solve this, unlike a missing sign-in."""


def is_in_the_middle(project):
    """Somebody started to merge or rebase. Then the last commit isn't what they want to publish."""
    folder = Path(project, (run_git(project, "rev-parse", "--git-dir") or "").strip())
    return any((folder / name).exists() for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "rebase-merge", "rebase-apply"))


def list_clashing(project):
    """Files that still hold two versions of the same lines, because somebody was stopped while they joined them."""
    return (run_git(project, "diff", "--name-only", "--diff-filter=U") or "").splitlines()


def find_main(project):
    """The branch that judges and teammates see, as GitHub names it, or ""."""
    named = (run_git(project, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD") or "").strip().removeprefix("origin/")
    return next((name for name in (named, "main", "master") if name and run_git(project, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{name}") is not None), "")


def list_targets(project, branch):
    """Where finished work goes: the open branch, and always main too. The branch of GitHub Pages holds only a built page."""
    main = find_main(project)
    return [branch, main] if main and main != branch and branch != "gh-pages" else [branch]


def contains(project, newer, older):
    return run_git(project, "merge-base", "--is-ancestor", older, newer) is not None


def join_newer_work(project, branch, theirs):
    """What teammates pushed since then becomes part of our branch."""
    untested = Path(project, ".allnighter", "untested_join")  # stays if something ends the tests, or if Git can't undo the join
    if contains(project, "HEAD", theirs):
        if untested.exists():
            if problem := find_problem(project):
                raise Solvable(f"GitHub's newer work is joined with ours here, and this fails: {describe_problem(problem)} Repair it, test it and commit it. Then run: allnighter push")
            untested.unlink()
        return
    before = git(project, "rev-parse", "HEAD")
    untested.touch()
    if run_git(project, "merge", "--no-edit", theirs) is None:
        run_git(project, "merge", "--abort")
        untested.unlink()
        raise Solvable(f"GitHub has newer work that changes the same lines, or files with changes that aren't committed here. Commit those first, then run: git merge origin/{branch}, solve it, test it and commit it. Then run: allnighter push")
    print("Testing our work together with GitHub's newer work.", flush=True)
    if problem := find_problem(project):
        git(project, "reset", "--quiet", "--merge", before)  # changes that aren't committed stay
        untested.unlink()
        if find_problem(project):  # it failed without their work too, so waiting would help nobody
            git(project, "merge", "--no-edit", theirs)
            return
        raise Solvable(f"GitHub has newer work. Git can join it with ours, but then this fails: {describe_problem(problem)} Run: git merge origin/{branch}, repair it, test it and commit it. Then run: allnighter push")
    untested.unlink()


def describe_problem(problem):
    """The end says why it failed. Lines such as "=== short test summary ===" would leave no room for the reason."""
    return one_line(" ".join(line for line in problem.splitlines() if not re.match(r"\s*([=!_^~-])\1\1", line))[-300:], 300)


def find_problem(project, seconds=0):
    """The first build or test that fails, or "". Two changes can fit together for Git and still break the program, for example when one renames a function."""
    from allnighter.checks import find_commands, run_command

    install_new(project)
    if not seconds:
        return next((problem for folder, command in find_commands(project) if (problem := run_command(folder, command))), "")
    late = time.time() + seconds
    for folder, command in find_commands(project):  # what takes longer says nothing here. The next check runs everything
        if (left := late - time.time()) > 1 and (problem := run_command(folder, command, left)) and time.time() < late and "no tests ran" not in problem:
            return problem
    return ""


def check_commits(project, commits):
    if git(project, "log", "--name-only", "--diff-filter=d", "--format=", *commits, "--", ".allnighter"):
        raise Solvable("A new commit holds the folder .allnighter, which is your private plan, so nothing was pushed. Take it out of that commit, and let Git ignore it. Keep the folder itself.")
    name = find_secret_in_commits(project, commits)
    if name:
        raise Solvable(
            f"{name} in a new commit holds a key or a password, so nothing was pushed. Take it out of that commit, not only out of the file, because everybody can read old commits. "
            "Move the key into .env, which Git must ignore, so that it isn't lost. If it is only an example, change it so that it doesn't look real.")


def send(project):
    """Push this branch, and join it into main. Returns what happened, or "" if there is nothing to push."""
    branch = (run_git(project, "branch", "--show-current") or "").strip()  # empty if no branch is open
    if not branch or run_git(project, "remote", "get-url", "origin") is None or run_git(project, "rev-parse", "HEAD") is None:
        return ""
    theirs, new = f"refs/remotes/origin/{branch}", ["HEAD", "--not", "--remotes=origin"]
    if all(contains(project, f"refs/remotes/origin/{target}", "HEAD") for target in list_targets(project, branch)):
        return ""
    if is_in_the_middle(project):
        raise ValueError("A merge or a rebase was started here and isn't finished. Finish it or undo it, then run: allnighter push")
    for tries_left in reversed(range(TRIES)):
        git(project, "fetch", "--quiet", "origin", timeout=SLOW)
        is_there = run_git(project, "rev-parse", "--verify", "--quiet", theirs) is not None
        if not is_there and not git(project, "rev-list", *new):
            return ""  # a new branch without any work
        check_commits(project, new)
        targets = list_targets(project, branch)
        known = targets if is_there else targets[1:]
        for target in known:
            if not contains(project, "HEAD", f"refs/remotes/origin/{target}"):
                install_new(project)  # so that we see what their work adds
            join_newer_work(project, target, f"refs/remotes/origin/{target}")
        count = len(git(project, "rev-list", "--no-merges", *(["HEAD", "--not", f"refs/remotes/origin/{known[-1]}"] if known else new)).splitlines())
        push = ["push", "--quiet", *([] if is_there else ["--set-upstream"]), "origin", f"HEAD:refs/heads/{branch}"]
        try:
            git(project, *push, *([f"HEAD:refs/heads/{targets[1]}", "--atomic"] if targets[1:] else []), timeout=SLOW)  # both or none
            return f"Pushed {count} {'commit' if count == 1 else 'commits'} to the branch {branch}{f' and into {targets[1]}' if targets[1:] else ''} on GitHub."
        except ValueError as error:
            if targets[1:] and IS_PROTECTED.search(str(error)):
                git(project, *push, timeout=SLOW)
                raise OnlyOnBranch(f"Our work is on GitHub in the branch {branch}, but not in {targets[1]}, because the rules of this repository let nobody push there. Merge it with a pull request, or take that rule away in the repository's settings.")
            if not SOMEBODY_WAS_QUICKER.search(str(error)) or not tries_left:
                raise


def get_newer_work(project):
    """An agent that begins with old code meets the changes of its teammates only at the push. Files that somebody changed here stay as they are."""
    branch = (run_git(project, "branch", "--show-current") or "").strip()
    if get(project, "no_push") or not branch or run_git(project, "remote", "get-url", "origin") is None or is_in_the_middle(project):
        return
    try:
        git(project, "fetch", "--quiet", "origin")
    except ValueError:  # no internet, or no sign-in. The push says it
        return
    for target in list_targets(project, branch):
        run_git(project, "merge", "--ff-only", "--quiet", f"refs/remotes/origin/{target}")  # changes nothing if we have commits of our own


def get_head(project):
    return (run_git(project, "rev-parse", "HEAD") or "").strip()


def count_late(project):
    """Commits that aren't on GitHub, although the deadline has passed."""
    brief = get(project, "brief")
    return count_waiting(project) if brief and get_phase(brief) == "over" else 0


def count_waiting(project):
    branch = (run_git(project, "branch", "--show-current") or "").strip()
    if not branch or run_git(project, "remote", "get-url", "origin") is None:
        return 0
    there = [f"refs/remotes/origin/{target}" for target in list_targets(project, branch)[1:]] or ["--remotes=origin"]  # on GitHub, but not in main yet, waits too
    return len((run_git(project, "rev-list", "HEAD", "--not", *there) or "").splitlines())


def push_work(project, person, is_late_wanted=False):
    """Push, and remember the problem if it doesn't work, so that a person hears about it. Returns what to tell."""
    if get(project, "no_push"):
        return ""
    before = get(project, f"push/{person}") or {}
    try:
        if not is_late_wanted and is_early(read_board(project)) and (count := count_waiting(project)):
            raise ValueError(f"The hackathon hasn't begun, and many disqualify for commits from before the start. So {count} {'commit stays' if count == 1 else 'commits stay'} on this laptop. If the rules allow it, a person says so with: allnighter early")
        if not is_late_wanted and (late := count_late(project)):
            raise ValueError(f"The deadline has passed, and many hackathons disqualify for later changes. So {late} {'commit stays' if late == 1 else 'commits stay'} on this laptop. Only a person may decide otherwise, after a look at the rules: allnighter push --late")
        said, now = send(project), {}
    except ValueError as error:
        branch = (run_git(project, "branch", "--show-current") or "").strip()
        theirs = " ".join(filter(None, ((run_git(project, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{target}") or "").strip() for target in list_targets(project, branch))))  # when a teammate pushed again, an agent gets another try
        problem = one_line(hide_home_folder(hide_secrets(str(error))), 600)
        said, now = problem if isinstance(error, OnlyOnBranch) else f"Not pushed. {problem}", {"problem": problem, "solvable": isinstance(error, Solvable), "on_branch": isinstance(error, OnlyOnBranch), "theirs": theirs, "head": get_head(project), "tried": before.get("tried", False) and before.get("theirs") == theirs and before.get("head") == get_head(project)}
    if now != before:
        put(project, f"push/{person}", now)
    return said


def take_stuck_push(project, person):
    """A step of its own, because agents skip what stands beside their step. Only one try, then it waits for a person."""
    stuck = get(project, f"push/{person}") or {}
    if get(project, "no_push") or not stuck.get("solvable") or stuck["tried"]:
        return ""
    put(project, f"push/{person}", {**stuck, "tried": True})
    return (
        f"STEP: Get our newest commits onto GitHub. Until then nobody gets our work.\n\n{stuck['problem']}\n\n"
        "Keep what both sides wanted. If you can't solve it, undo what you started, for example with git merge --abort, and save a note. Tasks come later, so do only this."
    )
