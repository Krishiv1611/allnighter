"""What the hackathon asks for, how much time is left, and what each agent should do next.

Python decides the next step, so no agent has to read the whole plan. The hook
uses this file, so it needs only Python's standard library.
"""
import secrets
import time
from datetime import datetime

from allnighter.board import claim, get, list_values, put, read_board
from allnighter.code_version import get_code_version
from allnighter.team_notes import allnighter_command

HOUR = 60 * 60
STEP_LASTS = HOUR / 2  # after this, another agent may take over a step or a task
TASK_LASTS = 2 * HOUR
TASK_KINDS = ("feature", "design", "fix", "evidence")
DEFAULT_TARGET = 3  # the rank we want
PLATEAU = 3  # rankings without a better score, before we stop improving
MAX_DECISIONS = 10


# ---------- Checking what an agent saves ----------

def need(value, *names):
    if not isinstance(value, dict):
        raise ValueError("This must be a JSON object: {...}")
    missing = [name for name in names if value.get(name) in (None, "", [], {})]
    if missing:
        raise ValueError(f"Missing: {', '.join(missing)}")


def check_brief(brief):
    need(brief, "name", "deadline", "criteria", "must")
    try:
        deadline = datetime.fromisoformat(brief["deadline"])
    except (TypeError, ValueError):
        raise ValueError("Write the deadline like this: 2027-01-31T17:00:00+05:30")
    if deadline.tzinfo is None:
        raise ValueError("The deadline needs its time zone, for example +05:30. A wrong one can cost you hours.")
    for criterion in brief["criteria"]:
        need(criterion, "name", "weight")
        if not isinstance(criterion["weight"], (int, float)) or criterion["weight"] <= 0:
            raise ValueError(f"The weight of {criterion['name']} must be a number above 0. Use 1 for all if the rules give none.")
    if not isinstance(brief.get("frontend"), bool):
        raise ValueError("Say if judges will see a user interface: \"frontend\": true or false")
    return {**brief, "deadline_time": deadline.timestamp(), "started": brief.get("started") or time.time()}


def check_ideas(ideas):
    if not isinstance(ideas, list) or not 2 <= len(ideas) <= 5:
        raise ValueError("This must be a JSON list of 2 to 5 ideas, so that the team can choose.")
    names = [check_idea({**idea, "approved_by": "nobody yet"})["name"] for idea in ideas]
    if len(set(names)) < len(names):
        raise ValueError("Give each idea its own name.")
    return ideas


def check_idea(idea):
    need(idea, "name", "one_line", "user", "main_path", "features", "different", "evidence", "approved_by")
    if len(idea["one_line"]) > 140:
        raise ValueError("one_line must fit in 140 characters, so that a judge can repeat it to another judge.")
    if len(idea["features"]) > 6:
        raise ValueError("At most 6 features. A narrow project that works beats a broad one.")
    return idea


def check_winners(winners):
    need(winners, "projects", "lessons")
    return winners


def check_submission(submission, brief):
    """Every requirement needs an answer, because a missing one can disqualify the project."""
    need(submission, "must")
    missing = [item for item in brief["must"] if not submission["must"].get(item)]
    if missing:
        raise ValueError("Say how you met each of these: " + "; ".join(missing))
    return submission


def save_tasks(project, tasks):
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("This must be a JSON list of tasks: [{...}, {...}]")
    for task in tasks:
        need(task, "title", "done_when", "kind")
        if task["kind"] not in TASK_KINDS:
            raise ValueError(f"The kind of a task is one of: {', '.join(TASK_KINDS)}")
    for number, task in enumerate(tasks):
        # A random ID, because two laptops can add tasks at the same moment.
        put(project, f"task/{secrets.token_hex(3)}", {**task, "status": "open", "order": time.time() + number / 1000})
    return f"Saved {len(tasks)} tasks."


def save(project, kind, value):
    """Check and save one part of the board. Returns what to tell the agent."""
    if kind == "tasks":
        return save_tasks(project, value)
    if kind == "brief":
        value = check_brief(value)
    elif kind == "idea":
        value = check_idea(value)
    elif kind == "ideas":
        value = check_ideas(value)
    elif kind == "winners":
        value = check_winners(value)
    elif kind == "submission":
        value = check_submission(value, get(project, "brief") or {"must": []})
    elif kind == "demo":
        need(value, "url", "steps")
    put(project, kind, value)
    return f"Saved the {kind}."


SAVE_KINDS = ("brief", "winners", "ideas", "idea", "tasks", "demo", "submission")


def choose_idea(project, name, person):
    """The team decided for one of the proposed ideas."""
    for idea in get(project, "ideas", []):
        if idea["name"].lower() == name.strip().lower():
            return save(project, "idea", {**idea, "approved_by": person})
    raise ValueError(f'No proposed idea is called "{name}".')


def finish_task(project, task_id, result):
    task = get(project, f"task/{task_id}")
    if task is None:
        raise ValueError(f"There is no task {task_id}.")
    put(project, f"task/{task_id}", {**task, "status": "done", "result": result})


def add_note(project, text):
    if not text.strip():
        raise ValueError("Write the decision first.")
    put(project, f"note/{secrets.token_hex(3)}", {"text": text, "time": time.time()})


# ---------- Time ----------

def get_freeze_time(brief):
    """New features stop here. The last 15% of the time is for fixing, the video and the submission."""
    total = brief["deadline_time"] - brief["started"]
    return brief["deadline_time"] - min(max(0.15 * total, HOUR), 24 * HOUR)


def get_phase(brief, now=None):
    """build, then finish (no new features), then over."""
    now = now or time.time()
    if now >= brief["deadline_time"]:
        return "over"
    return "finish" if now >= get_freeze_time(brief) else "build"


def describe_time(brief, now=None):
    left = brief["deadline_time"] - (now or time.time())
    if left <= 0:
        return "the deadline has passed"
    return f"{left / HOUR:.1f} hours left" if left < 72 * HOUR else f"{left / HOUR / 24:.0f} days left"


# ---------- What to do next ----------

def is_target_reached(board):
    ranking = board.get("ranking")
    return bool(ranking) and ranking["rank"] <= board["brief"].get("target", DEFAULT_TARGET)


def is_stuck(board):
    """True if the last few rankings didn't beat the best score before them."""
    totals = [entry["total"] for entry in board.get("history", [])]
    return len(totals) > PLATEAU and max(totals[-PLATEAU:]) <= max(totals[:-PLATEAU]) + 1


def list_open_tasks(board, person="", agent=""):
    """Open tasks, ours first. Afterwards anybody's, so that no account's usage is wasted."""
    if "brief" not in board:
        return []
    finishing = get_phase(board["brief"]) != "build"
    tasks = [
        {**task, "id": task_id} for task_id, task in list_values(board, "task").items()
        if task["status"] == "open" and not (finishing and task["kind"] in ("feature", "design"))
    ]
    tasks = [task for task in tasks if task.get("first")] or tasks  # the main path comes before everything else

    def distance(task):
        other_person = task.get("person", "").lower() not in ("", person.lower())
        other_agent = task.get("agent", "") not in ("", agent)
        unassigned = not task.get("person") and not task.get("agent")
        return other_person, other_agent, unassigned, task["order"]

    return sorted(tasks, key=distance)


def choose_step(board, version):
    """Return the name of the step this project needs now."""
    brief = board.get("brief")
    if brief is None:
        return "read"
    phase = get_phase(brief)
    if phase == "over":
        return "over"
    if phase == "build":
        if "rivals" not in board or "winners" not in board:
            return "research"
        if "idea" not in board:
            return "idea"
        if not list_values(board, "task"):
            return "plan"
    if list_open_tasks(board):
        return "build"

    check = board.get("check")
    if check is None or check["code_version"] != version:
        return "check"
    if check["problems"]:
        return "fix"
    if phase == "build":
        if board.get("ranking", {}).get("code_version") != version:
            return "rank"
        if not is_target_reached(board) and not is_stuck(board):
            return "improve"
        if not any(evidence["verified"] for evidence in list_values(board, "evidence").values()):
            return "evidence"
    if "video" not in board:
        return "video"
    return "done" if "submission" in board else "submit"


def take_next(project, person, agent):
    """Choose a step and claim it. Returns (step, task or None, who has it if we don't)."""
    board = read_board(project)
    step = choose_step(board, get_code_version(project))
    holder = f"{person}/{agent}"
    if step in ("over", "done"):
        return step, None, ""
    if step != "build":
        owner = claim(project, f"claim/{step}", holder, STEP_LASTS)
        return step, None, "" if owner == holder else owner

    owner = ""
    for task in list_open_tasks(board, person, agent):
        owner = claim(project, f"claim/{task['id']}", holder, TASK_LASTS)
        if owner == holder:
            return step, task, ""
    return step, None, owner


# ---------- The note every agent hears ----------

def one_line(text, limit=200):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit] + "..."


def make_board_note(project, agent):
    """The team's decisions and the phase. It has no clock in it, so it's only sent again when something changed."""
    board = read_board(project)
    notes = sorted(list_values(board, "note").values(), key=lambda note: note["time"])[-MAX_DECISIONS:]
    lines = [f"- {one_line(note['text'])}" for note in notes]
    if lines:
        lines.insert(0, "Allnighter: decisions this team made. Follow them unless the user says otherwise.")
    if "brief" in board:
        idea = f" You are building: {one_line(board['idea']['one_line'])}" if "idea" in board else ""
        frozen = get_phase(board["brief"]) == "finish"
        rule = " Feature freeze: only fix, record the video and submit." if frozen else ""
        lines.append(
            f"Allnighter: this project is for the hackathon {one_line(board['brief']['name'], 80)}.{idea}{rule} "
            f"When the user asks for hackathon work, run: {allnighter_command()} next {agent}"
        )
    return "\n".join(lines)


def describe_status(board):
    """A few lines for a person: time, tasks, rank and evidence."""
    brief = board.get("brief")
    if brief is None:
        return "No hackathon yet. Start with: allnighter read <link to its page>"
    tasks = [task for task in list_values(board, "task").values() if task["status"] != "dropped"]
    done = sum(task["status"] == "done" for task in tasks)
    evidence = list_values(board, "evidence").values()
    ranking = board.get("ranking")
    lines = [
        f"{brief['name']}: {describe_time(brief)} ({get_phase(brief)})",
        f"Idea: {board['idea']['one_line'] if 'idea' in board else 'not chosen yet'}",
        f"Tasks: {done} of {len(tasks)} done",
        f"Rank: {ranking['rank']} of {ranking['of']}, {ranking['total']}/100 (an AI estimate)" if ranking else "Rank: not measured yet",
        f"Evidence: {sum(item['verified'] for item in evidence)} of {len(evidence)} verified",
    ]
    lines += [f"Tokens used by {who}: {tokens:,}" for who, tokens in list_values(board, "usage").items()]
    for task_id, task in list_values(board, "task").items():
        if task["status"] == "open":
            owner = "/".join(filter(None, [task.get("person"), task.get("agent")])) or "anyone"
            lines.append(f"  {task_id}  {one_line(task['title'], 80)}  ({owner})")
    return "\n".join(lines)
