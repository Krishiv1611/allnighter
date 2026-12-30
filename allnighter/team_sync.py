"""Save our work for the team without anybody watching.

The hook starts this file as a separate program and doesn't wait for it. So the
agent stays fast, and the last edit is still sent if the agent suddenly stops.
"""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from allnighter.board import has_new_values, my_place, receive_board
from allnighter.code_version import list_changed_names, run_git
from allnighter.git_tools import DETACHED
from allnighter.github import find_repository
from allnighter.locks import notice_locks, send_board
from allnighter.settings import read_file, read_settings, write_file
from allnighter.shared_handoff import make_shared_handoff
from allnighter.storage import read_events
from allnighter.tasks import ONE_DAY, find_tasks
from allnighter.team_save import delete_save, fetch_team, save_work, send_work

WAIT = 60  # seconds. GitHub advises at most 6 pushes a minute for each repository
SOON = 5  # the same after a pause, so that teammates hear early that somebody began
OLD_LOCK = 5 * 60
RETRY_AFTER = [30, 60, 120, 240, 480]  # seconds


# ---------- Settings and state ----------

def allnighter_file(project, name):
    return Path(project) / ".allnighter" / name


def read_json(path, default):
    try:
        return json.loads(read_file(path))
    except json.JSONDecodeError:  # missing or damaged
        return default


def write_json(path, data):
    write_file(path, json.dumps(data, indent=1))


def read_team(project):
    """Return the team's settings, or None if this project has no team."""
    return read_json(allnighter_file(project, "team.json"), None)


def read_state(project):
    return read_json(allnighter_file(project, "team_state.json"), {"last_saved": None, "problem": "", "sent": {}})


# ---------- Saving ----------

def find_unsent_tasks(project, sent):
    """Tasks that we worked on since we last sent them, the newest last.

    Work we only received doesn't count. Tasks older than a day stay here, so turning
    team mode on doesn't send your whole history.
    """
    unsent = []
    for task in reversed(find_tasks(read_events(project))):
        if time.time() - task["last_active"] > ONE_DAY:
            continue
        ours = [event for event in task["events"] if event["kind"] not in ("received", "joined", "role")]
        if ours and task["has_work"] and ours[-1]["id"] > sent.get(str(task["id"]), 0):
            unsent.append((task, ours[-1]["id"]))
    return unsent


def find_origin(task):
    """If we took this task from a teammate, return their name and task number."""
    for event in task["events"]:
        if event["kind"] == "received" and event["session_id"].startswith("team-"):
            person, _, task_id = event["session_id"].removeprefix("team-").rpartition("-")
            return f"{person}/{task_id}"
    return ""


def remove_joined_tasks(project, team, sent):
    """A task that has since become part of another one doesn't need its own save.

    If the record was deleted, we don't know its old tasks any more, so their saves stay.
    """
    events = read_events(project)
    known = {str(event["id"]) for event in events}
    current = {str(task["id"]) for task in find_tasks(events)}
    for task_id in (set(sent) & known) - current:
        delete_save(project, team["url"], team["me"], task_id)
        del sent[task_id]


def look_at_folder(project):
    """Changes whenever somebody changes or commits something here, also by hand."""
    paths = [Path(project, name) for name in list_changed_names(project)]
    seen = [run_git(project, "rev-parse", "HEAD"), *((str(path), path.stat().st_mtime if path.exists() else 0) for path in paths)]
    return hashlib.sha256(repr(seen).encode()).hexdigest()[:16]


def has_unsaved_changes(project):
    """True if the team doesn't have our folder as it is now. After a problem, the app tries again every few minutes anyway."""
    state = read_state(project)
    return not read_settings(project)["quiet"] and not state["problem"] and look_at_folder(project) != state.get("folder")


def describe_folder(project, me, state):
    """What teammates see of our changes: which folder it is, and since when we change each file. Nothing of it if the person doesn't want that."""
    if read_settings(project)["quiet"]:
        return {"quiet": True, "files": []}
    names, before = [name[:300] for name in list_changed_names(project)[:50]], state.get("since", {})
    state["since"] = {name: before.get(name, time.time()) for name in names}
    return {"place": my_place(project, me), "files": names, "since": state["since"]}


def describe_last(events):
    """The kind of the newest thing that an agent did. No command, no output and no prompt, because the page shows it to teammates."""
    for event in reversed(events):
        if event["kind"] == "edit":
            return f"edited {PureWindowsPath(event['text'].split(', ')[0]).name}"  # it understands both kinds of paths
        if event["kind"] == "command":
            return "ran a command" + {True: ", and it worked", False: ", and it failed"}.get(event["passed"], "")
    return ""


def save_for_team(project):
    """Send every task that changed. Returns False if it failed; the reason goes into the state file."""
    team, state = read_team(project), read_state(project)
    if team is None:
        return True
    unsent, folder = find_unsent_tasks(project, state["sent"]), look_at_folder(project)
    by_hand = not unsent and folder != state.get("folder") and not read_settings(project)["quiet"]
    try:
        if not unsent and not by_hand and not has_new_values(project, state.get("board_sent", 0)):
            return True
        repository = find_repository(project, team["repository"])
        if not repository or not repository["private"]:
            raise ValueError(f"{team['repository']} isn't private, so Allnighter sent nothing.")
        if repository.get("id") != team.get("id", repository.get("id")):  # this name belongs to another project by now
            raise ValueError(f"{team['repository']} is another repository now, so Allnighter sent nothing. It finds the new address in a few minutes, while the app is open.")
        state["board_sent"] = send_board(project, team["url"], team["me"], state.get("board_sent", 0))
        names = [task["id"] for task, _ in unsent]
        for task, _ in unsent:
            if read_team(project) is None:  # the person has just turned it off
                return True
            handoff = make_shared_handoff(project, task["id"])
            newest = task["events"][-1]
            handoff["stopped"] = newest["text"] if newest["kind"] == "stopped" else ""
            handoff["continues"] = find_origin(task)
            handoff["last_active"] = task["last_active"]
            handoff.update(describe_folder(project, team["me"], state))
            handoff["last"] = "" if handoff.get("quiet") else describe_last(task["events"])
            save_work(project, team["me"], task["id"], handoff)
        if by_hand:  # no agent did it, so there is no task. One save for each folder is enough, and nobody can take it over
            name = f"now-{my_place(project, team['me']).partition('/')[2]}"
            save_work(project, team["me"], name, {"goal": "", "text": "", "last_active": time.time(), **describe_folder(project, team["me"], state)})
            names.append(name)
        if names:
            send_work(project, team["url"], team["me"], *names)
        state["sent"].update({str(task["id"]): last_event for task, last_event in unsent})
        state["folder"] = folder
        remove_joined_tasks(project, team, state["sent"])
        state.update(last_saved=time.time(), problem="")
    except Exception as error:
        state["problem"] = str(error) or type(error).__name__
    if read_team(project):
        write_json(allnighter_file(project, "team_state.json"), state)
    return state["problem"] == ""


# ---------- Running in the background ----------

def start_saving(project, now=False):
    """Start a separate program that saves soon. Several edits share one save."""
    waiting = allnighter_file(project, "team_waiting")
    try:
        if not now and time.time() - waiting.stat().st_mtime < WAIT + 60:
            return  # a program is already waiting, and it will include this change
    except FileNotFoundError:
        pass  # nobody waits, or it has just begun to save
    waiting.touch()

    subprocess.Popen(
        [sys.executable, "-S", "-P", __file__, str(project), "0" if now else str(WAIT)],
        cwd=Path.home(),  # Windows can't rename or delete a folder that a program is running in
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **DETACHED,
    )


def get_lock(project):
    """Only one program may save at a time. Returns False if another one is busy for too long."""
    lock = allnighter_file(project, "team_saving")
    give_up = time.time() + OLD_LOCK + 60
    while time.time() < give_up:
        try:
            lock.open("x").close()  # "x" fails if the file already exists
            return True
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > OLD_LOCK:  # that program must have been stopped
                    lock.unlink(missing_ok=True)
            except FileNotFoundError:
                continue  # it has just finished
            time.sleep(1)
    return False


def free_lock(project):
    allnighter_file(project, "team_saving").unlink(missing_ok=True)


def save_with_retries(project):
    """Keep trying for a while, because this may be the last save before everyone goes to sleep."""
    for wait in [*RETRY_AFTER, None]:
        if not Path(project).exists():
            return
        saved = False
        if get_lock(project):
            try:
                saved = save_for_team(project)
            finally:
                free_lock(project)
        if saved or wait is None:
            return
        time.sleep(wait)


def main():
    project, wait = Path(sys.argv[1]), float(sys.argv[2])
    if wait > 0:
        fetch_everything(project)  # the hook gives up after 4 seconds, which is too short for large work
        time.sleep(min(wait, max(SOON, (read_state(project)["last_saved"] or 0) + wait - time.time())))  # never more often than once in `wait`
    allnighter_file(project, "team_waiting").unlink(missing_ok=True)  # later edits start a new program
    save_with_retries(project)
    if wait == 0:  # the agent has just reached its limit, so saving came first
        fetch_everything(project)


# ---------- Fetching ----------

def fetch_everything(project):
    from allnighter.together import save_theirs  # it needs this file

    team = read_team(project)
    if team:
        try:
            fetch_team(project, team["url"])
            receive_board(project, team["me"])
            notice_locks(project)
            save_theirs(project, team["me"])
        except ValueError:
            pass  # offline: the saves we already have are still useful


def fetch_if_old(project):
    """Look for teammates' work, at most once a minute, and never make the person wait long."""
    from allnighter.together import save_theirs  # it needs this file

    team, fetched = read_team(project), allnighter_file(project, "team_fetched")
    if team is None or fetched.exists() and time.time() - fetched.stat().st_mtime < 60:
        return
    fetched.touch()
    try:
        fetch_team(project, team["url"], timeout=4)
        receive_board(project, team["me"])
        save_theirs(project, team["me"])
    except ValueError:
        pass  # offline: the saves we already have are still useful


if __name__ == "__main__":
    main()
