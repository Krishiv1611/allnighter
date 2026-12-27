"""Group the recorded work into tasks.

A task starts when a person asks an agent for something. Other sessions join it
when their agent reads the task's file, or when Lobby opened them for that task.
The hook uses this file, so it needs only Python's standard library.
"""
import re
import time

CONTINUE_PROMPT = "Read .lobby/handoff.md and continue the task described there."
OUR_PROMPT = re.compile(
    re.escape(CONTINUE_PROMPT) + r"(?: This is Lobby task (?P<task>\d+)\.)?(?: Your role is (?P<role>\w+)\.)?\s*"
)
TASK_COMMAND = re.compile(r"\blobby(?:\.exe)? continue\b.*--task[ =](\d+)")

WORK = {"command", "edit", "received"}  # a session with none of these was only a question
ONE_DAY = 24 * 60 * 60


def make_continue_prompt(task_id, role):
    return f"{CONTINUE_PROMPT} This is Lobby task {task_id}. Your role is {role.capitalize()}."


def group_by_session(events):
    sessions = {}
    for event in events:
        sessions.setdefault(event["session_id"], []).append(event)
    return list(sessions.values())


def find_joined_task(session, tasks):
    """Return the ID of the earlier task that this session continued, or None.

    Once a session has edited a file, it keeps its own task. After that, opening
    another task's file only means that the agent looked something up.
    """
    joined = None
    first_prompt = next((event["text"] for event in session if event["kind"] == "prompt"), "")
    ours = OUR_PROMPT.match(first_prompt)
    if ours:
        newest = max(tasks, key=lambda task_id: tasks[task_id][-1]["id"], default=None)
        joined = int(ours["task"]) if ours["task"] else newest

    for event in session:
        if event["kind"] == "edit":
            break
        if event["kind"] == "joined":  # the agent read .lobby/tasks/<id>.md
            joined = int(event["text"])
        elif event["kind"] == "command" and TASK_COMMAND.search(event["text"]):
            joined = int(TASK_COMMAND.search(event["text"])[1])
    return joined


def get_requests(events):
    """What the person asked for, without the words Lobby added itself."""
    requests = [
        OUR_PROMPT.sub("", event["text"], count=1).strip()
        for event in events if event["kind"] in ("prompt", "received")
    ]
    return [request for request in requests if request]


def find_tasks(events):
    """Return every task, the most recently active one first."""
    tasks = {}
    belongs_to = {}  # a session's own ID -> the task it ended up in
    for session in group_by_session(events):
        own_id = session[0]["id"]
        task_id = belongs_to.get(find_joined_task(session, tasks), own_id)
        belongs_to[own_id] = task_id
        tasks.setdefault(task_id, []).extend(session)
        tasks[task_id].sort(key=lambda event: event["id"])

    found = []
    for task_id, task_events in tasks.items():
        requests = get_requests(task_events)
        found.append({
            "id": task_id,
            "goal": requests[0] if requests else "No request recorded",
            "events": task_events,
            "has_work": any(event["kind"] in WORK for event in task_events),
            "last_active": task_events[-1]["time"],
        })
    return sorted(found, key=lambda task: task["events"][-1]["id"], reverse=True)


def find_choices(events):
    """Return the tasks a person could mean. If there is only one, there's nothing to ask.

    A quick question never hides real work, however recent it is.
    """
    tasks = find_tasks(events)
    with_work = [task for task in tasks if task["has_work"]]
    recent = [task for task in with_work if time.time() - task["last_active"] < ONE_DAY]
    return recent or with_work[:1] or tasks[:1]


def get_task(events, task_id=None):
    """Return the chosen task, or the best guess if no task was chosen."""
    if task_id is None:
        choices = find_choices(events)
        if not choices:
            raise ValueError("Nothing has been recorded yet. Work with an agent first.")
        return choices[0]

    for task in find_tasks(events):
        if task["id"] == task_id:
            return task
    raise ValueError(f"There is no task {task_id} in this project.")
