"""The real name. A team connects through a repository with a working name, long before it has an idea.

After the idea is chosen, an agent suggests names, and everybody says yes to one on their own page. When all agree, the
laptop that owns the repository gives it that name. The others learn the new address from GitHub by the repository's
number, never from a teammate's board: another project can get the old name later, and then the old address leads there.
The idea keeps its own name inside the plan, because tasks and results belong to it.
"""
import time

from allnighter import github
from allnighter.board import get, list_values, put, read_board
from allnighter.code_version import run_git
from allnighter.competitors import get_own_name
from allnighter.hackathon import add_note, has_plan, list_open_tasks, one_line, save_tasks, squeeze
from allnighter.people import list_names
from allnighter.repository import read_name, rename
from allnighter.team_sync import allnighter_file, read_team, write_json


def list_voters(board, me):
    """Everybody who has joined. Who is only invited can't say anything yet, so nobody waits for them."""
    return [name for name in list_names(board, me) if name == me or f"person/{name}" in board]


def find_agreed(board, me):
    """The name that everybody said yes to, or ""."""
    votes = {person.lower(): name for person, name in list_values(board, "named").items() if name}
    chosen = [votes.get(person.lower(), "") for person in list_voters(board, me)]
    return chosen[0] if chosen[0] and len({squeeze(name) for name in chosen}) == 1 else ""


def vote(project, person, name):
    """Returns what happens next."""
    name = one_line(name, 40)
    if name:
        read_name(name)  # GitHub must be able to use it
    put(project, f"named/{person}", name)
    board = read_board(project)
    if find_agreed(board, person):
        return settle(project, person) or "Everybody agrees. The laptop that owns the repository changes its name in a moment, if Allnighter is open there."
    missing = [voter for voter in list_voters(board, person) if squeeze(list_values(board, "named").get(voter) or "") != squeeze(name)]
    return f"Saved. {' and '.join(missing)} must say yes to the same name." if name else "Saved. You didn't choose one."


def is_leader(project, board, me):
    """One laptop acts for all: the owner's. If the repository belongs to nobody in the team, it is the first in the alphabet."""
    owner, voters = (get_own_name(project) or "").partition("/")[0].lower(), sorted(name.lower() for name in list_voters(board, me))
    return me.lower() == (owner if owner in voters else voters[0])


def settle(project, me):
    """The name counts from now on. Returns what happened, or "" if there is nothing to do, or if another laptop does it."""
    board = read_board(project)
    name = find_agreed(board, me)
    if not name or squeeze(name) == squeeze(board.get("title", "")) or not is_leader(project, board, me):
        return ""
    put(project, "title", name)
    put(project, "working_name", None)
    add_note(project, f'The product is called {name} from now on. Write it like this everywhere a judge reads it. Folders, packages, variables, the database and the address stay as they are.')
    if has_plan(board):
        save_tasks(project, [{
            "title": f"Call the product {name} wherever a person reads its name", "kind": "fix", "added": True,
            "done_when": f"The README's heading, the page's title and every visible text say {name}, and the demo's steps still work",
            "notes": "Don't rename folders, packages, variables, the database or the public address. That breaks things, and no judge sees it.",
        }])
    said = f"The product is called {name}."
    if get_own_name(project):
        try:
            said += " " + rename(project, read_name(name))
        except ValueError as error:
            said += f" The repository keeps its old name: {error}"
    return said


def follow_repositories(project):
    """Learn new addresses from GitHub. Without a team or the internet, everything stays as it is."""
    team = read_team(project)
    if team is None:
        return
    new = dict(team)
    own = get_own_name(project)
    for number, name in (("id", team["repository"]), ("project_id", own)):
        if not name:
            continue
        found = github.ask(project, f"repositories/{team[number]}") if team.get(number) else github.find_repository(project, name)
        if not found or not found.get("id"):
            continue
        new[number] = found["id"]
        if found["full_name"].lower() == name.lower():
            continue
        if number == "id":
            new.update(repository=found["full_name"], url=f"https://github.com/{found['full_name']}.git")
        else:
            address = run_git(project, "remote", "get-url", "origin").strip()
            place = address.lower().rfind(name.lower())
            run_git(project, "remote", "set-url", "origin", address[:place] + found["full_name"] + address[place + len(name):])
            print(f"The repository is called {found['full_name']} now. This folder follows it.", flush=True)
    if new != team and read_team(project) is not None:
        write_json(allnighter_file(project, "team.json"), new)
