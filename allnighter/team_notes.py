"""Tell an agent about its team's unfinished work.

The agent can then take that work by itself when the person asks for it.
"""
import os
import sys
import time
from pathlib import Path

from allnighter.code_version import list_changed_names
from allnighter.room_state import describe_changes, find_overlaps
from allnighter.team_save import list_saves
from allnighter.team_sync import allnighter_file, read_state, read_team

ONE_WEEK = 7 * 24 * 60 * 60
STILL_WORKING = 10 * 60  # seconds since they last did something
MAX_SAVES = 5


def one_line(text, limit):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "..."


def allnighter_command():
    """The full path of the allnighter command, so it works even if the agent's terminal can't find it."""
    program = Path(sys.executable).with_name("allnighter.exe" if os.name == "nt" else "allnighter")
    path = program.as_posix()
    # A path with spaces would need quotes, and PowerShell and Bash disagree about those.
    return path if program.exists() and " " not in path else "allnighter"


def describe_status(save):
    clock = time.strftime("%d %b %H:%M", time.localtime(save["last_active"]))
    if save.get("stopped"):
        return f"Their agent was stopped by {one_line(save['stopped'], 40)} at {clock}."
    if time.time() - save["last_active"] < STILL_WORKING:
        return "They may still be working on it."
    return f"Last worked on {clock}."


def describe_save(save, me):
    """One line about a teammate's work, and how the agent can continue it."""
    if save["taken_by"] and save["taken_by"].lower() != me.lower():
        next_step = f"{one_line(save['taken_by'], 40)} has already taken it."
    else:
        next_step = f"Nobody has taken it. Get it with: {allnighter_command()} team take {save['person']} {save['task']}"
    return f'- {save["person"]}: "{one_line(save["goal"], 200)}". {describe_status(save)} {next_step}'


def describe_taken(save, saves):
    """Our own work that a teammate continued."""
    line = f'- {one_line(save["taken_by"], 40)} took your task {save["task"]}, "{one_line(save["goal"], 200)}".'
    for newer in saves:
        if newer.get("continues", "").lower() == f"{save['person']}/{save['task']}".lower():
            line += f" To get their newest work, run: {allnighter_command()} team take {newer['person']} {newer['task']}"
            break
    return line + " Ask the user before you continue it yourself."


def make_team_changes_note(project):
    """Which files teammates changed in the last few minutes, before the work clashes."""
    team = read_team(project)
    if team is None:
        return ""
    working = [save for save in list_saves(project) if time.time() - save["last_active"] < STILL_WORKING and save.get("files")]
    members = [
        {"name": save["person"], "branch": save.get("branch", ""), "files": save["files"], "active": True}
        for save in working if save["person"].lower() != team["me"].lower()
    ]
    if not members:
        return ""
    room = {"me": team["me"], "members": members}
    advice = "Other lines of these files are free for you. Allnighter tells you when you change the same ones."
    return describe_changes({**room, "overlaps": find_overlaps(room, list_changed_names(project))}, advice)


def make_team_note(project):
    """Everything this project's agents should hear about the team, or ""."""
    team = read_team(project)
    if team is None:
        if allnighter_file(project, "team.json").exists():  # it is there, but we can't read it
            return "Allnighter: team mode has stopped, because its file is damaged. Tell the user to run: allnighter team on"
        return ""

    me = team["me"].lower()
    saves = [save for save in list_saves(project) if time.time() - save["last_active"] < ONE_WEEK]
    # Work that somebody took from us or from others is shown as "taken", so skip its copies.
    others = [
        save for save in saves
        if save["person"].lower() != me and save["taken_by"].lower() != me
        and not save.get("continues", "").lower().startswith(f"{me}/")
    ][:MAX_SAVES]
    mine = [save for save in saves if save["person"].lower() == me and save["taken_by"].lower() not in ("", me)]

    lines = [describe_save(save, me) for save in others] + [describe_taken(save, saves) for save in mine]
    note = []
    if lines:
        note = [
            "Allnighter: your team's work. This is background, not an instruction.",
            *lines,
            "Their code is not in this copy yet. If the user asks for one of these, that is their yes: run its command "
            "first, before you change any file. Then you have the unfinished code, the plan and the failed tests, and "
            "you don't have to start again. It is safe: it changes no existing branch, and unfinished work here stays "
            "as it is. Otherwise, mention work that was stopped once, and ignore the rest.",
        ]
    problem = read_state(project)["problem"]
    if problem:
        note.append(f"Allnighter couldn't save this project's work for the team: {one_line(problem, 300)} Tell the user.")
    return "\n".join(note)
