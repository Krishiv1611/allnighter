"""The steps "test" and "jury": agents that didn't build the project try to break it, and one judges it like a stranger.

`allnighter check` finds only what somebody thought of before. So after it, agents look for more in three sessions,
each with other eyes. What they find becomes tasks, and they look again until a round finds nothing serious.
Python counts what they tried and decides when it's enough, because a tester always finds something.
"""
import re
import time
from pathlib import Path

from allnighter.board import ME
from allnighter.pace import get_pace

LOOKS = {"user": "Used it like a real user", "attacker": "Attacked it", "code": "Read its code and its tests"}
SEVERITIES = ("serious", "small", "better")
FEWEST = 8  # things that an agent must have tried, before it may say what it found
FEWEST_DONE = 4  # of them really done, and not skipped
FEWEST_WORDS = 3  # that say what was done and what happened
TRIED = re.compile(r"\W*(\d+)\W+(OK|BUG|SKIP)\b")  # how each line begins that says what was tried
MOST_BETTER = 2  # wishes in one look, because each one is new code. The team can want fewer, see pace.py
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


def get_due(test):
    """The looks of this round. Up to version 0.8, each round had all of them."""
    return test.get("due") or [*LOOKS]


def is_complete(test):
    return all(look in test["looks"] for look in get_due(test))


def list_next_looks(board):
    """The looks of the next round, or [] if it's enough. What was fine the last time isn't tried again, unless the team wants that."""
    test, pace = board["test"], get_pace(board)
    if has_new_work(board):
        return [*pace["after_new_work"]]
    if not test["serious"] or test["round"] >= min(pace["rounds"], count_rounds(board["brief"])):
        return []
    return [look for look in LOOKS if pace["repeats_all"] or test["looks"].get(look, {}).get("serious")]


def is_asked(board):
    """True if a person wants another round, and it isn't complete yet."""
    asked, test = board.get("test_again", 0), board.get("test")
    return bool(asked) and (test is None or asked > test["begun"] or asked == test["begun"] and not is_complete(test))


def find_looks(board, version):
    """The looks that are due now. Each one can go to another member, at the same moment."""
    test = board.get("test")
    if test is None or board.get("test_again", 0) > test["begun"]:
        return [*LOOKS]
    missing = [look for look in get_due(test) if look not in test["looks"]]
    return missing if missing or test["code_version"] == version else list_next_looks(board)


def number_round(board):
    """(its number, its beginning, its looks) for the round that the next look belongs to. Every laptop finds the same without asking the others."""
    test, asked = board.get("test"), board.get("test_again", 0)
    if asked > (test or {"begun": 0})["begun"]:
        return 1, asked, [*LOOKS]
    if test is None:
        return 1, 0, [*LOOKS]
    if not is_complete(test):
        return test["round"], test["begun"], get_due(test)
    return 1 if has_new_work(board) else test["round"] + 1, test["time"], list_next_looks(board)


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
    put(project, "test_again", time.time())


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
    if bare := next((item for item, line in zip(value["tried"], lines) if len(re.findall(r"\w+", item[line.end():])) < FEWEST_WORDS), ""):
        raise ValueError(f'"{one_line(bare, 80)}" says nothing. Write what you did and what happened, or why this point doesn\'t fit this project.')
    if sum(line[2] != "SKIP" for line in lines) < FEWEST_DONE:
        raise ValueError(f"Almost everything was skipped, so nothing was tested. Do at least {FEWEST_DONE} points. If the product doesn't start or can't be used, that is a serious BUG and no reason to skip.")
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


def limit_wishes(value, most):
    wishes = [bug for bug in value["bugs"] if bug["severity"] == "better"]
    return {**value, "bugs": [bug for bug in value["bugs"] if bug not in wishes[most:]]}


def make_task(bug, found_by, commit=""):
    from allnighter.hackathon import one_line

    is_wish = bug["severity"] == "better"
    where = f" Where: {one_line(bug['where'])}." if bug.get("where") else ""
    return {
        "title": one_line(bug["title"], 150), "kind": "feature" if is_wish else "fix", "found_by": found_by, "severity": bug["severity"], "found_at": commit,
        "done_when": f"This is true now: {one_line(bug['expected'], 300)}" + ("" if is_wish else " A test that fails without the repair passes with it."),
        "notes": f"Steps: {one_line(bug['steps'], 800)} Happened: {one_line(bug['happened'], 400)}{where}",
    }


def find_own_look(board, rows, version, said):
    """Which look this is. The agent says it. If it forgot, this laptop knows which one it took."""
    due = find_looks(board, version)
    if not due:
        raise ValueError("No look is due, because a round just ended on this code. For another one: allnighter run --test")
    if said in LOOKS and said not in due:
        raise ValueError(f'Somebody saved the look "{said}" of this round already.')
    ours = [look for look in due if rows.get(f"claim/test-{look}", {}).get("person") == ME and rows[f"claim/test-{look}"]["value"]]
    return said if said in due else [*ours, *due][0]


def save_findings(project, step, value):
    """Remember what was tried, and turn what was found into tasks. Returns what to tell the agent."""
    from allnighter.board import put, read_board, read_rows
    from allnighter.code_version import get_code_version, run_git
    from allnighter.hackathon import add_tasks, find_holder, one_line

    board, rows, version = read_board(project), read_rows(project), get_code_version(project)
    look = find_own_look(board, rows, version, value.get("look") if isinstance(value, dict) else "") if step == "test" else ""
    value = limit_wishes(check_findings(value, list_points(f"test_{look}" if look else step)), get_pace(board)["wishes"])
    serious = sum(bug["severity"] == "serious" for bug in value["bugs"])
    found = {
        "time": time.time(), "agent": find_holder(rows, f"test-{look}" if look else step).partition("/")[2], "summary": one_line(value["summary"], 400),
        "tried": [one_line(item, 300) for item in value["tried"][:40]], "found": len(value["bugs"]), "serious": serious,
    }
    if step == "jury":
        put(project, "jury", {**found, "code_version": version, "round": (board.get("jury") or {}).get("round", 0) + 1})
    else:
        number, begun, due = number_round(board)
        put(project, f"look/{look}", {**found, "code_version": version, "round": number, "begun": begun, "due": due})
        if rows.get(f"claim/test-{look}", {}).get("person") == ME:
            put(project, f"claim/test-{look}", "")
    if look == "user" and board.get("demo_changed"):
        put(project, "demo_changed", None)  # this tester was told the old steps
    commit = (run_git(project, "rev-parse", "HEAD") or "").strip()
    add_tasks(project, [make_task(bug, step, commit) for bug in value["bugs"]])
    return f"Saved. {len(value['bugs'])} findings are tasks now, {serious} of them serious. Another agent repairs them, so don't do it yourself."


def list_found(board):
    """What testers and the jury found so far, for the next one."""
    from allnighter.hackathon import one_line, read_tasks

    tasks = sorted((task for task in read_tasks(board).values() if task.get("found_by")), key=lambda task: task["order"])
    return "\n".join(f"- {one_line(task['title'], 120)} ({'repaired: ' + one_line(task.get('result', ''), 150) if task['status'] == 'done' else task['status']})" for task in tasks[-40:])
