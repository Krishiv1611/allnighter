"""Who plays, who is here right now, and whether somebody plays alone.

A person is on the board under three names:
  person/<name>          their agents. Written by their own laptop, so they have joined
  member/<name>          {"in": True} if somebody added them, {"in": False} if somebody removed them
  active/<name>/<what>   True while their app or one of their agents is at work (see say_active in board.py)
  doing/<name>           what they wrote about themselves: "I'm working on..."
"""
import json
import re
import time
from contextlib import closing
from pathlib import Path

from allnighter import github
from allnighter.agents import AGENTS, leave_out
from allnighter.board import ACTIVE_LASTS, ME, get, list_values, open_board, put, read_board, read_rows
from allnighter.git_tools import check_name
from allnighter.hackathon import find_holder, one_line, read_tasks
from allnighter.locks import set_free
from allnighter.settings import read_settings, write_settings
from allnighter.team_sync import read_team, write_json

# ---------- Who is here ----------


DOING_LASTS = 4 * 60 * 60  # what somebody wrote about themselves is old news after this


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
    """What this person's agents are doing right now: [{"agent", "step", "title", "what", "since", "beside"}].

    beside: something that changes no code in the project's folder, such as research, an answer in the chat, or a teammate's work in a folder of its own.
    """
    tasks, work = read_tasks(board), []
    claims = {key.removeprefix("claim/"): find_holder(rows, key.removeprefix("claim/")) for key in rows if key.startswith("claim/")}
    who = [holder.partition("/")[2] for holder in claims.values() if holder.partition("/")[0] == name]
    who += [key.removeprefix(f"active/{name}/") for key in rows if key.startswith(f"active/{name}/") and key != f"active/{name}/app"]
    for lane in sorted({*who}, key=lambda lane: ("+" in lane, lane)):
        sign = rows.get(f"active/{name}/{lane}")
        doing = next((claim for claim, holder in claims.items() if holder == f"{name}/{lane}"), "")
        has_stopped = bool(sign and not sign["value"] and (not doing or sign["time"] > rows[f"claim/{doing}"]["time"]))
        if doing.startswith("scout-") or not (is_active(sign) or doing and not has_stopped):
            continue  # what a scout looks into stands beside its name already
        said = sign["value"] if is_active(sign) and isinstance(sign["value"], dict) else {}
        agent = lane.partition("+")[0]
        work.append({
            "agent": agent, "step": "build" if doing in tasks else doing, "title": tasks.get(doing, {}).get("title", ""), "beside": "+" in lane, "is_chat": lane.endswith("+chat"),
            "what": said.get("what", ""), "since": said.get("since") or (rows[f"claim/{doing}"]["time"] if doing else sign["time"]),
        })
    return work


def read_doing(rows, name):
    """What this person says they do by hand, or ""."""
    row = rows.get(f"doing/{name}")
    return row["value"] if row and row["value"] and time.time() - row["time"] < DOING_LASTS else ""


def say_doing(project, me, text):
    """"I'm working on..." for the team. An empty text ends it."""
    put(project, f"doing/{me}", one_line(text, 120))


def name_agent(agent):
    return AGENTS[agent]["name"] if agent in AGENTS else "Allnighter"  # it ranks, scans and makes videos by itself


def describe_team_now(rows, board, me):
    """What teammates do at this moment, in a few lines for an agent."""
    lines = []
    for name in list_names(board, me)[1:]:
        for work in find_work(rows, board, name)[:3]:
            what = work["title"] or work["what"] or (f"the step '{work['step']}'" if work["step"] else "something that has no name yet")
            lines.append(f"- {name}, {name_agent(work['agent'])}: {what}")
        if doing := read_doing(rows, name):
            lines.append(f"- {name}, by hand: {doing}")
    return "TEAMMATES RIGHT NOW, so don't do the same:\n" + "\n".join(lines[:6]) if lines else ""


def describe_people(rows, board, me):
    people = []
    for name in list_names(board, me):
        work = find_work(rows, board, name)
        theirs = [row["time"] for key, row in rows.items() if key == f"person/{name}" or key.startswith(f"active/{name}/") or row["person"] == name]
        is_here = name == me or is_active(rows.get(f"active/{name}/app"))
        people.append({
            "name": name, "agents": board.get(f"person/{name}", {}).get("agents", []), "version": board.get(f"person/{name}", {}).get("version", ""), "work": work, "doing": read_doing(rows, name), "seen": max(theirs, default=None),
            "status": "working" if work else "online" if is_here else "away" if theirs else "invited",
            "tokens": {key.partition("/")[2]: tokens for key, tokens in list_values(board, "usage").items() if key.partition("/")[0] == name},
        })
    return people


def find_old_versions(rows, board, me, needed):
    """Teammates who are here right now with an Allnighter that is older than this one needs."""
    def read(version):
        return [int(part) for part in re.findall(r"\d+", version or "0")[:3]]

    return [
        name for name in list_names(board, me)[1:]
        if any(is_active(row) for key, row in rows.items() if key.startswith(f"active/{name}/")) and read(board.get(f"person/{name}", {}).get("version")) < read(needed)
    ]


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
    for key, row in read_rows(project).items():
        if key.startswith("claim/") and row["value"] and row["value"].lower().startswith(f"{name.lower()}/"):
            set_free(project, team, team["me"] if team else "me", key.removeprefix("claim/"))
    for task_id, task in read_tasks(board).items():
        if task["status"] == "open" and task.get("person", "").lower() == name.lower():
            put(project, f"task/{task_id}", {**board[f"task/{task_id}"], "person": ""})
    where = f" They can still open {team['repository'].removesuffix('-allnighter')} on GitHub. Change that in its settings, if you want to." if team else ""
    keys = " They keep the keys that you shared, so make new ones if they must not use them." if list_values(board, "secret") else ""
    return f"{name} isn't in the team any more, and their open tasks are free.{where}{keys}"


# ---------- Before there was a team ----------

OWN_KEY = re.compile(rf"(person|active|usage|about|vote|named|talk|lessons|push|used)/{ME}(?=/|$)")
WHO = ("person", "by", "approved_by")


def take_name(project, name):
    """Until now we were "me". Under that name our votes and our chat would be lost, and a teammate would read "you" where we are meant."""
    rows = read_rows(project)
    with closing(open_board(project)) as connection:
        for key, row in rows.items():
            value, new_key = row["value"], OWN_KEY.sub(rf"\1/{name}", key)
            if value is None or row["person"] != ME:
                continue
            if key.startswith("claim/") and value:
                new = re.sub(rf"^{ME}/", f"{name}/", value)
            elif isinstance(value, dict):
                new = {field: name if field in WHO and text == ME else text for field, text in value.items()}
            else:
                new = value
            if key.startswith("usage/") and new_key != key and new_key in rows:  # we were in this team before
                new += rows[new_key]["value"] or 0
            if (new_key, new) != (key, value):  # it keeps its time, or an old idea would win against the team's newer one
                connection.execute("UPDATE OR REPLACE board SET key = ?, value = ? WHERE key = ?", (new_key, json.dumps(new), key))
        connection.commit()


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


def use_agents(project, agents):
    """Only these agents of this laptop work in this project from now on. A running Autopilot hears it with its next step."""
    from allnighter.hack_commands import list_installed_agents  # it needs this file

    if get(project, "solo"):
        raise ValueError("You play alone with one agent here. To change it: allnighter solo <agent>, or allnighter solo --off")
    installed = list_installed_agents()
    if missing := [AGENTS[agent]["name"] for agent in agents if agent not in installed]:
        raise ValueError(f"Not installed on this laptop: {', '.join(missing)}")
    if not agents:
        raise ValueError("At least one agent has to work here. To stop all work, turn Autopilot off.")
    is_usual = set(agents) == set(leave_out(installed))
    write_settings(project, {**read_settings(project), "agents": [] if is_usual else list(agents)})
    return f"{' and '.join(AGENTS[agent]['name'] for agent in agents)} {'work' if len(agents) > 1 else 'works'} here now, from the next step on."


def use_agent(project, agent, is_on):
    """One switch on the page."""
    from allnighter.hack_commands import list_agents  # it needs this file

    others = [other for other in list_agents(project) if other != agent]
    return use_agents(project, [*others, agent] if is_on else others)


def play_together(project):
    write_settings(project, {**read_settings(project), "agents": []})
    put(project, "solo", None)
    return "All of your agents may work again. To share the plan with others: allnighter team on"
