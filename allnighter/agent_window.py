"""Open an agent in a window of its own, where a person can type anything, answer, approve and see changes.

Allnighter's page is the plan, and the agent's own window is the workplace. The hook records what happens there as always,
so the other agents and teammates still hear about it.
"""
import os
import re
import shlex
import shutil
import subprocess

from allnighter.agents import AGENTS
from allnighter.hack_commands import get_person, list_agents
from allnighter.hackathon import take_next
from allnighter.roles import can_edit
from allnighter.settings import get_saved_role
from allnighter.storage import read_events
from allnighter.tasks import NAMES_STEP, RUN_PROMPT, TOGETHER_PROMPT, get_task, name_step
from allnighter.team_notes import allnighter_command


def open_window(command, folder):
    """A terminal that the person can see and type in."""
    if os.name != "nt":
        raise ValueError(f"Open a terminal and run: cd {shlex.quote(str(folder))} && {shlex.join(command)}")
    subprocess.Popen(command, cwd=folder, creationflags=subprocess.CREATE_NEW_CONSOLE)


def open_agent(project, agent, *options):
    details = AGENTS[agent]
    program = shutil.which(details["program"])
    if program is None:
        raise ValueError(f"{details['name']} is not installed on this laptop.")
    limits = [] if can_edit(project, get_saved_role(project, agent)) else details["reviewer_options"]
    open_window([program, *limits, *options], project)


def open_for_step(project, agent):
    """Begin the next step in a window. As with `allnighter run`, nobody else gets this step meanwhile."""
    step, task, owner = take_next(project, get_person(project), agent)
    if owner:
        raise ValueError(f"{owner} is already doing the step '{step}'.")
    # All in one line, because a line break ends the command when Windows starts an agent through a .cmd file.
    prompt = f"{TOGETHER_PROMPT}: `{allnighter_command()} next {agent}`. First tell me what you would do, then wait for my answer. {NAMES_STEP}{name_step(step, task)}"
    open_agent(project, agent, *AGENTS[agent]["open_options"], prompt)


def open_conversation(project, events):
    """Open the newest conversation of these events again."""
    own = [event for event in events if event["kind"] not in ("received", "role")]  # a teammate's conversation isn't on this laptop
    if not own:
        raise ValueError("This conversation isn't on this laptop.")
    agent, conversation = own[-1]["agent"], own[-1]["session_id"]
    if not re.fullmatch(r"[\w-]+", conversation):
        raise ValueError("This conversation has no ID that can be opened.")
    open_agent(project, agent, *AGENTS[agent]["resume_options"], conversation)


def open_from_page(project, job, data):
    """What the page's buttons ask for. A free conversation is always possible, also while an agent works on a step."""
    is_free = not (data.get("task") or data.get("last_step") or data.get("together"))
    if job and not job["ended"] and not is_free:
        raise ValueError("An agent is working on a step. Stop it first, or open an agent on the page Agents.")
    if data.get("task"):
        return open_conversation(project, get_task(read_events(project), data["task"])["events"])
    if data.get("last_step"):
        steps = [event for event in read_events(project) if job and event["time"] >= job["started"] and event["kind"] == "prompt" and event["text"].startswith(RUN_PROMPT)]
        if not steps:
            raise ValueError("The agent ended before its conversation began.")
        return open_conversation(project, steps)
    if data.get("agent") not in list_agents(project):
        raise ValueError("Choose an agent that is installed on this laptop.")
    return open_for_step(project, data["agent"]) if data.get("together") else open_agent(project, data["agent"])
