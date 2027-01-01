"""What happens right now, in a few lines: who works on what, since when, what comes next, and what a person must do.

Python reads it from the board, so it costs no tokens. The chat answers "what is happening?" with it at once, and every
agent in the chat gets it, because one that had to find it out itself needed up to 90,000 tokens.
"""
import re
import time

from allnighter.activity import one_line, say_plainly
from allnighter.agents import AGENTS, leave_out
from allnighter.autopilot import load_limits
from allnighter.board import make_board, read_rows
from allnighter.code_version import get_code_version
from allnighter.hack_commands import get_person, list_agents, list_installed_agents
from allnighter.hackathon import find_waiting, list_open_tasks, read_tasks
from allnighter.people import find_work, list_names, name_agent, read_doing
from allnighter.later import describe_tests
from allnighter.pilot import SCOPES, read_pilot, read_saying
from allnighter.sessions import count_today, read_sessions
from allnighter.storage import read_last_actions
from allnighter.tasks import name_step
from allnighter.trouble import find_blockers, read_troubles, say_trouble

AVERAGE = 10  # sessions of which we take the average time
WINDOWS = {"five_hour": "5-hour limit", "seven_day": "weekly limit"}
ASKS = re.compile(  # short, and about nothing else. Everything longer goes to an agent
    r"(so |and |ok |hey |now )*((what('?s| is)?|whats) (it |autopilot |claude|antigravity|my agents?|the agents?|happening|running|going on|being done|next|up)\b|is (it|an?y? ?thing|autopilot|claude|antigravity|my agent|the agent|something) (still |even )?(running|working|stuck|idle|doing)|(it|autopilot|claude|antigravity|my agent) (is|looks|seems) (stuck|idle)\b|status\b|(how )?far (are we|is it))",
    re.IGNORECASE)
LONGEST = 60  # letters


def is_asking(text):
    """Does this message only ask what is going on?"""
    return len(text) <= LONGEST and bool(ASKS.match(text.strip()))


def say_ago(moment):
    minutes = int((time.time() - moment) // 60)
    return "just now" if minutes < 1 else f"{minutes} min ago" if minutes < 90 else f"{minutes / 60:.0f} h ago"


def say_lasting(moment):
    minutes = int((time.time() - moment) // 60)
    return f"{minutes} min" if minutes < 90 else f"{minutes / 60:.1f} h"


def describe_work(work):
    what = work["title"] or work["what"] or (name_step(work["step"], None) if work["step"] else "something without a name")
    return f"{name_agent(work['agent'])}: {one_line(what, 120)}, for {say_lasting(work['since'])}"


def describe_agents(project):
    here, limits, troubles, said = list_agents(project), load_limits(project), read_troubles(project), []
    for agent in leave_out(list_installed_agents()):
        name = AGENTS[agent]["name"]
        used = [f"{window['used']:.0%} of its {WINDOWS[key]} used, new {time.strftime('%a %H:%M', time.localtime(window['resets']))}" for key, window in limits.get(agent, {}).items() if key in WINDOWS]
        said.append(" ".join(filter(None, [f"{name} {'works here' if agent in here else 'is turned off here'}.", say_trouble(troubles.get(agent, {}).get("kind"), name), ", ".join(used) + "." if used else ""])))
    return " ".join(said)


def describe_now(project):
    """[(what it is about, the words)], the most important first."""
    rows, me = read_rows(project), get_person(project)
    board, pilot, saying = make_board(rows), read_pilot(project), read_saying(project)
    tasks, version = read_tasks(board), get_code_version(project)
    work = [item for item in find_work(rows, board, me) if not item["is_chat"]]
    lines = [("Right now", "; ".join(map(describe_work, work)) + "." if work else "No agent of yours works at this moment.")]
    if work and (actions := read_last_actions(project, [item["agent"] for item in work])):
        lines.append(("Last actions", "; ".join(f"{say_plainly('> ' + action['text'] if action['kind'] == 'command' else 'Edit ' + action['text'])} ({say_ago(action['time'])})" for action in actions) + "."))
    state = f"On: {SCOPES[pilot['scope']].lower()}. {count_today(project):,} of {pilot['tokens']:,} new tokens used today." if pilot["on"] else "Off."
    lines.append(("Autopilot", " ".join(filter(None, [state, saying.get("text") if pilot["on"] and not work else ""]))))
    needs = [item["text"] for item in find_blockers(project, {agent: AGENTS[agent]["name"] for agent in list_agents(project)})]
    needs += [item["text"] for item in find_waiting(board, version) if item.get("person", "") in ("", me)]
    lines.append(("Needs you", "; ".join(one_line(text.partition(". Done when: ")[0], 110) for text in needs[:4]) + (f"; and {len(needs) - 4} more" if len(needs) > 4 else "") + "." if needs else "Nothing."))
    opened = list_open_tasks(board, me) + list_open_tasks(board, me, beside=True)
    done = sum(task["status"] == "done" for task in tasks.values())
    if tasks:
        following = "; ".join(one_line(task["title"], 80) for task in opened[:3])
        lines.append(("Tasks", f"{done} done, {len(opened)} open for agents." + (f" Next: {following}." if following else "")))
    if tests := [f"{test['what']} ({test['state']})" for test in describe_tests(project)]:
        lines.append(("Tests in the background", "; ".join(tests) + "."))
    minutes = [session["minutes"] for session in read_sessions(project) if session["step"] == "build" and session["result"] == "done"][-AVERAGE:]
    if minutes:
        lines.append(("Speed", f"A build session took {sum(minutes) / len(minutes):.0f} minutes on average, and a big task needs several."))
    for name in list_names(board, me)[1:]:
        theirs = [describe_work(item) for item in find_work(rows, board, name)] + list(filter(None, [read_doing(rows, name)]))
        lines.append((name, "; ".join(theirs) + "." if theirs else "Nobody works there right now."))
    lines.append(("Your agents", describe_agents(project)))
    return lines


FREE = "\n\n_Allnighter read this from the plan, without an agent, so it cost nothing. Write more than that, and an agent looks deeper._"


def say_now(project):
    return "\n".join(f"**{about}:** {words}" for about, words in describe_now(project))
