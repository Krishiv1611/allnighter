"""`allnighter repo`: put the project on GitHub under any name, and give it another one later.

Most teams need a shared repository before they have an idea. So the first name may be a working name.
GitHub leads from the old address to the new one, so teammates' copies go on working after a change.
"""
import re
from pathlib import Path

from allnighter import github
from allnighter.board import get, put
from allnighter.code_version import run_git
from allnighter.competitors import get_own_name
from allnighter.git_tools import git
from allnighter.people import read_usual_team
from allnighter.push import send
from allnighter.team import look_at_team, start_team
from allnighter.team_sync import allnighter_file, read_team, write_json


def read_name(text):
    """Turn what a person typed into a name that GitHub allows."""
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", text.strip()).strip("-.")[:80].removesuffix(".git")
    if not name:
        raise ValueError("Write a name with English letters or digits, such as night-owls, because GitHub allows nothing else. Your product itself can have any name. You can change it later.")
    return name


def need_free_name(folder, owner, name):
    """GitHub also answers for a name that a repository had before. Such a name is free again."""
    there = github.find_repository(folder, f"{owner}/{name}")
    if there and there["full_name"].lower() == f"{owner}/{name}".lower():
        raise ValueError(f"{owner} has a repository called {name} on GitHub already. Choose another name.")


def introduce_to_git(project):
    """A Git that was installed a moment ago refuses every commit, because it doesn't know who we are. Our name on GitHub is enough, only in this project."""
    if run_git(project, "config", "user.email") is not None:
        return
    try:
        me = github.ask(project, "user")["login"]
    except ValueError:
        return  # not signed in. The page says so, and Git says what it needs
    git(project, "config", "user.name", me)
    git(project, "config", "user.email", f"{me}@users.noreply.github.com")


def make_first_commit(project, name):
    """Everybody must begin with the same commit. Otherwise Git can't join the work of two teammates later."""
    if run_git(project, "rev-parse", "HEAD") is not None:
        return
    readme = Path(project) / "README.md"
    if not readme.exists():
        readme.write_text(f"# {name}\n", encoding="utf-8")
    git(project, "add", "--", "README.md")
    git(project, "commit", "--quiet", "-m", "Start the project", "--", "README.md")


def create(project, name):
    """A new private repository. The usual team is in it from the start."""
    if run_git(project, "remote", "get-url", "origin") is not None:
        raise ValueError("This project has a repository already, but not on GitHub. Allnighter leaves that as it is.")
    me = github.sign_in(project)
    need_free_name(project, me, name)
    if get(project, "idea") is None and get(project, "ours") is None:
        put(project, "working_name", name)  # after the idea is chosen, the team hears suggestions for the real one
    introduce_to_git(project)
    make_first_commit(project, name)
    github.run_gh(project, "repo", "create", name, "--private", "--source", ".", "--remote", "origin")
    friends = [] if get(project, "solo") else [person for person in read_usual_team() if person.lower() != me.lower()]
    for person in friends:
        put(project, f"member/{person}", {"in": True})
    if friends:
        start_team(project, *look_at_team(project))
    send(project)  # last, because it stops at a key in the code, and the team is invited all the same
    invited = f"GitHub invited {' and '.join(friends)}. They paste its address on Allnighter's first page, and share the plan on the page Team." if friends else "Only you and the people that you add can see it."
    return f"{me}/{name} is on GitHub now. {invited} Make it public before you submit, if the rules ask for that."


def rename(project, name):
    old = github.find_project_name(project)
    if old.partition("/")[2].lower() == name.lower():
        raise ValueError(f"It's called {name} already.")
    owner = old.partition("/")[0]
    if not github.find_repository(project, old)["permissions"]["admin"]:
        raise ValueError(f"Only {owner}, who owns {old}, can change its name.")
    need_free_name(project, owner, name)
    team, new_team = read_team(project), f"{owner}/{name}-allnighter"
    if team and team["repository"].lower() == f"{old}-allnighter".lower():  # teammates who join later look for it under this name, so it comes first
        need_free_name(project, owner, f"{name}-allnighter")
        github.run_gh(project, "repo", "rename", f"{name}-allnighter", "--repo", team["repository"], "--yes")
        write_json(allnighter_file(project, "team.json"), {**team, "repository": new_team, "url": f"https://github.com/{new_team}.git"})
    github.run_gh(project, "repo", "rename", name, "--yes")
    return f"{old} is called {owner}/{name} now. Old links and your teammates' copies go on working. The folder on this laptop keeps its name."


def set_name(project, text):
    """Create the project's repository, or give it another name."""
    name = read_name(text)
    return rename(project, name) if get_own_name(project) else create(project, name)
