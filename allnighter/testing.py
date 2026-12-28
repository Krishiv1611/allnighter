"""The steps "test" and "jury": agents that didn't build the project try to break it, and one judges it like a stranger.

`allnighter check` finds only what somebody thought of before. So after it, agents look for more in three sessions,
each with other eyes. What they find becomes tasks, and they look again until a round finds nothing serious.
Python counts what they tried and decides when it's enough, because a tester always finds something.
"""
import re
import time
from pathlib import Path

LOOKS = {"user": "Used it like a real user", "attacker": "Attacked it", "code": "Read its code and its tests"}
SEVERITIES = ("serious", "small", "better")
FEWEST = 8  # things that an agent must have tried, before it may say what it found
TRIED = re.compile(r"\W*(\d+)\W+(OK|BUG|SKIP)\b")  # how each line begins that says what was tried
MOST_BETTER = 2  # wishes in one look, because each one is new code
JURY_ROUNDS = 2
HOUR = 60 * 60
TIME_NEEDED = {"test": 2 * HOUR, "jury": HOUR}  # before the deadline. Later, a repair could break what works


def has_time(board, step):
    return board["brief"]["deadline_time"] - time.time() > TIME_NEEDED[step]


def count_rounds(brief):
    """Rounds in a row: 1 in a hackathon of a few hours, 3 from 24 hours on."""
    from allnighter.hackathon import get_total_time

    return min(3, 1 + int(get_total_time(brief) // (12 * HOUR)))


def has_new_work(board):
    """True if something was built or repaired since the last look, that no tester had asked for."""
    from allnighter.hackathon import read_tasks

    return any(
        task["status"] == "done" and task["kind"] in ("feature", "design", "fix") and not task.get("found_by") and task.get("time", 0) > board["test"]["time"]
        for task in read_tasks(board).values()
    )


def find_look(board, version):
    """Which look of the testing is due now, or "" if none is."""
    first, test = next(iter(LOOKS)), board.get("test")
    if test is None:
        return first
    missing = [look for look in LOOKS if look not in test["looks"]]
    if missing:
        return missing[0]
    if test["code_version"] == version:
        return ""
    return first if has_new_work(board) or test["serious"] and test["round"] < count_rounds(board["brief"]) else ""


def needs_jury(board, version):
    """Once before the end, and again if it found something serious that was repaired since."""
    jury = board.get("jury")
    if jury is None:
        return True
    return bool(jury["code_version"] != version and jury["serious"] and jury["round"] < JURY_ROUNDS)


def ask_for_round(project):
    """A person wants another round now, whatever the plan says."""
    from allnighter.board import get, put

    if get(project, "brief") is None:
        raise ValueError("Read the hackathon first. The testers must know what the project is for.")
    put(project, "test", {"round": 0, "looks": {}, "time": time.time(), "code_version": "", "serious": 0, "again": True})


# ---------- What the agents found ----------

def list_points(name):
    """The numbered points in the text of a look or of the jury, as {"1": "Do the main path ..."}."""
    text = (Path(__file__).parent / "steps" / f"{name}.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^(\d+)\. (.+)$", text, re.MULTILINE))


def check_findings(value, points):
    from allnighter.hackathon import need, need_list, one_line

    need(value, "tried", "summary")
    need_list(value["tried"], str, "tried", '["Saved an empty form: it said what is missing"]')
    if len(value["tried"]) < FEWEST:
        raise ValueError(f'"tried" names {len(value["tried"])} things. Try at least {FEWEST}, and say for each what happened.')
    lines = [TRIED.match(item) for item in value["tried"]]
    if None in lines:
        raise ValueError(f'Begin each line of "tried" with the number of its point and OK, BUG or SKIP, such as "3. BUG: two clicks saved it twice". This one doesn\'t: {one_line(value["tried"][lines.index(None)], 150)}')
    said = {line[1] for line in lines}
    if missing := [f"{number}. {one_line(text, 100)}" for number, text in points.items() if number not in said]:
        raise ValueError('"tried" says nothing about these points. Do them now. If one doesn\'t fit this project, write SKIP and why:\n' + "\n".join(missing))
    bugs = value.get("bugs") or []
    need_list(bugs, dict, "bugs", '[{"title": "...", "severity": "serious", "steps": "...", "expected": "...", "happened": "..."}]')
    for bug in bugs:
        need(bug, "title", "severity", "steps", "expected", "happened")
        if bug["severity"] not in SEVERITIES:
            raise ValueError(f"The severity of a bug is one of: {', '.join(SEVERITIES)}")
    seen, written = sum(line[2] == "BUG" for line in lines), sum(bug["severity"] != "better" for bug in bugs)
    if seen > written:  # some agents see a bug, and then leave it out
        raise ValueError(f'{seen} lines of "tried" say BUG, but "bugs" has only {written}. Write each one down as a bug of its own. If two lines show the same bug, join them.')
    wishes = [bug for bug in bugs if bug["severity"] == "better"][:MOST_BETTER]
    return {**value, "bugs": sorted([bug for bug in bugs if bug["severity"] != "better"], key=lambda bug: bug["severity"] != "serious") + wishes}


def make_task(bug, found_by):
    from allnighter.hackathon import one_line

    is_wish = bug["severity"] == "better"
    where = f" Where: {one_line(bug['where'])}." if bug.get("where") else ""
    return {
        "title": one_line(bug["title"], 150), "kind": "feature" if is_wish else "fix", "found_by": found_by, "severity": bug["severity"],
        "done_when": f"This is true now: {one_line(bug['expected'], 300)}" + ("" if is_wish else " A test that fails without the repair passes with it."),
        "notes": f"Steps: {one_line(bug['steps'], 800)} Happened: {one_line(bug['happened'], 400)}{where}",
    }


def save_findings(project, step, value):
    """Remember what was tried, and turn what was found into tasks. Returns what to tell the agent."""
    from allnighter.board import put, read_board, read_rows
    from allnighter.code_version import get_code_version
    from allnighter.hackathon import add_tasks, find_holder, one_line

    board, version = read_board(project), get_code_version(project)
    look = find_look(board, version) if step == "test" else ""
    if step == "test" and not look:
        raise ValueError("No look is due, because a round just ended on this code. For another one: allnighter run --test")
    value = check_findings(value, list_points(f"test_{look}" if look else step))
    serious = sum(bug["severity"] == "serious" for bug in value["bugs"])
    found = {
        "time": time.time(), "agent": find_holder(read_rows(project), step).partition("/")[2], "summary": one_line(value["summary"], 400),
        "tried": [one_line(item, 300) for item in value["tried"][:40]], "found": len(value["bugs"]), "serious": serious,
    }
    if step == "jury":
        put(project, "jury", {**found, "code_version": version, "round": (board.get("jury") or {}).get("round", 0) + 1})
    else:
        test = board.get("test") or {"round": 0, "looks": {}}
        if len(test["looks"]) == len(LOOKS):  # this look begins a new round
            test = {"round": 0 if has_new_work(board) else test["round"], "looks": {}}
        looks = {**test["looks"], look: found}
        put(project, "test", {
            "round": test["round"] + (len(looks) == 1), "looks": looks, "time": time.time(), "code_version": version,
            "serious": sum(item["serious"] for item in looks.values()), "again": bool(test.get("again")) and len(looks) < len(LOOKS),
        })
    add_tasks(project, [make_task(bug, step) for bug in value["bugs"]])
    return f"Saved. {len(value['bugs'])} findings are tasks now, {serious} of them serious. Another agent repairs them, so don't do it yourself."


def list_found(board):
    """What testers and the jury found so far, for the next one."""
    from allnighter.hackathon import one_line, read_tasks

    tasks = sorted((task for task in read_tasks(board).values() if task.get("found_by")), key=lambda task: task["order"])
    return "\n".join(f"- {one_line(task['title'], 120)} ({'repaired: ' + one_line(task.get('result', ''), 150) if task['status'] == 'done' else task['status']})" for task in tasks[-40:])
