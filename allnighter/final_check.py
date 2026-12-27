"""`allnighter check --final`: what does a judge get who has never seen our laptops?

Judges open the public repository, start a fresh copy and click on every link.
Python does the same, so it costs no tokens. It never pushes or publishes anything.
"""
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from allnighter.board import get, put
from allnighter.checks import find_commands, find_leaks, find_python, run_command
from allnighter.code_version import get_code_version, list_changed_names, run_git
from allnighter.competitors import get_own_name
from allnighter.own_app import is_local
from allnighter.settings import find_manager, find_parts

LINK = re.compile(r"https?://[^\s<>\"')\]]+")
MAX_LINKS = 25
PACKAGES = ("package.json", "requirements.txt", "pyproject.toml")


def open_link(address):
    """Return "" if a stranger can open it, or what happened."""
    try:
        status = httpx.get(address, timeout=20, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (compatible; Allnighter)"}).status_code
    except httpx.HTTPError as error:
        return f"can't be reached ({type(error).__name__})"
    return "" if status < 400 else f"answers {status} to someone who isn't signed in"


def check_github(project):
    """Is the code that judges will read public, and is it our newest?"""
    problems = []
    changed = list_changed_names(project)
    if changed:
        problems.append(f"{len(changed)} changed files aren't committed, such as {changed[0]}. Commit them, or judges won't get them")
    name = get_own_name(project)
    if not name:
        return [*problems, "The project isn't on GitHub yet. Create a repository and push the code"]
    trouble = open_link(f"https://github.com/{name}")
    if trouble:
        problems.append(f"The repository {name} {trouble}. Make it public before you submit")
    public = (run_git(project, "ls-remote", "origin", "HEAD") or "").split("\t")[0]
    if public != (run_git(project, "rev-parse", "HEAD") or "").strip():
        problems.append(f"The main branch of {name} on GitHub isn't the code of this laptop. Push or merge the final code")
    return problems


def install(project, folder):
    """Install what this part of a fresh copy needs. Returns "" or the problem."""
    if (folder / "package.json").exists():
        manager = find_manager(project, folder)
        has_lock = any((place / "package-lock.json").exists() for place in (folder, project))
        problem = run_command(folder, [manager, "ci" if manager == "npm" and has_lock else "install"])
        if problem:
            return problem
    if (folder / "requirements.txt").exists():
        needed = ["-r", "requirements.txt"]
    elif (folder / "pyproject.toml").exists():
        needed = ["-e", "."]
    else:
        return ""
    problem = run_command(folder, [sys.executable, "-m", "venv", ".venv"])
    return problem or run_command(folder, [find_python(project, folder), "-m", "pip", "install", "-q", "pytest", *needed])


def try_fresh_copy(project):
    """Install, build and test only what is committed. Finds files that exist on nobody else's laptop."""
    if run_git(project, "rev-parse", "HEAD") is None:
        return ["Nothing is committed yet, so there is nothing to submit"]
    inside = run_git(project, "rev-parse", "--show-prefix").strip()
    with TemporaryDirectory(ignore_cleanup_errors=True) as place:
        copy = Path(place) / "copy"
        run_git(project, "clone", "-q", run_git(project, "rev-parse", "--show-toplevel").strip(), str(copy))
        copy = copy / inside
        problems = []
        for folder in find_parts(copy):
            if not any((folder / name).exists() for name in PACKAGES):
                continue
            print(f"  installing a fresh copy{'' if folder == copy else f' of {folder.name}'}...", flush=True)
            problem = install(copy, folder)
            if problem:
                problems.append(f"A stranger can't install a fresh copy: {problem}")
        for folder, command in [] if problems else find_commands(copy, settings_from=project):
            name = command if isinstance(command, str) else " ".join([Path(command[0]).stem, *command[1:]])
            print(f"  {name}, in the fresh copy...", flush=True)
            problem = run_command(folder, command)
            if problem:
                problems.append(f"In a fresh copy, {name} fails: {problem}. If it only needs a key, say so in the README")
        return problems


def check_links(project):
    submission, demo = get(project, "submission") or {}, get(project, "demo") or {}
    text = " ".join([submission.get("text", ""), *map(str, submission.get("must", {}).values()), demo.get("url", "")])
    links = list(dict.fromkeys(link.rstrip(".,;:") for link in LINK.findall(text)))[:MAX_LINKS]
    print(f"  opening {len(links)} links...", flush=True)
    problems = [f"{link} only works on this laptop. Put it online" for link in links if is_local(link)]
    results = [(link, open_link(link)) for link in links if not is_local(link)]
    return problems + [f"{link} {trouble}. Open it in a private browser window, as a judge would" for link, trouble in results if trouble]


def run_final_check(project):
    print("Looking at the project as a judge would:")
    problems = [*find_leaks(project), *check_github(project), *check_links(project), *try_fresh_copy(project)]
    result = {"code_version": get_code_version(project), "problems": problems}
    put(project, "final", result)
    return result


def describe_final(result):
    if not result["problems"]:
        return "OK       A stranger can open, install and test everything."
    return "\n".join(f"PROBLEM  {problem}" for problem in result["problems"])
