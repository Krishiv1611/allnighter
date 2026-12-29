"""The commands a person types.

After `allnighter on`, the agents share context by themselves. Everything else is optional.
The hackathon commands are in hack_commands.py, `allnighter team` is in team.py, `allnighter room` in room_commands.py and `allnighter pr` in pull_request.py.
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from allnighter.agents import AGENTS
from allnighter.code_version import run_git
from allnighter.hack_commands import add_commands
from allnighter.roles import add_role, can_edit, check_role, describe_role, read_roles, remove_role
from allnighter.settings import find_project, get_saved_role, get_test_commands, read_settings
from allnighter.setup_project import remember_project, turn_on
from allnighter.storage import read_events
from allnighter.tasks import find_choices, find_tasks, make_continue_prompt
from allnighter.team_sync import read_team, start_saving


def is_installed(agent):
    return shutil.which(AGENTS[agent]["program"]) is not None


def get_project():
    project = find_project(Path.cwd())
    if project is None:
        raise ValueError("Allnighter isn't on for this project yet. Run: allnighter on")
    return project


# ---------- allnighter on ----------

def read_choices(project, choices):
    """Turn ["codex=reviewer"] into {"codex": "reviewer"}."""
    roles = {}
    for choice in choices or []:
        agent, _, role = choice.partition("=")
        if agent not in AGENTS or not role:
            raise ValueError(f"Write a role like this: --role codex=reviewer. Agents: {', '.join(AGENTS)}")
        check_role(project, role)
        roles[agent] = role
    return roles


def run_on(options):
    connect_agents(Path.cwd(), options.test, read_choices(Path.cwd(), options.role), options.start)
    return 0


def connect_agents(project, test=None, new_roles=None, start_command=None):
    agents = [agent for agent in AGENTS if is_installed(agent)]
    turn_on(project, test, agents, new_roles, start_command)
    remember_project(project)
    roles = read_settings(project)["roles"]
    test_commands = get_test_commands(project)

    print(f"Allnighter is set up in {project}. Recording starts when an agent sends its first message.")
    print("Allnighter keeps its record on this computer.\n")
    for agent in agents:
        print(f"  {AGENTS[agent]['name']}: {roles.get(agent, 'builder')}")
    if not agents:
        print("  No agents found. Install Claude Code, Codex or Antigravity, then run this again.")
    if test_commands:
        print("\nTests that count as proof:", ", ".join(test_commands))
    else:
        print('\nAllnighter hasn\'t recognised a test yet. Set yours with: allnighter on --test "..."')
    if run_git(project, "rev-parse", "--git-dir") is None:
        print("\nThis folder isn't a Git project yet. Run git init, then allnighter on again. That keeps your agents' settings out of your commits.")
    print("\nRestart any agent that is already open. Then use your agents as usual.")
    if "codex" in agents:
        print("Codex needs one approval: open it here, trust the folder, type /hooks and approve Allnighter.")


# ---------- allnighter continue ----------

def choose_task(project, task_id):
    """Use the task the person named. If more than one is possible, ask."""
    if task_id is not None:
        return task_id

    events = read_events(project)
    choices = find_choices(events)
    if not choices:
        raise ValueError("Nothing has been recorded yet. Work with an agent first.")

    task = choices[0]
    if len(choices) > 1:
        for number, choice in enumerate(choices, start=1):
            print(f"  {number}. Task {choice['id']}: {choice['goal'][:80]}")
        if not sys.stdin.isatty():
            raise ValueError("Several tasks are open. Choose one with: --task <id>")
        answer = input("Which task? (Enter = 1) ").strip() or "1"
        if not answer.isdigit() or not 1 <= int(answer) <= len(choices):
            raise ValueError("That isn't one of the tasks.")
        task = choices[int(answer) - 1]

    print(f"Continuing task {task['id']}: {task['goal'][:80]}")
    newest = find_tasks(events)[0]
    if not newest["has_work"] and newest["id"] != task["id"]:
        print(f"Skipped a newer question: {newest['goal'][:80]}")
    return task["id"]


def run_continue(options):
    from allnighter.handoff import create_handoff  # LangGraph is slow to load, so wait until we need it

    project = get_project()
    task_id = choose_task(project, options.task)
    role = options.role or get_saved_role(project, options.agent)
    check_role(project, role)
    print(create_handoff(project, options.agent, options.ai_summary, task_id, role))
    return 0 if options.no_open else open_agent(project, options.agent, task_id, role)


def make_open_command(program, agent_id, task_id, role, may_edit):
    agent = AGENTS[agent_id]
    role_options = [] if may_edit else agent["reviewer_options"]
    return [program, *role_options, *agent["open_options"], make_continue_prompt(task_id, role)]


def open_agent(project, agent_id, task_id, role=None):
    role = role or get_saved_role(project, agent_id)
    check_role(project, role)
    name = AGENTS[agent_id]["name"]
    program = shutil.which(AGENTS[agent_id]["program"])
    if program is None:
        print(f"{name} is not installed. The handoff is saved in .allnighter/handoff.md")
        return 1

    print(f"Opening {name}...")
    return subprocess.run(make_open_command(program, agent_id, task_id, role, can_edit(project, role)), cwd=project).returncode


# ---------- The other commands ----------

def run_open(options):
    from allnighter.web import open_page

    return open_page(get_project(), options.port, options.no_browser)


def run_role(options):
    project = get_project()
    if options.action == "add":
        name = add_role(project, options.name, options.text, not options.no_edit)
        print(f"Saved. Give it to an agent with: allnighter on --role codex={name}")
    elif options.action == "remove":
        remove_role(project, options.name)
        print("Removed. Agents that had this role are Builders again.")
    else:
        print("\n".join(describe_role(project, name).removeprefix("Your role is ") for name in read_roles(project)))
    if options.action != "list" and read_team(project):
        start_saving(project, now=True)
    return 0


def run_pr(options):
    from allnighter.pull_request import ACTIONS

    return ACTIONS[options.action](get_project(), options) or 0


def run_team(options):
    from allnighter import team

    return team.run_on(options) if options.action == "on" else team.ACTIONS[options.action](get_project(), options)


def run_room(options):
    from allnighter.room_commands import ACTIONS  # loads the web server, so wait until we need it

    return ACTIONS[options.action](get_project(), options) or 0


# ---------- Reading what the person typed ----------

def add_agent_options(command):
    command.add_argument("agent", choices=AGENTS)
    command.add_argument("--role", help="only for this time; the saved role is the default")
    command.add_argument("--no-open", action="store_true", help="only save the handoff")


def add_task_option(command):
    command.add_argument("--task", type=int, metavar="ID", help="which task, if there are several")


def add_page_options(command):
    command.add_argument("--no-browser", action="store_true", help="start the page without opening it")


def add_pr_commands(commands):
    pr = commands.add_parser("pr", help="pass work on through a GitHub pull request")
    pr.set_defaults(run=run_pr)
    actions = pr.add_subparsers(dest="action", required=True, metavar="action")

    add_task_option(actions.add_parser("share", help="post your handoff on this branch's pull request"))

    take = actions.add_parser("take", help="continue the work on a pull request")
    take.add_argument("number", type=int, help="the pull request's number")
    add_agent_options(take)


def add_role_commands(commands):
    role = commands.add_parser("role", help="make a role of your own, such as tester")
    role.set_defaults(run=run_role)
    actions = role.add_subparsers(dest="action", required=True, metavar="action")
    add = actions.add_parser("add", help="for example: tester \"write tests for new code, and run them\"")
    add.add_argument("name")
    add.add_argument("text", help="what an agent with this role does")
    add.add_argument("--no-edit", action="store_true", help="it only checks and reports, so its edit tools are refused")
    actions.add_parser("remove", help="delete a role that you made").add_argument("name")
    actions.add_parser("list", help="see all roles")


def add_team_commands(commands):
    team = commands.add_parser("team", help="finish each other's work, from anywhere (experimental)")
    team.set_defaults(run=run_team)
    actions = team.add_subparsers(dest="action", required=True, metavar="action")

    actions.add_parser("on", help="connect this project's GitHub collaborators").add_argument("--yes", action="store_true", help="you agreed already, in the app")
    actions.add_parser("off", help="stop saving, and delete your saves")
    actions.add_parser("list", help="who is in the team, and who is working right now")
    actions.add_parser("add", help="invite somebody").add_argument("person", help="their GitHub name")
    actions.add_parser("remove", help="take somebody out of the team").add_argument("person", help="their GitHub name")

    take = actions.add_parser("take", help="for agents: continue a teammate's work")
    take.add_argument("person", help="the teammate's GitHub name")
    take.add_argument("task", type=int, nargs="?", help="the task's number; their newest one if left out")
    take.add_argument("--anyway", action="store_true", help="even if somebody else has it")


def add_room_commands(commands):
    room = commands.add_parser("room", help="work on this project with friends (experimental)")
    room.set_defaults(run=run_room)
    actions = room.add_subparsers(dest="action", required=True, metavar="action")

    create = actions.add_parser("create", help="open a room on this computer")
    create.add_argument("--name", help="the name your friends will see")
    create.add_argument("--port", type=int, default=8766)
    add_page_options(create)

    join = actions.add_parser("join", help="join a friend's room")
    join.add_argument("link")
    join.add_argument("--name", help="the name your friends will see")
    add_page_options(join)

    actions.add_parser("approve", help="let a friend in").add_argument("number")
    actions.add_parser("remove", help="remove someone from the room").add_argument("name")
    actions.add_parser("list", help="see people and shared handoffs")
    add_task_option(actions.add_parser("share", help="share your current handoff"))

    take = actions.add_parser("take", help="continue a friend's work")
    take.add_argument("handoff", type=int, help="the handoff's number")
    add_agent_options(take)

    actions.add_parser("leave", help="leave the room")


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="allnighter", description="Your AI agents share one project's context.")
    commands = parser.add_subparsers(required=True, metavar="command")

    on = commands.add_parser("on", help="connect the agents to this project")
    on.add_argument("--role", action="append", metavar="AGENT=ROLE", help="for example: codex=reviewer")
    on.add_argument("--test", action="append", metavar="COMMAND", help="a command that tests this project")
    on.add_argument("--start", metavar="COMMAND", help="the command that starts your app, so that checks and recordings can start it")
    on.set_defaults(run=run_on)

    open_command = commands.add_parser("open", help="open the app: the plan, rivals, proof, video and agents")
    open_command.add_argument("--port", type=int, default=8765)
    add_page_options(open_command)
    open_command.set_defaults(run=run_open)

    continue_command = commands.add_parser("continue", help="open another agent on a task straight away")
    add_agent_options(continue_command)
    add_task_option(continue_command)
    continue_command.add_argument("--ai-summary", action="store_true", help="ask the agent for a short summary")
    continue_command.set_defaults(run=run_continue)

    add_commands(commands, get_project)
    add_role_commands(commands)
    add_team_commands(commands)
    add_room_commands(commands)
    add_pr_commands(commands)

    # Agents often print symbols that the default Windows terminal can't show.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    # And agents write their files in UTF-8. Windows would read them from a pipe in an old alphabet.
    if hasattr(sys.stdin, "reconfigure") and not sys.stdin.isatty():
        sys.stdin.reconfigure(encoding="utf-8-sig", errors="replace")

    # Everything after "--" is a command to run, as in: allnighter evidence run "..." -- python agent.py
    arguments = sys.argv[1:] if arguments is None else arguments
    split = arguments.index("--") if "--" in arguments else len(arguments)
    options = parser.parse_args(arguments[:split])
    options.command = arguments[split + 1:]
    try:
        return options.run(options)
    except (ValueError, OSError, RuntimeError) as error:
        print(error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
