"""Who plays, who is here right now, and whether somebody plays alone.

A person is on the board under three names:
  person/<name>          their agents. Written by their own laptop, so they have joined
  member/<name>          {"in": True} if somebody added them, {"in": False} if somebody removed them
  active/<name>/<what>   True while their app or one of their agents is at work (see say_active in board.py)
"""
import json
import re
import time
from pathlib import Path

from allnighter import github
from allnighter.agents import AGENTS
from allnighter.board import ACTIVE_LASTS, get, list_values, put, read_board, release
from allnighter.git_tools import check_name
from allnighter.hackathon import find_holder, read_tasks
from allnighter.settings import read_settings, write_settings
from allnighter.team_sync import read_team, write_json

# ---------- Who is here ----------


def is_active(row):
    return bool(row and row["value"] and time.time() - row["time"] < ACTIVE_LASTS)


def list_names(board, me):
    """Everybody in the team, we first. GitHub doesn't care about capital letters, so neither do we."""
    if board.get("solo"):
        return [me]
    members = list_values(board, "member")
    left = {name.lower() for name, value in members.items() if not value["in"]}
    names = {me.lower(): me}
    seen = [key.partition("/")[0] for kind in ("person", "active", "usage") for key in list_values(board, kind)]
    for name in [*seen, *members]:
        if name.lower() not in left and name != "me":  # "me" is who we were before there was a team
            names.setdefault(name.lower(), name)
    return list(names.values())


def find_work(rows, board, name):
    """What this person's agents are doing right now: [{"agent", "step", "title"}]."""
    tasks, work = read_tasks(board), []
    claims = [key.removeprefix("claim/") for key in rows if key.startswith("claim/")]
    for agent in AGENTS:
        sign = rows.get(f"active/{name}/{agent}")
        doing = next((claim for claim in claims if find_holder(rows, claim) == f"{name}/{agent}"), "")
        has_stopped = bool(sign and not sign["value"] and (not doing or sign["time"] > rows[f"claim/{doing}"]["time"]))
        if is_active(sign) or doing and not has_stopped:
            work.append({"agent": agent, "step": "build" if doing in tasks else doing, "title": tasks.get(doing, {}).get("title", "")})
    return work


def describe_people(rows, board, me):
    people = []
    for name in list_names(board, me):
        work = find_work(rows, board, name)
        theirs = [row["time"] for key, row in rows.items() if key == f"person/{name}" or key.startswith(f"active/{name}/") or row["person"] == name]
        is_here = name == me or is_active(rows.get(f"active/{name}/app"))
        people.append({
            "name": name, "agents": board.get(f"person/{name}", {}).get("agents", []), "work": work, "seen": max(theirs, default=None),
            "status": "working" if work else "online" if is_here else "away" if theirs else "invited",
            "tokens": {key.partition("/")[2]: tokens for key, tokens in list_values(board, "usage").items() if key.partition("/")[0] == name},
        })
    return people


# ---------- Adding and removing ----------

def need_owner(project, repository):
    if not (github.find_repository(project, repository) or {"permissions": {"admin": False}})["permissions"]["admin"]:
        raise ValueError(f"Only {repository.partition('/')[0]}, who owns {repository}, can do that.")


def add_member(project, name):
    """Returns what happens next. With a team on GitHub, this person gets an invitation from GitHub."""
    check_name(name)
    if get(project, "solo"):
        raise ValueError("You're playing solo. Switch to a team first.")
    team = read_team(project)
    if name.lower() == (team["me"] if team else "me").lower():
        raise ValueError("That's you, and you're already in.")
    if team is None:
        put(project, f"member/{name}", {"in": True})
        return f"{name} is on the list, so tasks can go to them. They see this plan after both of you run: allnighter team on"
    name = github.find_person(project, name)
    repositories = [team["repository"].removesuffix("-allnighter"), team["repository"]]
    for repository in repositories:
        need_owner(project, repository)  # both of them first, so that nobody is invited to only one
    for repository in repositories:
        github.invite(project, repository, name)
    put(project, f"member/{name}", {"in": True})
    return f"GitHub invited {name}. After they accept, they clone the project and run: allnighter team on"


def remove_member(project, name):
    """They lose the team's private repository, and others get their tasks. The project's own repository stays as it is."""
    check_name(name)
    team = read_team(project)
    if name.lower() == (team["me"] if team else "me").lower():
        raise ValueError("That's you. To leave the team, run: allnighter team off")
    if team:
        need_owner(project, team["repository"])
        github.remove(project, team["repository"], name)
    board = read_board(project)
    for known in {key for key in [*list_values(board, "person"), *list_values(board, "member"), name] if key.lower() == name.lower()}:
        put(project, f"member/{known}", {"in": False})
        if f"person/{known}" in board:
            put(project, f"person/{known}", None)
        release(project, f"{known}/")
    for task_id, task in read_tasks(board).items():
        if task["status"] == "open" and task.get("person", "").lower() == name.lower():
            put(project, f"task/{task_id}", {**board[f"task/{task_id}"], "person": ""})
    where = f" They can still open {team['repository'].removesuffix('-allnighter')} on GitHub. Change that in its settings, if you want to." if team else ""
    return f"{name} isn't in the team any more, and their open tasks are free.{where}"


# ---------- The usual team ----------

def usual_team_path():
    return Path.home() / ".allnighter" / "usual_team.json"


def read_usual_team():
    """The GitHub names that every new repository of this laptop includes, until the person changes them."""
    path = usual_team_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def save_usual_team(text):
    """GitHub must know each new name, because a wrong one would invite a stranger to unfinished work."""
    known, names = read_usual_team(), re.findall(r"[^\s,;@]+", text)
    for name in names:
        check_name(name)
    usual_team_path().parent.mkdir(exist_ok=True)
    write_json(usual_team_path(), list(dict.fromkeys(name if name in known else github.find_person(Path.home(), name) for name in names)))


# ---------- Playing alone ----------

def play_solo(project, agent):
    """One person and one agent. The plan gets smaller, and nobody is asked to vote."""
    if agent not in AGENTS:
        raise ValueError(f"Choose from: {', '.join(AGENTS)}")
    if read_team(project):
        raise ValueError("This project shares its work with a team. Leave that first: allnighter team off")
    write_settings(project, {**read_settings(project), "agents": [agent]})
    put(project, "solo", agent)
    return f"You're playing solo with {AGENTS[agent]['name']}. Your other agents get no work here."


def play_together(project):
    write_settings(project, {**read_settings(project), "agents": []})
    put(project, "solo", None)
    return "All of your agents may work again. To share the plan with others: allnighter team on"
