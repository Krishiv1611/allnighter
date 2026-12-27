"""What the hackathon asks for, how much time is left, and what each agent should do next.

Python decides the next step, so no agent has to read the whole plan. The hook
uses this file, so it needs only Python's standard library.
"""
import re
import secrets
import time
from datetime import datetime
from pathlib import Path

from allnighter.board import claim, get, list_values, put, read_board, release
from allnighter.code_version import get_code_version, run_git
from allnighter.team_notes import allnighter_command

HOUR = 60 * 60
WORK_LASTS = 45 * 60  # after this long without a sign of life, another agent may take over a step or a task
TASK_KINDS = ("feature", "design", "fix", "evidence")
DEFAULT_TARGET = 3  # the rank we want
PLATEAU = 3  # rankings without a better score, before we stop improving
MAX_DECISIONS = 10
TRIES = {"build": 3, "finish": 2}  # failed checks before we go on without fixing a problem
SKIPPABLE = ("research", "council", "evidence", "rank", "improve", "video")
NO_ANSWER = re.compile(r"\W*(no|none|to ?do|tbd|later|pending|soon|n/?a|not yet|unknown|x+)?\W*", re.IGNORECASE)
NOBODY = re.compile(r"\W*(every(one|body)|any(one|body)|all|people|users)\W*", re.IGNORECASE)


# ---------- Checking what an agent saves ----------

def need(value, *names):
    if not isinstance(value, dict):
        raise ValueError("This must be a JSON object: {...}")
    missing = [name for name in names if value.get(name) in (None, "", [], {})]
    if missing:
        raise ValueError(f"Missing: {', '.join(missing)}")


def need_list(value, kind, name, example):
    if not isinstance(value, list) or not all(isinstance(item, kind) for item in value):
        raise ValueError(f'"{name}" must be a list like this: {example}')


def check_brief(brief):
    need(brief, "name", "deadline", "criteria", "must")
    need_list(brief["criteria"], dict, "criteria", '[{"name": "Impact", "weight": 30}]')
    need_list(brief["must"], str, "must", '["public repository"]')
    try:
        deadline = datetime.fromisoformat(brief["deadline"])
    except (TypeError, ValueError):
        raise ValueError("Write the deadline like this: 2027-01-31T17:00:00+05:30")
    if deadline.tzinfo is None:
        raise ValueError("The deadline needs its time zone, for example +05:30. A wrong one can cost you hours.")
    if deadline.timestamp() < time.time():
        raise ValueError("This deadline is in the past. Check the year and the time zone.")
    for criterion in brief["criteria"]:
        need(criterion, "name", "weight")
        if not isinstance(criterion["weight"], (int, float)) or criterion["weight"] <= 0:
            raise ValueError(f"The weight of {criterion['name']} must be a number above 0. Use 1 for all if the rules give none.")
    if not isinstance(brief.get("frontend"), bool):
        raise ValueError("Say if judges will see a user interface: \"frontend\": true or false")
    return {**brief, "deadline_time": deadline.timestamp(), "started": brief.get("started") or time.time()}


def check_ideas(ideas, criteria):
    if not isinstance(ideas, list) or not 2 <= len(ideas) <= 5:
        raise ValueError("This must be a JSON list of 2 to 5 ideas, so that the team can choose.")
    for idea in ideas:
        need(idea, "name", "hours", "risk", "scores")
        missing = [item["name"] for item in criteria if item["name"] not in idea["scores"]]
        if missing:
            raise ValueError(f"{idea['name']}: also score {', '.join(missing)}, with the same names as in the brief.")
    names = [check_idea({**idea, "approved_by": "nobody yet"})["name"] for idea in ideas]
    if len(set(names)) < len(names):
        raise ValueError("Give each idea its own name.")
    return ideas


def check_idea(idea):
    need(idea, "name", "one_line", "user", "main_path", "features", "different", "evidence", "approved_by")
    if NOBODY.fullmatch(str(idea["user"])):
        raise ValueError("Name one specific user. A project for everyone convinces nobody.")
    if len(idea["one_line"]) > 140:
        raise ValueError("one_line must fit in 140 characters, so that a judge can repeat it to another judge.")
    if len(idea["features"]) > 6:
        raise ValueError("At most 6 features. A narrow project that works beats a broad one.")
    need_list(idea["features"], str, "features", '["Menu check"]')
    need_list(idea["evidence"], str, "evidence", '["5 parents try it"]')
    return idea


def check_winners(winners):
    need(winners, "projects", "lessons")
    need_list(winners["projects"], dict, "projects", '[{"name": "...", "what": "..."}]')
    for name in ("lessons", "crowded", "open"):
        need_list(winners.get(name, []), str, name, '["one short sentence", "another one"]')
    return winners


def check_submission(project, submission, brief):
    """Every requirement needs a real answer, because a missing one can disqualify the project."""
    need(submission, "must")
    need(submission["must"])
    answers = {item: str(submission["must"].get(item) or "") for item in brief["must"]}
    missing = [item for item, answer in answers.items() if NO_ANSWER.fullmatch(answer)]
    if missing:
        raise ValueError("Say how you met each of these: " + "; ".join(missing))
    lost = [answer for answer in answers.values() if re.fullmatch(r"[\w./\\-]+\.\w{1,5}", answer) and not (Path(project) / answer).is_file()]
    if lost:
        raise ValueError(f"There is no file {', '.join(lost)}. A link starts with https://")
    form = Path(project) / ".allnighter" / "submission.md"
    if not form.is_file():
        raise ValueError("Write the answers for the form into .allnighter/submission.md first.")
    return {**submission, "text": form.read_text(encoding="utf-8")[:30_000]}  # so that every teammate can submit it


def check_demo(demo):
    need(demo, "url", "steps")
    need_list(demo["steps"], dict, "steps", '[{"click": "Try it"}, {"see": "Result"}]')
    return demo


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
    brief = get(project, "brief") or {"criteria": [], "must": []}
    if kind == "tasks":
        return save_tasks(project, value)
    if kind == "brief":
        value = check_brief(value)
        value["started"] = brief.get("started", value["started"])  # a new deadline doesn't start the hackathon again
    elif kind == "idea":
        value = check_idea(value)
    elif kind == "ideas":
        value = check_ideas(value, brief["criteria"])
    elif kind == "winners":
        value = check_winners(value)
    elif kind == "submission":
        value = check_submission(project, value, brief)
    elif kind == "demo":
        value = check_demo(value)
    put(project, kind, value)
    return f"Saved the {kind}."


SAVE_KINDS = ("brief", "winners", "ideas", "idea", "tasks", "demo", "submission")


def choose_idea(project, name, person):
    """The team decided for one of the proposed ideas."""
    for idea in get(project, "ideas", []):
        if idea["name"].lower() == name.strip().lower():
            council = get(project, "council", {}).get(idea["name"], {})
            return save(project, "idea", {**idea, "approved_by": person, "council": council.get("said", [])})
    raise ValueError(f'No proposed idea is called "{name}".')


def change_deadline(project, deadline):
    brief = get(project, "brief")
    if brief is None:
        raise ValueError("Read the hackathon first.")
    put(project, "brief", check_brief({**brief, "deadline": deadline}))


def read_tasks(board):
    """{id: task}. What became of a task has its own key, so giving it to someone else can't open it again."""
    results = list_values(board, "result")
    return {task_id: {**task, **results.get(task_id, {})} for task_id, task in list_values(board, "task").items()}


def finish_task(project, task_id, result, person=""):
    task = read_tasks(read_board(project)).get(task_id)
    if task is None:
        raise ValueError(f"There is no task {task_id}.")
    if task["status"] == "done":
        raise ValueError(f"Task {task_id} is already done: {task.get('result')}")
    if not result.strip():
        raise ValueError("Say what works now, and how you checked it.")
    commit = (run_git(project, "rev-parse", "HEAD") or "").strip()  # so that teammates can get this work
    put(project, f"result/{task_id}", {"status": "done", "result": result, "commit": commit, "by": person, "time": time.time()})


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

def get_needed_rank(brief, projects):
    """Our target, but always in the best third. Place 3 of 3 is no success."""
    return min(brief.get("target", DEFAULT_TARGET), max(1, projects // 3))


def is_target_reached(board):
    ranking = board.get("ranking")
    return bool(ranking) and ranking["rank"] <= get_needed_rank(board["brief"], ranking["of"])


def is_stuck(board):
    """True if the last few rankings didn't beat the best score before them."""
    totals = [entry["total"] for entry in board.get("history", [])]
    return len(totals) > PLATEAU and max(totals[-PLATEAU:]) <= max(totals[:-PLATEAU]) + 1


def list_open_tasks(board, person="", agent=""):
    """Open tasks for agents, ours first. Afterwards anybody's, so that no account's usage is wasted."""
    if "brief" not in board:
        return []
    finishing = get_phase(board["brief"]) != "build"
    tasks = [
        {**task, "id": task_id} for task_id, task in read_tasks(board).items()
        if task["status"] == "open" and not task.get("by_hand") and not (finishing and task["kind"] != "fix" and not task.get("first"))
    ]
    tasks = [task for task in tasks if task.get("first")] or tasks  # the main path comes before everything else

    def distance(task):
        other_person = task.get("person", "").lower() not in ("", person.lower())
        other_agent = task.get("agent", "") not in ("", agent)
        unassigned = not task.get("person") and not task.get("agent")
        return other_person, other_agent, unassigned, task["order"]

    return sorted(tasks, key=distance)


def name_problem(problem):
    """The part that stays the same when the same thing fails again."""
    return problem.split(":")[0][:80]


def list_fixable(check, phase):
    """Problems worth another try. One that stays must not cost us the video and the submission."""
    if not check:
        return []
    return [problem for problem in check["problems"] if check.get("tries", {}).get(name_problem(problem), 1) < TRIES.get(phase, 1)]


def needs_evidence(board):
    """A run that isn't finished yet and a file that nobody confirmed yet are fine for now."""
    return not any(item["verified"] or item.get("attached") or item.get("running") for item in list_values(board, "evidence").values())


def list_due_steps(board, version):
    """Yield what this project needs, the most urgent first. The next one matters only if a step is skipped."""
    if "brief" not in board:
        yield "read"
    phase, check, ranking = get_phase(board["brief"]), board.get("check"), board.get("ranking")
    if phase == "over":
        yield "over"
    if phase == "build":
        if "rivals" not in board or "winners" not in board:
            yield "research"
        if "idea" not in board:
            if "ideas" not in board:
                yield "idea"
            if any(idea["name"] not in board.get("council", {}) for idea in board["ideas"]):
                yield "council"
            yield "choose"
        if not list_values(board, "task"):
            yield "plan"
    if list_open_tasks(board):
        yield "build"
    if check is None or check["code_version"] != version:
        yield "check"
    if list_fixable(check, phase):
        yield "fix"
    if phase == "build":
        if needs_evidence(board):  # it can need hours or other people, so it comes early
            yield "evidence"
        if ranking is None or ranking["code_version"] != version:
            yield "rank"
        if ranking and not is_target_reached(board) and not is_stuck(board):
            yield "improve"
    if "video" not in board:
        yield "video"
    if "submission" not in board:
        yield "submit"
    if board.get("final", {}).get("code_version") != version:
        yield "final"
    yield "done"


def choose_step(board, version, skip=()):
    """Return the name of the step this project needs now."""
    skip = {*skip, *board.get("skipped", [])} & {*SKIPPABLE}  # the other steps need what comes before them
    return next(step for step in list_due_steps(board, version) if step not in skip)


def find_waiting(board, version):
    """What only a person can do, as (the app's page for it, text). It never holds up the agents, so it has to be easy to see."""
    if "brief" not in board:
        return []
    tasks, check, final = read_tasks(board).values(), board.get("check") or {}, board.get("final") or {}
    phase = get_phase(board["brief"])
    waiting = [("build", f"{task['title']}. Done when: {task['done_when']}") for task in tasks if task["status"] == "open" and task.get("by_hand")]
    fixable = list_fixable(check, phase)
    waiting += [("check", f"Still broken after several tries: {one_line(problem)}") for problem in check.get("problems", []) if problem not in fixable]
    if final.get("code_version") == version:
        waiting += [("submit", problem) for problem in final["problems"]]
    else:
        waiting += [("check", item) for item in check.get("person", [])]
    waiting += [
        ("proof", f"Nobody has confirmed this claim yet: {item['claim']} ({item['proof']}). Read it, then confirm it in the app")
        for item in list_values(board, "evidence").values() if item.get("attached") and not item["verified"]
    ]
    if "submission" in board and board.get("video", {}).get("code_version", version) != version:
        waiting.append(("video", "The video shows older code. If the screen changed since then, make it again without tokens: allnighter video"))
    return waiting


def list_waiting(board, version):
    return [text for _, text in find_waiting(board, version)]


def take_next(project, person, agent, take=False, skip=()):
    """Choose a step and claim it. Returns (step, task or None, who has it if we don't)."""
    board = read_board(project)
    step = choose_step(board, get_code_version(project), skip)
    holder, lasts = f"{person}/{agent}", 0 if take else WORK_LASTS
    if step in ("over", "done"):
        return step, None, ""
    choices = [(task["id"], task) for task in list_open_tasks(board, person, agent)] if step == "build" else [(step, None)]
    held = release(project, holder)  # an agent does one thing at a time,
    choices.sort(key=lambda choice: choice[0] not in held)  # and first finishes what it began
    owner = ""
    for name, task in choices:
        owner = claim(project, f"claim/{name}", holder, lasts)
        if owner == holder:
            if step == "fix":
                put(project, "fixing", holder)  # the next check says whether this try helped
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


def describe_status(board, version):
    """A few lines for a person: time, tasks, rank, evidence and what is next."""
    brief = board.get("brief")
    if brief is None:
        return "No hackathon yet. Start with: allnighter read <link to its page>"
    tasks = [task for task in read_tasks(board).values() if task["status"] != "dropped"]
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
    for task_id, task in sorted(read_tasks(board).items(), key=lambda item: item[1]["order"]):
        if task["status"] == "open":
            owner = "/".join(filter(None, [task.get("person"), task.get("agent")])) or "anyone"
            lines.append(f"  {task_id}  {one_line(task['title'], 80)}  ({'a person' if task.get('by_hand') else owner})")
    waiting = list_waiting(board, version)
    if waiting:
        lines += ["Waiting for one of you:", *(f"- {item}" for item in waiting)]
    lines.append(f"Next: {choose_step(board, version)}. Tell any agent: do the next hackathon step")
    return "\n".join(lines)
