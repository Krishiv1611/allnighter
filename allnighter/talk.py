"""Talk to an agent at any step: ask something, wish for a feature, or change the plan, the idea or the video.

Each message gets a short session of its own, so its answer never waits for the step that runs. But only one agent at a
time may change the project. While another one works, this agent answers, changes the plan, or passes the message on.
"""
import secrets
import time
from contextlib import ExitStack
from pathlib import Path

from allnighter.activity import say_plainly
from allnighter.agents import AGENTS
from allnighter.autopilot import STEP_TIMEOUT, only_one, run_prompt, stop_file
from allnighter.board import add_usage, get, list_values, put, read_board, read_rows, say_done
from allnighter.code_version import get_code_version
from allnighter.hack_commands import STEPS, get_person, list_agents, pick, to_text
from allnighter.hackathon import choose_step, describe_freeze, describe_time, one_line, read_tasks
from allnighter.notes import told_folder
from allnighter.people import describe_team_now, find_work, name_agent
from allnighter.push import push_work
from allnighter.sessions import note_session
from allnighter.tasks import NAMES_STEP, TALK_PROMPT, name_step
from allnighter.team_notes import allnighter_command

PAGE_NAMES = {"tonight": "Overview", "build": "Tasks"}  # where the address of a page isn't its name
EARLIER = 8  # messages that the next agent sees
SHOWN_TASKS = 60
LASTS = STEP_TIMEOUT + 5 * 60  # seconds. After that, no answer will come any more
MARK = "ANSWER:"  # some agents print everything they said, so this shows where the answer begins
PROMPT = (
    TALK_PROMPT + ": {command} talk --show {message}\n"
    "Nobody can press a key while you work. Never use git push: Allnighter pushes your commits afterwards. Never publish or post anything. "
    f"Your last message goes to the person. Begin it with {MARK}\n" + NAMES_STEP + "{text}"
)
ALONE = """Nobody else works on this project right now, so do what they want now, not later: change it, add a test, try it as a person would (allnighter browse), and commit. After a change to the video, render it again.
Only if it would take you more than about half an hour, make tasks of it instead, and tell them to press Start."""
BUSY = """{who} the project right now. So don't change its files, don't start it, and don't make the video. You can answer, and change the plan. Agents take the tasks one after another.
If a part of the message is about exactly what is being done right now, pass on that part. The working agent hears it with its next action: allnighter tell "<only that part, complete>"
Save all other parts yourself. Never do both with the same wish, or it is in the plan twice."""


def make_key(project, message):
    return f"talk/{get_person(project)}/{message}"


def say(project, text, page="", agent=""):
    """Keep what the person wrote. Returns its ID."""
    agents = list_agents(project)
    if not text.strip():
        raise ValueError("Write something first.")
    if not agents or agent and agent not in agents:
        raise ValueError("Choose an agent that is installed on this laptop.")
    message = secrets.token_hex(4)
    put(project, make_key(project, message), {"text": text.strip(), "page": page, "agent": agent or agents[0], "time": time.time()})
    return message


def list_messages(project):
    """What this person and the agents said to each other, the oldest first."""
    messages = list_values(read_board(project), f"talk/{get_person(project)}")
    return sorted(({**message, "id": message_id} for message_id, message in messages.items()), key=lambda message: message["time"])


def find_worker(project):
    """Which of our agents does a step now, in words, or ""."""
    for work in find_work(read_rows(project), read_board(project), get_person(project)):
        if work["step"] and not work["beside"]:
            return f"{name_agent(work['agent'])} does the step '{work['step']}'{': ' + one_line(work['title']) + ',' if work['title'] else ''} and changes"
    return ""


def answer(project, message_id, is_busy=False):
    """Let an agent answer. is_busy: something else runs in this project, also if no agent does it."""
    key = make_key(project, message_id)
    if get(project, key) is None:
        raise ValueError("This message doesn't exist any more.")
    with ExitStack() as held:
        worker = find_worker(project)
        is_alone = not (is_busy or worker)
        if is_alone:
            try:
                held.enter_context(only_one(project))
            except ValueError:  # somebody has the lock
                is_alone = False
        message = {**get(project, key), "alone": is_alone, "worker": worker or "Another agent changes"}
        put(project, key, message)
        prompt = PROMPT.format(command=allnighter_command(), message=message_id, text=name_step("", {"title": one_line(message["text"], 300)}))
        for agent in sorted(list_agents(project), key=lambda agent: agent != message["agent"]):  # the chosen one first
            began = time.time()
            result = run_prompt(project, agent, prompt, "talk", stop_file(project).exists if is_alone else lambda: False)
            add_usage(project, get_person(project), agent, result["tokens"])
            note_session(project, "talk", agent, result["tokens"], (time.time() - began) / 60, one_line(message["text"], 200), result["answer"], "limit" if result["out_of_usage"] else "failed" if result["failed"] else "done")
            say_done(project, get_person(project), f"{agent}+chat")  # one that crashed can't say it itself
            if not result["failed"]:
                break
        pushed = push_work(project, get_person(project)) if is_alone else ""
    said = result["answer"].rpartition(MARK)[2].strip()
    if result["failed"]:  # the end of what it printed is often an error of a program, which helps nobody alone
        said = f"{name_agent(agent)} didn't finish. Send it again, or choose another agent. The last thing it said: {one_line(said[-300:], 300)}"
    put(project, key, {**message, "agent": agent, "answer": said, "failed": bool(result["failed"]), "ended": time.time()})
    return "\n".join(filter(None, [said, pushed]))


def stop_answer(project, message_id):
    """The person stopped the agent. The board remembers it, because the page may be closed and opened again."""
    key = make_key(project, message_id)
    message = get(project, key)
    if message and "answer" not in message:
        put(project, key, {**message, "answer": "You stopped it.", "failed": True, "ended": time.time()})


def tell(project, text):
    """The agent that works right now hears this with its next action. See hear() in notes.py."""
    folder = told_folder(project)
    folder.mkdir(exist_ok=True)
    path = folder / f"{time.time_ns()}.new"
    path.write_text(text, encoding="utf-8")
    path.replace(path.with_suffix(".txt"))  # agents look for this name, so they never read half a message
    return "The agent that works right now hears it with its next action. If it's done already, the next one hears it."


# ---------- What the agent sees ----------

def describe_message(message):
    said = f"\n  {AGENTS[message['agent']]['name']}: {one_line(message['answer'], 600)}" if message.get("answer") and not message.get("failed") else "\n  (not answered)"
    return f"- They: {one_line(message['text'], 600)}{said}"


def make_talk_text(project, message_id):
    message, board = get(project, make_key(project, message_id)), read_board(project)
    if message is None:
        raise ValueError("This message doesn't exist any more.")
    tasks = sorted(read_tasks(board).values(), key=lambda task: task["order"])
    shown = [{"id": task_id, **pick(task, "title", "status", "kind", "by_hand", "person")} for task_id, task in sorted(read_tasks(board).items(), key=lambda item: item[1]["order"]) if task["status"] == "open"]
    done = [one_line(task["title"], 80) for task in tasks if task["status"] == "done"]
    earlier = [describe_message(item) for item in list_messages(project) if item["time"] < message["time"]][-EARLIER:]
    brief, idea = board.get("brief"), board.get("idea")
    return "\n\n".join(filter(None, [
        (STEPS / "talk.md").read_text(encoding="utf-8").strip(),
        ALONE if message.get("alone") else BUSY.format(who=message.get("worker", "Another agent changes")),
        "\n".join(filter(None, [
            "NOW",
            brief and f"{brief['name']}: {describe_time(brief)}. {describe_freeze(brief)}",
            idea and "Idea: " + to_text(pick(idea, "name", "one_line", "user", "main_path", "features")),
            f"The next step of the plan: {choose_step(board, get_code_version(project))}",
            "Open tasks: " + (to_text(shown[:SHOWN_TASKS]) if shown else "none"),
            f"Done: {'; '.join(done[-20:])}" if done else "",
        ])),
        "WHAT YOU SAID TO EACH OTHER BEFORE\n" + "\n".join(earlier) if earlier else "",
        f"THEIR MESSAGE{', written on the page ' + PAGE_NAMES.get(message['page'], message['page'].capitalize()) if message.get('page') else ''}\n{message['text']}",
    ]))


def describe_talk(project, workers):
    """For the page: each message with its state, and what its agent is doing. workers: {ID: the Worker that waits for the answer}."""
    talk = []
    for message in list_messages(project)[-30:]:
        job = workers[message["id"]].describe() if message["id"] in workers else None
        is_over = job["ended"] if job else time.time() - message["time"] > LASTS
        state = "failed" if message.get("failed") else "answered" if "answer" in message else "failed" if is_over else "working"
        last = job["lines"][-1].strip() if job and job["lines"] else ""
        missing = f"It ended without an answer. {last}".strip()
        talk.append({**message, "state": state, "doing": say_plainly(last) if state == "working" else "", "answer": message.get("answer") or (missing if state == "failed" else "")})
    return talk
