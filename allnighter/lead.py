"""One agent leads: the one that you talk to in the chat.

It knows what the people want, because its conversation goes on for the whole project (resume.py) and it writes down what counts (memory.py).
The others build, each in a fresh session, which is cheap and lets several work at once. What a lot depends on goes to the lead first. It
doubts the result, tries samples itself, and sends back what is wrong. And an agent that misses something asks it: `allnighter lead "..."`.
Each of these is a message in the chat, so a person can watch it.
"""
import os
import secrets
import time

from allnighter.board import get, list_values, put, read_board
from allnighter.hackathon import get_phase, is_last_call, one_line, read_tasks
from allnighter.memory import LEADS, list_memory
from allnighter.pace import name_pace

LONGEST_CHECK = 15 * 60  # seconds
LONGEST_ANSWER = 8 * 60  # the same for a question of an agent, which waits for it. Claude Code ends a command after 10 minutes
LOOK_AFTER = 4  # finished tasks
UPDATE_AFTER = 2 * 60 * 60  # seconds. After that, one finished task is enough, so that the person hears from the lead
SEND_BACK_AFTER = 6 * 60 * 60  # seconds, before the same step can be sent back once more. Otherwise two agents that disagree never end
CHECKS = {  # what came in, as a question that a person understands, and what the lead looks at
    "hunt": ("Is this list of rivals right?", "Open 3 projects from the list. Do they really take part, and in which track? Then think of 2 ways in which other teams could be found that nobody has tried, and try one. A strong rival that is missing costs more than ten weak ones that are wrong."),
    "council": ("Would this idea really win?", "Is the best idea also the best for these judges and for what this team can do until the deadline? Which point against it would stop us from winning, and is it true? Look up the one fact that everything rests on."),
    "plan": ("Is this the right plan?", "Does each heavy criterion have a task, does the riskiest part come first, and is there proof from people outside of the team early enough? Is something missing that the people asked for? Which task would no judge ever notice? Does a task wait for others without saying so in \"after\"?"),
    "rank": ("Can this place be true?", "Are the rivals in the table in our track, and are strong ones missing? Open the first one and the one right above us, and read them yourself. Would a judge really put us there? If something that we know about the rivals is missing for the judges, save it first: allnighter save facts."),
    "build": ("Does this really work?", "Read the commits of these tasks (git log, git show). Does the code do what \"done when\" says, or only look like it? Is anything made up, hidden or left out? Run the tests that belong to it. Don't start the project if another agent works on it."),
}
REDO = ("hunt", "rank", "test")  # steps that can be sent back. What is wrong in the plan or the code, the lead repairs with tasks


def find_chat(project):
    """The conversation that goes on: the newest one."""
    from allnighter.talk import list_messages

    return next((message.get("chat", "") for message in reversed(list_messages(project))), "")


def list_unseen(project, person):
    """Finished tasks of our agents that the lead hasn't looked at: [(ID, task)]."""
    from allnighter.talk import list_messages

    board = read_board(project)
    last = max((message["time"] for message in list_messages(project) if message.get("mode") == "check" and message.get("step") == "build"), default=0)
    return [(name, task) for name, task in read_tasks(board).items() if task["status"] == "done" and not task.get("by_hand") and task.get("by") == person and task.get("time", 0) >= last]


def describe_unseen(project, person, since):
    """What the lead should look at after a building session, or "". Not each small task, because a look costs about as much as a small repair."""
    unseen, board = list_unseen(project, person), read_board(project)
    counts = [task for _, task in unseen if task.get("time", 0) >= since and (task.get("first") or task.get("unsure"))]
    checked = (describe_lead(board, person)["checked"] or {}).get("time", 0)
    is_long_ago = time.time() - checked > UPDATE_AFTER and name_pace(board) != "saver"
    if not unseen or not counts and len(unseen) < LOOK_AFTER and not is_long_ago:
        return ""
    return "\n".join(
        f"- {name} {task['title']}. Done when: {one_line(task['done_when'], 300)} Its agent says: {one_line(task.get('result', ''), 300)} Commit: {task.get('commit', '')[:12]}."
        + (f" It isn't sure about this: {task['unsure']}" if task.get("unsure") else "") for name, task in unseen[-8:]
    )


def ask_lead(project, question, agent=""):
    """An agent misses something. Returns the answer of the lead, which knows what was said, decided and tried."""
    from allnighter.hackathon import find_holder
    from allnighter.board import read_rows
    from allnighter.hack_commands import get_person
    from allnighter.talk import answer, list_agents, make_key

    if os.environ.get(LEADS):
        raise ValueError("You are the lead agent yourself. Search the record with: allnighter recall <words>")
    if not question.strip():
        raise ValueError("Write your question.")
    agents, rows, holder = list_agents(project), read_rows(project), f"{get_person(project)}/{agent}"
    if not agents:
        raise ValueError("No agent is installed that could answer. Search the record with: allnighter recall <words>")
    task = next((f"{name} {task['title']}" for name, task in read_tasks(read_board(project)).items() if agent and find_holder(rows, name) == holder), "")
    message, late = secrets.token_hex(4), time.time() + LONGEST_ANSWER
    put(project, make_key(project, message), {
        "text": question.strip()[:4000], "what": task, "mode": "ask", "by": agent or "an agent", "page": "", "agent": agents[0], "time": time.time(), "chat": find_chat(project), "alone": False,
    })
    said = answer(project, message, True, lambda: time.time() > late)
    if (get(project, make_key(project, message)) or {}).get("failed"):
        return "The lead agent can't answer now. Search the record with: allnighter recall <words>. If it isn't there, take the simplest way that can be changed later, and say so with --unsure when you finish."
    return said


def check_result(project, step, result, should_stop=lambda: False):
    """Let the lead doubt this. It never stops the work: if no agent can look, the result counts as it is."""
    from allnighter.talk import answer, list_agents, make_key

    agents, brief = list_agents(project), get(project, "brief")
    if step not in CHECKS or not agents or not result or brief and (get_phase(brief) == "over" or is_last_call({"brief": brief})):  # at the very end, the time counts more
        return
    message, late = secrets.token_hex(4), time.time() + LONGEST_CHECK
    put(project, make_key(project, message), {
        "text": CHECKS[step][0], "what": str(result)[:6000], "step": step, "mode": "check", "by": "Allnighter", "page": "", "agent": agents[0], "time": time.time(), "chat": find_chat(project), "alone": False,
    })
    print(f"The lead agent checks this: {CHECKS[step][0]}", flush=True)
    try:
        print("  The lead agent: " + one_line(answer(project, message, True, lambda: should_stop() or time.time() > late), 500), flush=True)
    except (RuntimeError, ValueError, OSError) as error:
        print(f"  The lead agent couldn't look at it: {one_line(str(error))}", flush=True)


def send_back(project, step, why):
    """The lead isn't satisfied. The step becomes due again, and its next agent reads why. Returns what to tell."""
    if step not in REDO:
        raise ValueError(f"Only these can be sent back: {', '.join(REDO)}. Repair the plan with allnighter task, and the code with a task for it: allnighter task new --kind fix --next ...")
    if not why.strip():
        raise ValueError("Say what was wrong, and what to do differently.")
    before = (get(project, "redo") or {}).get(step)
    if before and time.time() - before["time"] < SEND_BACK_AFTER:
        raise ValueError(f"This was sent back already, because: {before['why']} Repair yourself what you can. If that isn't enough, let a person decide: allnighter ask \"...\"")
    put(project, "redo", {**(get(project, "redo") or {}), step: {"why": one_line(why, 600), "time": time.time()}})
    if step == "hunt":
        put(project, "hunt", "again")
    if step == "test":
        put(project, "test_again", time.time())
    return "An agent does it again, and reads your reason first."


def describe_sent_back(board, step):
    """For the agent that does the step again."""
    sent = (board.get("redo") or {}).get(step)
    return f"THE LEAD AGENT SENT THIS STEP BACK: {sent['why']}" if sent and time.time() - sent["time"] < SEND_BACK_AFTER else ""


def describe_lead(board, me):
    """For the page: the direction, and what the agents remember."""
    last = max((message for name, message in list_values(board, f"talk/{me}").items() if message.get("mode") == "check" and message.get("answer")), key=lambda message: message["time"], default=None)
    return {"direction": board.get("direction"), "memory": list_memory(board), "checked": last and {name: last.get(name) for name in ("text", "answer", "time", "failed")}}
