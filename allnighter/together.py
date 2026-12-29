"""Notice it when a teammate and we change the same lines, long before anybody joins the work.

Every laptop saves its folder for the team soon after a change (team_sync.py). Git can say which lines a save changed
since the last commit that we have in common, and which lines our own folder changed since then. Where two of these
places touch, `git merge` can't join them by itself. The same file alone is no reason for a warning.

Exactly one of the two is told: the one who began later. The hook uses this file too, so it needs only Python's
standard library, and it only starts Git if a teammate has changed the file that our agent edits.
"""
import re
import time
import zlib
from pathlib import Path

from allnighter.board import ACTIVE_LASTS, read_board, read_rows
from allnighter.code_version import list_changed_names, run_git
from allnighter.git_tools import git
from allnighter.hackathon import find_holder, one_line, read_tasks, share_files
from allnighter.notes import is_new
from allnighter.people import name_agent
from allnighter.push import is_in_the_middle
from allnighter.settings import read_settings
from allnighter.storage import read_last_event
from allnighter.tasks import ONE_DAY
from allnighter.team_save import read_commits, read_messages
from allnighter.team_sync import allnighter_file, read_json, read_state, read_team, write_json

WHOLE_FILE = {"first": 1, "last": 1}
PLACE = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
OPTIONS = ["-U0", "--relative", "--no-renames", "--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/"]
STILL_CHANGING = 10 * 60  # seconds since the last save
CLASH = (
    "Allnighter: {person} changed the same lines of {file} and began first: {lines} in your copy. Joining both would be a conflict. "
    "See their unfinished version with: git show {commit}:./{file}. If your change can stand on other lines, put it there. "
    "If not, go on, and say so in your last sentence. Don't copy their code, because it isn't finished."
)
RESERVED = "Allnighter: {file} belongs to the task \"{title}\", which {person}'s {agent} is doing right now. Change only what you need there."


# ---------- Which lines changed ----------

def read_changes(project, base, *what):
    """Every place that changed since `base`: {file: [{"start", "end": in the old file, "first", "last": in the new one, ...}]}.

    what: a commit, or nothing for the folder as it is right now.
    """
    changes, places, is_new_file = {}, [], False
    for line in git(project, "diff", *OPTIONS, base, *what).split("\n"):  # changed lines begin with + or -, so they are never mistaken for these
        if line.startswith("diff --git "):  # "diff --git a/menu.py b/menu.py"
            places = changes[line[len(line) // 2 + 8:]] = []
            is_new_file = False
        elif line.startswith("new file mode"):
            is_new_file = True
        elif line.startswith("Binary files "):
            places.append({"start": 0, "end": 10 ** 9, "first": 1, "last": 1, "text": 0, "new": is_new_file})
        elif found := PLACE.match(line):
            start, removed, first, added = (int(number or 1) for number in found.groups())
            start -= removed > 0  # Git counts lines from 1, and names the line before a place where something was only added
            places.append({"start": start, "end": start + removed, "first": first, "last": max(first, first + added - 1), "text": 0, "new": is_new_file})
        elif line.startswith("+") and places:
            places[-1]["text"] = zlib.crc32(line.encode("utf-8"), places[-1]["text"])  # enough to see whether both wrote the same
    return changes


def touch(ours, theirs):
    """The rule of `git merge`: both changed the same lines, or lines without an unchanged one between them, and not in the same way."""
    if all(ours[key] == theirs[key] for key in ("start", "end", "text")):
        return False
    return ours["start"] <= theirs["end"] and theirs["start"] <= ours["end"]


# ---------- What teammates changed ----------

def save_theirs(project, me):
    """After a fetch: what the newest save of each teammate's folder changed. The hook then has it ready."""
    newest, by_agent = {}, {}
    for name, commit, save in read_commits(project, "refs/allnighter-team"):
        person, _, task = name.partition("/")
        place = person, save.get("place", "")
        if person.lower() != me.lower() and save.get("saved", 0) > newest.get(place, {"saved": 0})["saved"]:
            newest[place] = {**save, "person": person, "task": task, "commit": commit}
        if task.isdecimal() and save.get("saved", 0) > by_agent.get(place, {"saved": 0})["saved"]:
            by_agent[place] = {**save, "task": task}
    for place, save in newest.items():
        if not save["task"].isdecimal() and by_agent.get(place, {}).get("stopped"):  # they typed something since, and the agent's work still waits
            save.update({key: by_agent[place].get(key, "") for key in ("task", "agent", "goal", "stopped")})
    claims, theirs = read_messages(project, "refs/allnighter-team-claims", ["by"]), []
    for save in newest.values():
        taken_by = claims.get((save["person"], int(save["task"])), {}).get("by", "") if save["task"].isdecimal() else ""
        is_ours = taken_by.lower() == me.lower() or save.get("continues", "").lower().startswith(f"{me}/".lower())  # one goes on with the other's work
        base = ""
        if not is_ours and not save.get("quiet") and time.time() - save["saved"] < ONE_DAY:
            base = (run_git(project, "merge-base", "HEAD", save["commit"]) or "").strip()
        theirs.append({
            **{key: save.get(key, "") for key in ("person", "task", "commit", "agent", "saved", "stopped", "quiet", "last")}, "goal": "" if save.get("quiet") else one_line(save.get("goal", ""), 100),
            "since": save.get("since", {}), "taken_by": taken_by, "base": base, "files": read_changes(project, base, save["commit"]) if base else {},
        })
    write_json(allnighter_file(project, "theirs.json"), theirs)


def read_theirs(project):
    return read_json(allnighter_file(project, "theirs.json"), [])


# ---------- Finding a clash ----------

def find_clashes(project, names=None):
    """Lines that a teammate and we both changed, at most one entry for each file. names: only these files, because we have just edited them.

    This starts Git once for each teammate who changed one of these files, and never otherwise.
    """
    clashes, now = {}, time.time()
    for theirs in read_theirs(project):
        shared = [name for name in theirs["files"] if (names is None or name in names) and name not in clashes]
        if not shared or now - theirs["saved"] > ONE_DAY:
            continue
        try:
            ours = read_changes(project, theirs["base"], "--", *shared)
        except ValueError:
            continue  # this laptop doesn't have that commit any more, and the next fetch brings news
        for name in shared:
            is_new_twice = name not in ours and any(place["new"] for place in theirs["files"][name]) and Path(project, name).is_file()  # Git doesn't know ours yet
            touched = [WHOLE_FILE] if is_new_twice else [place for place in ours.get(name, []) if any(touch(place, other) for other in theirs["files"][name])]
            if touched:
                clashes[name] = {
                    "file": name, "first": touched[0]["first"], "last": touched[-1]["last"], "began": theirs["since"].get(name, 0),
                    **{key: theirs[key] for key in ("person", "commit", "base", "saved")},
                }
    if not clashes:
        return []
    me, since, still_open = read_team(project)["me"], read_state(project).get("since", {}), names or list_changed_names(project)
    for name, clash in clashes.items():
        began = since.get(name, float("inf")) if name in still_open else 0  # work that is committed goes first, and what isn't saved yet comes last
        clash["we_began"] = (began, me) < (clash.pop("began"), clash["person"])
    return list(clashes.values())


def is_real(project, clash):
    """False if the work is being joined right now, or was joined already. Then the save that we compared with is old news."""
    version = (run_git(project, "rev-parse", "--verify", "--quiet", f"{clash['commit']}:./{clash['file']}") or "").strip()  # Git's name for what is in their file
    if is_in_the_middle(project):
        return False
    if not version:
        moved = git(project, "diff", "--relative", "-M", "--diff-filter=R", "--name-status", clash["base"], clash["commit"])
        return f"\t{clash['file']}\t" not in moved  # they deleted it. If they only moved it, Git joins both by itself
    is_same = (run_git(project, "hash-object", "--", clash["file"]) or "").strip() == version
    return not is_same and not run_git(project, "log", "-1", "--format=%h", f"--find-object={version}", f"{clash['base']}..HEAD")


# ---------- Telling the agent ----------

def describe_lines(clash):
    return f"line {clash['first']}" if clash["first"] == clash["last"] else f"lines {clash['first']} to {clash['last']}"


def find_reserved(project, me, name):
    """A teammate's agent is doing a task that this file belongs to. Its changes may not be here yet. Returns the task's ID and what to say."""
    rows, board = read_rows(project), read_board(project)
    for task_id, task in read_tasks(board).items():
        person, _, agent = find_holder(rows, task_id).partition("/")
        if person not in ("", "me", me) and share_files([name], task.get("files") or []):
            return task_id, RESERVED.format(file=name, title=one_line(task["title"], 100), person=person, agent=name_agent(agent))
    return "", ""


def make_edit_note(project, session_id, folder):
    """What a teammate does in the files that this conversation has just edited, and in those that both of us change. It hears the same only once.

    Also after a command, because an agent can change files with one, and because the news can arrive after the edit.
    """
    team = read_team(project)
    event = read_last_event(project, session_id) if team else None
    if event is None or event["kind"] not in ("edit", "command"):
        return ""
    edited = [Path(folder, name) for name in event["text"].split(", ")] if event["kind"] == "edit" else []
    theirs = {name for save in read_theirs(project) for name in save["files"]}
    both = sorted(theirs & set(read_state(project).get("since", {})))
    paths = list(dict.fromkeys(path.resolve() for path in [*edited, *(Path(project, name) for name in both)]))
    names = [path.relative_to(Path(project).resolve()).as_posix() for path in paths if path.is_relative_to(Path(project).resolve())]
    clashes, notes = {clash["file"]: clash for clash in find_clashes(project, names)}, []
    for name in names:
        if clash := clashes.get(name):
            about, note = ("", "") if clash["we_began"] else (clash["person"], CLASH.format(**{**clash, "commit": clash["commit"][:10]}, lines=describe_lines(clash)))
        else:
            about, note = find_reserved(project, team["me"], name)
        if is_new(project, f"{session_id} {name}", about):
            if clash and not is_real(project, clash):
                is_new(project, f"{session_id} {name}", "")  # not told, so it can still be news later
            else:
                notes.append(note)
    return "\n".join(filter(None, notes))


# ---------- What the page shows ----------

def describe_teammate(person, theirs):
    """What a teammate does, in words, and which files they have that we don't. theirs: the newest save of each of their folders."""
    save = max(theirs, key=lambda save: save["saved"], default={"saved": None, "task": "", "agent": "", "stopped": "", "taken_by": "", "goal": "", "files": {}, "since": {}, "quiet": False})
    files = sorted(save["since"], key=save["since"].get, reverse=True)  # the newest first, and without what they only pulled
    is_changing = save["saved"] and time.time() - save["saved"] < STILL_CHANGING
    by_hand = not person["work"] and bool(person["doing"] or files and not save["agent"])
    is_free = save["task"].isdecimal() and not save["taken_by"]  # somebody can go on with it
    is_left = is_free and (save["stopped"] or files and person["status"] == "away" and not is_changing)  # without the app, somebody who works looks away
    state, text = {"online": "here"}.get(person["status"], person["status"]), ""
    if person["work"]:
        work = person["work"][0]
        text = f"{name_agent(work['agent'])}: {work['title'] or work['what'] or work['step'] or 'at work'}"
    elif person["doing"]:
        state, text = "working", person["doing"]
    elif is_left:
        state, text = "stopped", f"{name_agent(save['agent'])} stopped at {save['stopped']}: {save['goal']}" if save["stopped"] else f"Away, and this is unfinished: {save['goal']}"
    elif by_hand and is_changing:
        state, text = "working", "Changes files by hand"
    if state == "working" and time.time() - max(person["seen"] or 0, save["saved"] or 0) > ACTIVE_LASTS:
        state = "no news"  # a claimed task lasts 45 minutes, also when the laptop is closed
    return {
        "name": person["name"], "state": state, "text": text, "files": files[:3], "more": len(files[3:]), "by_hand": by_hand,
        "task": save["task"] if is_left and not person["work"] else "", "agent": save["agent"], "goal": save["goal"], "last": save.get("last", ""),
        "saved": save["saved"], "seen": person["seen"], "shares": not save["quiet"],
    }


def describe_clash(clash):
    place = f"{clash['person']} and you changed the same lines of {clash['file']}: {describe_lines(clash)}."
    if clash["we_began"]:
        return {**clash, "text": f"{place} You were first, so {clash['person']} fits in."}
    return {**clash, "text": f"{place} {clash['person']} was first, so change yours until both fit. An agent of yours that is at work hears this by itself.", "wish": (
        f"{clash['person']} and we changed the same lines of {clash['file']}: {describe_lines(clash)} in our copy. {clash['person']} was first. Change ours so that both fit together and nothing of ours is lost, "
        f"then run the tests. See their unfinished version with: git show {clash['commit'][:10]}:./{clash['file']}")}


def describe_together(project, people):
    """For every page: what each teammate is doing, and where their changes and ours don't fit together. people: from describe_people, we first."""
    theirs, path = read_theirs(project), allnighter_file(project, "theirs.json")
    return {
        "teammates": [describe_teammate(person, [save for save in theirs if save["person"].lower() == person["name"].lower()]) for person in people[1:]],
        "clashes": [describe_clash(clash) for clash in find_clashes(project) if is_real(project, clash)],
        "news": path.stat().st_mtime if path.exists() else None,  # when we last reached GitHub
        "shares": not read_settings(project)["quiet"],
    }
