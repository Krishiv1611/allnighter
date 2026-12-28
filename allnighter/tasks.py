"""Group the recorded work into tasks.

A task starts when a person asks an agent for something. Other sessions join it
when their agent reads the task's file, or when Allnighter opened them for that task.
The hook uses this file, so it needs only Python's standard library.
"""
import re
import time

CONTINUE_PROMPT = "Read .allnighter/handoff.md and continue the task described there."
RUN_PROMPT = "Run this command and do exactly the one step that it describes, then stop"  # how `allnighter run` starts an agent
TOGETHER_PROMPT = "Run this command and do the one step that it describes together with me"  # how the page opens an agent for a step
TALK_PROMPT = "Run this command and answer the person's message that it shows, then stop"  # how a message from the page reaches an agent
OUR_PROMPTS = (RUN_PROMPT, TALK_PROMPT)  # nobody watches these sessions, because we started them
NAMES_STEP = "This step: "  # the end of these prompts, so that others see the step's name and not our instructions
STEP_PROMPT = re.compile(rf"(?:{RUN_PROMPT}|{TOGETHER_PROMPT}|{TALK_PROMPT}).*?\s{NAMES_STEP}", re.DOTALL)
TALK_COMMAND = re.compile(rf"{TALK_PROMPT}: .* talk --show (\w+)")
OUR_PROMPT = re.compile(
    re.escape(CONTINUE_PROMPT) + r"(?: This is Allnighter task (?P<task>\d+)\.)?(?: Your role is (?P<role>\w+)\.)?\s*"
)
TASK_COMMAND = re.compile(r"\ballnighter(?:\.exe)?[\"']?\s+continue\b.*--task[ =](\d+)")
TAKE_COMMAND = re.compile(r"\ballnighter(?:\.exe)?[\"']?\s+team take (\S+) (\d+)")

WORK = {"command", "edit", "received"}  # a session with none of these was only a question
ONE_DAY = 24 * 60 * 60
PREVIOUS = -1  # a link to whatever came just before


def make_continue_prompt(task_id, role):
    return f"{CONTINUE_PROMPT} This is Allnighter task {task_id}. Your role is {role.capitalize()}."


def group_by_session(events):
    sessions = {}
    for event in events:
        sessions.setdefault(event["session_id"], []).append(event)
    return list(sessions.values())


def make_team_session(person, task_id):
    """Work taken from a teammate is recorded under this name."""
    return f"team-{person.lower()}-{task_id}"


def split_into_turns(session):
    """A turn is one message from the person, and everything the agent did for it."""
    turns = []
    for event in session:
        if event["kind"] == "prompt" or not turns:
            turns.append([])
        turns[-1].append(event)
    return turns


def find_link(turn):
    """Return the ID of the task that the agent picked up in this turn, or None.

    Only the time before its first edit counts. After that, opening another
    task's file only means that the agent looked something up.
    """
    link = None
    for event in turn:
        command = TASK_COMMAND.search(event["text"]) if event["kind"] == "command" else None
        taken = TAKE_COMMAND.search(event["text"]) if event["kind"] == "command" else None
        ours = OUR_PROMPT.match(event["text"]) if event["kind"] == "prompt" else None
        if event["kind"] == "edit":
            break
        if event["kind"] == "joined":  # the agent read .allnighter/tasks/<id>.md
            link = int(event["text"])
        elif command:
            link = int(command[1])
        elif taken:
            link = make_team_session(taken[1], taken[2])
        elif ours:
            link = int(ours["task"]) if ours["task"] else PREVIOUS
    return link


def split_into_pieces(session):
    """Cut a session wherever its agent moved on to another task.

    An agent can stay open all day and help with several tasks. Each piece
    belongs to one task, and later messages stay in the newest piece.
    """
    pieces = []
    for turn in split_into_turns(session):
        link = find_link(turn)
        from_friend = any(event["kind"] == "received" for event in turn)
        moved_on = from_friend or link is not None and pieces and link != pieces[-1]["link"]
        if moved_on or not pieces:
            pieces.append({"id": turn[0]["id"], "link": link, "events": []})
        pieces[-1]["events"] += turn
    return pieces


def follow_links(piece, pieces):
    """Follow the links from piece to piece until we reach the task itself."""
    visited = []
    while piece["id"] not in visited:
        visited.append(piece["id"])
        link = piece["link"]
        if link == PREVIOUS:  # records from older versions: the work just before this one
            link = max((other for other in pieces if other < piece["id"]), default=None)
        if link not in pieces:
            return piece["id"]
        piece = pieces[link]
    return min(visited)  # two pieces point at each other


def name_step(step, task):
    """What a step is called in the record. The next agent finds earlier work on it by this name.

    It becomes part of a command line, where these signs could start another program. Teammates and agents write the titles.
    """
    name = task["title"] if task else f"The hackathon's step '{step}'"
    return " ".join(re.sub(r'["%&|<>^!`]', " ", name).split())


def was_cut_off(task):
    """The agent was stopped, or reached its limit. Otherwise the last event is the agent's own reply."""
    return task["events"][-1]["kind"] != "claim"


def get_requests(events):
    """What the person asked for, without the words Allnighter added itself."""
    requests = [
        STEP_PROMPT.sub("", OUR_PROMPT.sub("", event["text"], count=1), count=1).strip()
        for event in events if event["kind"] in ("prompt", "received")
    ]
    return [request for request in requests if request]


def find_tasks(events):
    """Return every task, the most recently active one first."""
    pieces = {}
    sessions = {session[0]["session_id"]: session[0]["id"] for session in group_by_session(events)}
    for session in group_by_session(events):
        for piece in split_into_pieces(session):
            piece["link"] = sessions.get(piece["link"], piece["link"])  # a name becomes an ID
            pieces[piece["id"]] = piece

    tasks = {}
    for piece in pieces.values():
        tasks.setdefault(follow_links(piece, pieces), []).extend(piece["events"])

    found = []
    for task_id, task_events in tasks.items():
        # The event that started the task comes first, because it holds the real goal.
        task_events.sort(key=lambda event: (event["id"] != task_id, event["id"]))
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
