"""Open an agent in a terminal, inside the page or in a window of its own. There a person can type anything, answer, approve and see changes.

Allnighter's page is the plan, and the agent's terminal is the workplace. The hook records what happens there as always,
so the other agents and teammates still hear about it.
"""
import os
import re
import shlex
import shutil
import subprocess

from allnighter.agents import AGENTS
from allnighter.board import get, put, release, say_stopped
from allnighter.hack_commands import get_person, list_agents, share
from allnighter.hackathon import take_next
from allnighter.locks import take
from allnighter.people import name_agent
from allnighter.roles import can_edit
from allnighter.settings import get_saved_role
from allnighter.storage import read_events
from allnighter.tasks import NAMES_STEP, RUN_PROMPT, TOGETHER_PROMPT, get_task, make_continue_prompt, name_step
from allnighter.team import find_planned, find_save, list_unjoined, take_over
from allnighter.team_notes import allnighter_command
from allnighter.team_sync import fetch_everything, read_team
from allnighter.terminal import can_show


def open_window(command, folder):
    """A terminal that the person can see and type in."""
    if os.name != "nt":
        raise ValueError(f"Open a terminal and run: cd {shlex.quote(str(folder))} && {shlex.join(command)}")
    subprocess.Popen(command, cwd=folder, creationflags=subprocess.CREATE_NEW_CONSOLE)


def open_agent(project, agent, *options, show=None):
    """show: puts the program into a terminal of the page and returns it. Without it, the program gets a window of its own."""
    details = AGENTS[agent]
    program = shutil.which(details["program"])
    if program is None:
        raise ValueError(f"{details['name']} is not installed on this laptop.")
    limits = [] if can_edit(project, get_saved_role(project, agent)) else details["reviewer_options"]
    command = [program, *limits, *options]
    return show(command, agent) if show else open_window(command, project)


def open_for_step(project, agent, show=None):
    """Begin the next step in a terminal. As with `allnighter run`, nobody else gets this step meanwhile."""
    step, task, owner = take_next(project, get_person(project), agent)
    if owner:
        raise ValueError(f"{owner} is already doing the step '{step}'.")
    # All in one line, because a line break ends the command when Windows starts an agent through a .cmd file.
    prompt = f"{TOGETHER_PROMPT}: `{allnighter_command()} next {agent}`. First tell me what you would do, then wait for my answer. {NAMES_STEP}{name_step(step, task)}"
    return open_agent(project, agent, *AGENTS[agent]["open_options"], prompt, show=show)


def open_conversation(project, events, show=None):
    """Open the newest conversation of these events again."""
    own = [event for event in events if event["kind"] not in ("received", "role")]  # a teammate's conversation isn't on this laptop
    if not own:
        raise ValueError("This conversation isn't on this laptop.")
    agent, conversation = own[-1]["agent"], own[-1]["session_id"]
    if not re.fullmatch(r"[\w-]+", conversation):
        raise ValueError("This conversation has no ID that can be opened.")
    return open_agent(project, agent, *AGENTS[agent]["resume_options"], conversation, show=show)


def continue_work(project, agent, person, task_id, terminals):
    """Go on with work that a teammate's agent left unfinished. terminals: None for a window of its own.

    It gets a folder of its own. Otherwise this project would stay on that work's branch, and so would everything that the agents build next.
    """
    fetch_everything(project)
    holder, planned = take_planned(project, agent, find_save(project, person, task_id)["goal"])
    try:
        folder, _, number = take_over(project, person, task_id, beside=True)
    except ValueError:
        release(project, holder)
        raise
    fetch_everything(project)  # so that the page knows at once that we have it
    show = show_taken(project, folder, holder, planned, terminals) if terminals else None
    return open_agent(folder, agent, *AGENTS[agent]["open_options"], make_continue_prompt(number, get_saved_role(folder, agent)), show=show)


def take_planned(project, agent, goal):
    """If this work is a task of our plan, nobody else may begin it meanwhile. Returns (we, the task's ID or "")."""
    planned = find_planned(project, goal)
    holder = f"{get_person(project)}/{agent}+taken"  # not the agent's usual name, because it gives that lock back when it takes its next step here
    owner = take(project, read_team(project), planned, holder) if planned else holder
    if owner != holder:
        name, _, busy = owner.partition("/")
        raise ValueError(f"{name}'s {name_agent(busy.partition('+')[0])} is doing this task right now.")
    return holder, planned


def open_taken(project, agent, place, terminals):
    """The way back to work that we took over. The page Agents doesn't know its conversation, because it belongs to another folder."""
    work = next((work for work in list_unjoined(project) if str(work["folder"]) == place), None)
    if work is None:
        raise ValueError("This work is in the project already, or its folder is gone.")
    folder, events = work["folder"], read_events(work["folder"])
    spoken = [event for event in events if event["kind"] not in ("received", "role")]
    holder, planned = take_planned(project, spoken[-1]["agent"] if spoken else agent, work["goal"])
    show = show_taken(project, folder, holder, planned, terminals) if terminals else None
    if spoken:
        return open_conversation(folder, events, show)
    number = next(event["id"] for event in events if event["kind"] == "received")
    return open_agent(folder, agent, *AGENTS[agent]["open_options"], make_continue_prompt(number, get_saved_role(folder, agent)), show=show)


def show_taken(project, folder, holder, planned, terminals):
    """Its terminal. When it ends, teammates must not go on reading that we are at work. Each of the two folders has a board of its own."""
    person, _, who = holder.partition("/")

    def give_back(terminal):
        for place in (folder, project):
            if planned and get(place, f"claim/{planned}") == holder:
                put(place, f"claim/{planned}", "")
            say_stopped(place, person, terminal.started, lambda name: name == who)
            share(place)

    return lambda command, agent: terminals.start(command, folder, agent, give_back)


def show_in(project, worker, terminals):
    """Puts a program into a terminal of the page. When it ends, somebody else may do what this agent had taken."""
    def give_back(terminal):
        is_elsewhere = worker.job and not worker.job["ended"] or any(other.agent == terminal.agent for other in terminals.open.values())
        if is_elsewhere:
            return  # it can be the other one's step
        person = get_person(project)
        release(project, f"{person}/{terminal.agent}", terminal.started - 2)  # it took its step just before
        say_stopped(project, person, terminal.started, lambda who: who == terminal.agent)

    return lambda command, agent: terminals.start(command, project, agent, give_back)


def find_last_step(project, job):
    """The record of the step that this job did, or [] if it ended before an agent began."""
    return [event for event in read_events(project) if job and event["time"] >= job["started"] and event["kind"] == "prompt" and event["text"].startswith(RUN_PROMPT)]


def open_from_page(project, worker, terminals, data):
    """What the page's buttons ask for. Returns the terminal, if it opens inside the page. A free conversation is always possible, also while an agent works on a step."""
    job = worker.job
    is_free = not (data.get("task") or data.get("last_step") or data.get("together"))
    if job and not job["ended"] and not is_free:
        raise ValueError("An agent is working on a step. Stop it first, or open an agent on the page Agents.")
    show = show_in(project, worker, terminals) if data.get("here") and can_show() else None
    if data.get("task"):
        return open_conversation(project, get_task(read_events(project), data["task"])["events"], show)
    if data.get("last_step"):
        steps = find_last_step(project, job)
        if not steps:
            raise ValueError("The agent ended before its conversation began.")
        return open_conversation(project, steps, show)
    if data.get("agent") not in list_agents(project):
        raise ValueError("Choose an agent that is installed on this laptop.")
    if data.get("folder"):
        return open_taken(project, data["agent"], data["folder"], terminals if show else None)
    if data.get("continue_task"):
        return continue_work(project, data["agent"], str(data.get("person", "")), int(data["continue_task"]), terminals if show else None)
    return open_for_step(project, data["agent"], show) if data.get("together") else open_agent(project, data["agent"], show=show)
