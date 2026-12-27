"""The commands a person types.

The `lobby room` commands are in room_commands.py, and `lobby pr` is in pull_request.py.
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from lobby.agents import AGENTS
from lobby.setup_project import find_project, find_test_commands, turn_on


def is_installed(agent):
    return shutil.which(AGENTS[agent]["program"]) is not None


def run_on(options):
    project = Path.cwd()
    agents = [agent for agent in AGENTS if is_installed(agent)]
    test_commands = options.test or find_test_commands(project)
    turn_on(project, test_commands, agents)

    print("Lobby is on. It is recording this project on your computer only.")
    print("Agents:", ", ".join(AGENTS[agent]["name"] for agent in agents) or "none found")
    if test_commands:
        print("Commands that count as proof:", ", ".join(test_commands))
        print('Not right? Run: lobby on --test "your test command"')
    else:
        print('No tests found. Add them with: lobby on --test "your test command"')
    print("Restart any agent that is already open.")
    if "codex" in agents:
        print("Codex: open it here once, trust the folder, then type /hooks and approve Lobby.")
    return 0


def get_project():
    project = find_project(Path.cwd())
    if project is None:
        raise ValueError("Lobby isn't on for this project yet. Run: lobby on")
    return project


def run_continue(options):
    from lobby.handoff import create_handoff  # LangGraph is slow to load, so wait until we need it

    project = get_project()
    print(create_handoff(project, options.agent, options.ai_summary))
    return 0 if options.no_open else open_agent(project, options.agent)


def open_agent(project, agent_id):
    from lobby.handoff import CONTINUE_PROMPT

    agent = AGENTS[agent_id]
    if not is_installed(agent_id):
        print(f"{agent['name']} is not installed. The handoff is saved in .lobby/handoff.md")
        return 1

    print(f"Opening {agent['name']}...")
    command = [shutil.which(agent["program"]), *agent["open_options"], CONTINUE_PROMPT]
    return subprocess.run(command, cwd=project).returncode


def run_open(options):
    from lobby.web import open_page

    return open_page(get_project(), options.port, options.no_browser)


def run_room(options):
    from lobby.room_commands import ACTIONS  # loads the web server, so wait until we need it

    return ACTIONS[options.action](get_project(), options) or 0


def run_pr(options):
    from lobby.pull_request import ACTIONS

    return ACTIONS[options.action](get_project(), options) or 0


def add_pr_commands(commands):
    pr = commands.add_parser("pr", help="pass work on through a GitHub pull request")
    pr.set_defaults(run=run_pr)
    actions = pr.add_subparsers(dest="action", required=True, metavar="action")

    actions.add_parser("share", help="post your handoff on this branch's pull request")

    take = actions.add_parser("take", help="continue the work on a pull request")
    take.add_argument("number", type=int, help="the pull request's number")
    take.add_argument("agent", choices=AGENTS)
    take.add_argument("--no-open", action="store_true", help="only save the handoff")


def add_room_commands(commands):
    room = commands.add_parser("room", help="work on this project with friends")
    room.set_defaults(run=run_room)
    actions = room.add_subparsers(dest="action", required=True, metavar="action")

    create = actions.add_parser("create", help="open a room on this computer")
    create.add_argument("--name", help="the name your friends will see")
    create.add_argument("--port", type=int, default=8766)

    join = actions.add_parser("join", help="join a friend's room")
    join.add_argument("link")
    join.add_argument("--name", help="the name your friends will see")

    actions.add_parser("approve", help="let a friend in").add_argument("number")
    actions.add_parser("remove", help="remove someone from the room").add_argument("name")
    actions.add_parser("list", help="see people and shared handoffs")
    actions.add_parser("share", help="share your current handoff")

    take = actions.add_parser("take", help="continue a friend's work")
    take.add_argument("handoff", type=int, help="the handoff's number")
    take.add_argument("agent", choices=AGENTS)
    take.add_argument("--no-open", action="store_true", help="only save the handoff")

    actions.add_parser("leave", help="leave the room")


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="lobby", description="Continue any coding task in any AI agent.")
    commands = parser.add_subparsers(required=True, metavar="command")

    on = commands.add_parser("on", help="start recording in this project")
    on.add_argument("--test", action="append", metavar="COMMAND", help="a command that tests this project")
    on.set_defaults(run=run_on)

    continue_command = commands.add_parser("continue", help="continue the task in another agent")
    continue_command.add_argument("agent", choices=AGENTS)
    continue_command.add_argument("--ai-summary", action="store_true", help="ask the agent for a short summary")
    continue_command.add_argument("--no-open", action="store_true", help="write the handoff without opening the agent")
    continue_command.set_defaults(run=run_continue)

    open_command = commands.add_parser("open", help="see the proof, timeline and handoff in your browser")
    open_command.add_argument("--port", type=int, default=8765)
    open_command.add_argument("--no-browser", action="store_true", help="start the page without opening it")
    open_command.set_defaults(run=run_open)

    add_room_commands(commands)
    add_pr_commands(commands)

    # Agents often print symbols that the default Windows terminal can't show.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    options = parser.parse_args(arguments)
    try:
        return options.run(options)
    except ValueError as error:
        print(error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
