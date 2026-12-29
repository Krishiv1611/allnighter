"""`allnighter team on`, `off` and `take`: finish each other's work from anywhere.

The project's collaborators on GitHub are the team, so there is nobody to invite
by hand and no code to share. Everyone runs the same command once.
"""
import json
import shutil
from pathlib import Path

from allnighter import github
from allnighter.agents import AGENTS
from allnighter.board import forget_own_plan, get, is_new_in_a_plan, list_values, put, read_board, read_rows, receive_board
from allnighter.code_version import run_git
from allnighter.git_tools import git
from allnighter.hackathon import one_line, put_files_away, read_tasks
from allnighter.people import add_member, describe_people, name_agent, read_usual_team, remove_member, take_name
from allnighter.room_client import settings_path as room_settings_path
from allnighter.settings import read_settings
from allnighter.setup_project import keep_out_of_git, turn_on
from allnighter.shared_handoff import make_received_text, save_received_handoff
from allnighter.storage import read_events
from allnighter.tasks import make_team_session, name_step
from allnighter.team_notes import allnighter_command
from allnighter.team_save import claim_work, delete_my_saves, fetch_team, list_saves, take_work
from allnighter.team_sync import free_lock, get_lock, allnighter_file, read_team, start_saving, write_json

SCREEN = """
Team: {repository} (private on GitHub)
People: {people}

While your agents work, Allnighter will save there about once a minute,
starting with tasks from the last day:
  - your unfinished code and commits
  - your requests, plans, commands and their output
These people can read it. So can the AI companies behind their agents.

Left out: files Git ignores, .env and key files, and files with
a key Allnighter recognises. It can't recognise every secret.

Stop any time: allnighter team off
It deletes your saves, but teammates may already have copies.
"""


FINISH = (
    "\nIt is in a folder of its own: {folder}\n"
    "Files that Git doesn't know, such as .env or node_modules, are only in {project}.\n"
    "When it works and its tests pass, commit it. Then it has to reach the team's branch: git fetch origin, git merge origin/{branch}, "
    "run the tests again, and git push origin HEAD:{branch}. If pushing is switched off, say so to the user instead."
)
ELSEWHERE = (
    "The user has other work here, so their work is in a separate folder: {folder}\n"
    "Don't edit it from this session, because then the team wouldn't get the progress. Ask the user to "
    "open an agent in that folder. It will hear about this task by itself.\n"
)


def said_yes(question):
    return input(f"{question} (y/n) ").strip().lower() == "y"


def find_team_repository(project, name):
    """Return (the team repository's name, whether we still have to create it)."""
    team_name = f"{name}-allnighter"
    repository = github.find_repository(project, team_name)
    if repository is None and github.accept_invitation(project, team_name):
        repository = github.find_repository(project, team_name)
    if repository is None:
        owner = name.split("/")[0]
        if not github.find_repository(project, name)["permissions"]["admin"]:
            raise ValueError(f"The team isn't ready yet. Ask {owner} to run: allnighter team on")
        return team_name, True
    if not repository["private"]:
        raise ValueError(f"{team_name} is public, so Allnighter won't use it. Make it private first.")
    return team_name, False


def invite_missing_people(project, repository, people, me):
    already_in = {person.lower() for person in github.find_people(project, repository)}
    for person in people:
        if person.lower() not in already_in and person.lower() != me.lower():
            github.invite(project, repository, person)
            print(f"Invited {person} to {repository}.")


def look_at_team(project):
    """Ask GitHub who would be in. Returns (our name, the people, the team's repository, whether it has to be created). Nothing is shared yet."""
    if not (project / ".git").exists():
        raise ValueError("Run this in the main folder of your Git project.")
    if room_settings_path(project).exists():
        raise ValueError("This project is in a room. To use a team instead, first run: allnighter room leave")

    if get(project, "solo"):
        raise ValueError("You're playing solo here. To share with a team, first run: allnighter solo --off")
    me = github.sign_in(project)
    name = github.find_project_name(project)
    members = list_values(read_board(project), "member")
    left = {person.lower() for person, value in members.items() if not value["in"]}
    people = github.find_people(project, name)
    known = {person.lower() for person in people}
    people += [person for person in read_usual_team() if person in members and person.lower() not in known]  # not accepted yet, or never invited
    return me, [person for person in people if person.lower() not in left], *find_team_repository(project, name)


def describe_agreement(people, team_name, is_new):
    """What a person must know before they say yes."""
    text = SCREEN.format(repository=team_name, people=", ".join(people))
    if len(people) == 1:
        text += "\nYou're the only one here. Add your teammates as collaborators on GitHub, then do this again."
    if is_new:
        text += "\nAllnighter will create this private repository now and invite these people."
    return text


def put_own_plan_away(project):
    """We join a team that has a plan. The newest value counts, so ours would replace theirs on every laptop."""
    folder = put_files_away(project, read_settings(project)["hackathon"])  # its rules and rivals would mislead our agents
    ours = forget_own_plan(project)
    if ours:
        (folder / "board.json").write_text(json.dumps(ours, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"Your team has a plan already, and it counts from now on. The one that you made here is saved in {folder.relative_to(project).as_posix()}")
    elif not any(folder.iterdir()):
        folder.rmdir()


def start_team(project, me, people, team_name, is_new):
    """From now on, these people share the work on this project. Whoever calls this has our person's agreement."""
    from allnighter.cli import connect_agents

    if is_new:
        github.create_private_repository(project, team_name)
    if github.find_repository(project, team_name)["permissions"]["admin"]:
        for repository in (team_name.removesuffix("-allnighter"), team_name):
            invite_missing_people(project, repository, people, me)

    connect_agents(project)
    url = f"https://github.com/{team_name}.git"
    fetch_team(project, url)
    if is_new_in_a_plan(project, me):
        put_own_plan_away(project)
    take_name(project, me)
    receive_board(project, me)  # now, so that nobody whom the team removed comes back
    write_json(allnighter_file(project, "team.json"), {"repository": team_name, "url": url, "me": me})  # from here on, the app and the hooks share our board
    known = {person.lower() for person in list_values(read_board(project), "member")}
    for person in people:
        if person.lower() not in known:
            put(project, f"member/{person}", {"in": True})  # so that everybody sees who still has to join
    start_saving(project, now=True)


def run_on(options):
    project = Path.cwd()
    me, people, team_name, is_new = look_at_team(project)
    print(describe_agreement(people, team_name, is_new))
    if not options.yes and not said_yes("Agree?"):
        print("Nothing was created or saved.")
        return 0
    start_team(project, me, people, team_name, is_new)
    print(f"\nYou're in the team as {me}. Your teammates run the same command: allnighter team on")
    return 0


def get_team(project):
    team = read_team(project)
    if team is None:
        raise ValueError("This project has no team yet. Run: allnighter team on")
    return team


def find_folders(project):
    """This project's folder, and the separate folders that hold teammates' work."""
    listed = git(project, "worktree", "list", "--porcelain").splitlines()
    return [Path(line.removeprefix("worktree ")) for line in listed if line.startswith("worktree ")]


def list_unjoined(project):
    """Work that we took over from teammates and that isn't in the project yet: [{"folder", "person", "goal"}]."""
    if not (Path(project) / ".git" / "worktrees").is_dir():  # the page asks every few seconds, and most projects have none
        return []
    found = []
    for folder in find_folders(project):
        if not (folder / ".git").is_file() or not read_team(folder):  # the project itself, or a folder that somebody deleted
            continue
        taken = next((event for event in read_events(folder) if event["kind"] == "received" and event["session_id"].startswith("team-")), None)
        is_joined = not git(folder, "status", "--porcelain") and len(git(folder, "branch", "-a", "--contains", "HEAD").splitlines()) > 1  # one is its own
        if taken and not is_joined:
            found.append({"folder": folder, "person": taken["session_id"].removeprefix("team-").rpartition("-")[0], "goal": taken["text"]})
    return found


def run_off(project, options):
    team = get_team(project)
    folders = [folder for folder in find_folders(project) if read_team(folder)]
    for folder in folders:
        allnighter_file(folder, "team.json").unlink()  # first of all, stop new saves
    print("Allnighter stopped saving your work for the team.")

    print("Deleting your saves...", flush=True)
    for folder in folders:
        get_lock(folder)  # wait until a save that is already running has finished
        allnighter_file(folder, "team_state.json").unlink(missing_ok=True)
        free_lock(folder)
    try:
        delete_my_saves(project, team["url"], team["me"])
        print("Your saves were deleted. Teammates may already have copies.")
    except ValueError as error:
        print(f"Your saves are still on GitHub, because deleting them failed: {error}")
        return 1
    return 0


def find_save(project, person, task_id):
    for save in list_saves(project):
        if save["person"].lower() == person.lower() and task_id in (None, save["task"]):
            return save
    raise ValueError(f"There is no saved work from {person}" + (f" with task number {task_id}." if task_id else "."))


def prepare_new_folder(project, folder):
    """The work went into its own folder, so connect the agents and the team there too."""
    settings = read_settings(project)
    agents = [agent for agent in AGENTS if (Path(project) / AGENTS[agent]["hook_file"]).exists()]
    turn_on(folder, settings["test_commands"], agents, settings["roles"])
    shutil.copy(allnighter_file(project, "team.json"), allnighter_file(folder, "team.json"))


def find_planned(project, goal):
    """The ID of the open task in our plan that this work belongs to, or ""."""
    return next((task_id for task_id, task in read_tasks(read_board(project)).items() if task["status"] == "open" and one_line(name_step("", task), 100) == one_line(goal, 100)), "")  # a teammate's goal arrives cut


def make_taken_text(project, folder, save):
    """What the agent reads after it took the work."""
    text = make_received_text(
        folder, {**save, "from": save["person"], "unpushed": False}, "in your team", "Some files were left out.",
    )
    branch = git(folder, "branch", "--show-current")
    where = f"Their unfinished code is now on the new branch {branch}, not committed yet."
    if Path(folder) != Path(project):
        where += FINISH.format(folder=folder, branch=(run_git(project, "branch", "--show-current") or "").strip() or "main", project=project)
    if planned := find_planned(project, save["goal"]):
        where += f"\nIt is task {planned} of our plan. When it is on the team's branch, run this here, so that nobody builds it twice: {allnighter_command()} done {planned} \"what works now\""
    if save.get("left_out"):
        files = ", ".join(f"{file['name']} ({file['why']})" for file in save["left_out"])
        where += f"\nThese files were not sent: {files}. Ask {save['person']} if you need them."
    return f"{where}\n\n{text}"


def take_over(project, person, task_id, anyway=False, beside=False):
    """Claim a teammate's work and get it. Returns (its folder, what an agent should read, the task's ID there). beside: always in a folder of its own."""
    team = get_team(project)
    fetch_team(project, team["url"])
    save = find_save(project, person, task_id)

    owner = claim_work(project, team["url"], save["person"], save["task"], team["me"])
    if owner.lower() != team["me"].lower() and not anyway:
        raise ValueError(f"{owner} already has this task. Talk to them first. To take it anyway, run: allnighter team take {save['person']} {save['task']} --anyway")

    folder = take_work(project, save["person"], save["task"], beside)
    if Path(folder) != Path(project):
        prepare_new_folder(project, folder)
        receive_board(folder, team["me"])  # its agent needs our plan too
    keep_out_of_git(folder, [".allnighter/"])
    text = make_taken_text(project, folder, save)
    return folder, text, save_received_handoff(folder, save, text, make_team_session(save["person"], save["task"]))


def run_take(project, options):
    folder, text, _ = take_over(project, options.person, options.task, options.anyway)
    if Path(folder) != Path(project):
        print(ELSEWHERE.format(folder=folder))
    print(text)
    return 0


def run_add(project, options):
    if read_team(project) and not said_yes(f"Invite {options.person} on GitHub to this project and to the team's private repository?"):
        return 0
    print(add_member(project, options.person))
    return 0


def run_remove(project, options):
    if not said_yes(f"Remove {options.person} from the team? They lose the team's private repository."):
        return 0
    print(remove_member(project, options.person))
    return 0


def run_list(project, options):
    team = read_team(project)
    for person in describe_people(read_rows(project), read_board(project), team["me"] if team else "me"):
        work = ", ".join(f"{name_agent(item['agent'])}{': ' + (item['title'] or item['what'] or item['step']) if item['title'] or item['what'] or item['step'] else ''}" for item in person["work"])
        print(f"{person['name']:20} {person['status']:9} {work}")
    return 0


ACTIONS = {"off": run_off, "take": run_take, "add": run_add, "remove": run_remove, "list": run_list}
