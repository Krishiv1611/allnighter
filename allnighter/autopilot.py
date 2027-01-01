"""`allnighter run`: do the next steps one after another, with whichever agent still has usage left.

Each step is a new, short session, because a long one sends its whole history again
with every action. Python builds, tests, counts and asks for scores itself. After that, an
agent goes further: testers after the check, a jury at the end.

One agent of each laptop builds. On the way to first place (see first_place.py), another one looks into things on the web
meanwhile, as a program of its own. So a page that it reads can never reach the agent that changes the code.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager, suppress
from pathlib import Path
from types import SimpleNamespace

from allnighter.agents import AGENTS, describe_line
from allnighter.board import ME, add_usage, book_spent, get, list_values, put, read_board, read_rows, release, renew, say_active, say_done, say_stopped
from allnighter.checks import describe_checks, run_checks
from allnighter.code_version import get_code_version, run_git
from allnighter.council import ask_council, describe_council
from allnighter.credits import saver
from allnighter.dates import format_date, get_begin
from allnighter.evidence_plan import is_settled
from allnighter.explore import describe_longlist, explore
from allnighter.final_check import describe_final, run_final_check
from allnighter.fresh_eyes import describe_eyes, look_with_fresh_eyes
from allnighter.git_tools import git, hold_lock, keep_awake, stop
from allnighter.find_rivals import scan, scan_if_old
from allnighter.hack_commands import find_missing_work, list_agents
from allnighter.hackathon import SKIPPABLE, TRIES, add_note, find_unchecked, choose_free_step, choose_idea, choose_own_step, get_freeze_time, get_last_call, get_phase, has_plan, is_exhausted, is_last_call, is_missing, is_target_reached, list_open_tasks, name_problem, one_line, read_tasks, take_next
from allnighter.hosting import update_online
from allnighter.judge import describe_ranking, rank, sort_judges
from allnighter.lead import check_result, describe_unseen
from allnighter.live_steps import LIVE, StepsFile, find_steps_file
from allnighter.locks import RENEW_AFTER, WORK_LASTS, is_lost, list_own
from allnighter.memory import LEADS
from allnighter.models import find_kind, get_choice, make_options
from allnighter.pace import name_pace
from allnighter.push import is_in_the_middle, list_clashing, push_work
from allnighter.research import find_angles
from allnighter.resume import GO_ON, SHORT, STEP_LASTS, Conversation, delete_old
from allnighter.roles import can_edit
from allnighter.rules_watch import look_if_old
from allnighter.sessions import find_midnight, note_session
from allnighter.settings import get_saved_role, read_file, read_settings, write_file
from allnighter.sources import has_sources
from allnighter.storage import read_actions
from allnighter.tasks import NAMES_STEP, RUN_PROMPT, name_step
from allnighter.team_notes import allnighter_command
from allnighter.team_sync import fetch_everything, read_team, start_saving
from allnighter.trouble import LOW_DISK, NO_DISK, SIGNS, find_trouble, measure_disk, note_trouble, say_trouble

STEP_TIMEOUT = 90 * 60  # seconds, for an agent that goes on working
SILENT = 45 * 60  # seconds without a sign of life. The claim of its step lasts as long
STUCK = 15 * 60  # the same for Claude Code, which prints all the time, also while a command runs. The others can be silent and still work
LAST_CALL = 10 * 60  # seconds before that. Without it, an agent was cut off one minute before its commit
TESTERS = ("test", "jury")  # steps for an agent that didn't write the code
RESULT_OF = {"test": "test", "jury": "jury", "evidence": "proof_plan"}  # these end only with a save. Changed code alone would start them again for ever
REST = 30 * 60  # seconds before we try an agent again that reached its limit
SHORT_REST = 5 * 60  # the same after an error, and longer each time it fails again
FOR_THE_END = 0.8  # of the tokens. The rest is for the video and the form, which come last
ONE_NIGHT = 12 * 60 * 60  # seconds that a run waits for the last call at most
ALMOST = 0.97  # of a plan's limit. Then nothing new begins with this agent
LONG_TRY = 10  # minutes. An agent that worked this long and failed did try the task
TIMEOUT_TOKENS = 100_000  # shortcut: a guess, because a stopped agent doesn't say what it used. Read its transcript if limits matter more
LOOK_AGAIN = 60  # seconds before we look again whether a teammate has finished
LOOK_FOR_OWNER = 20  # seconds between two looks if a teammate has taken over what an agent of ours does
SLEPT = 60  # seconds between two looks at a running agent. More means that the laptop slept
OUT_OF_USAGE = SIGNS["limit"]
ONLY_WAITS = 20 * 60  # seconds without a sign of life, once Antigravity says that it only waits for a command in the background. One that hangs never ends
WAITS = b"root agent idle; waiting for"
LEFT_OVER = 60  # seconds without a sign of life, once Claude Code gave its last answer and holds no step any more. Only a command that it forgot still runs then
NEEDS_A_PERSON = {
    "read": "Give me the hackathon's page first: allnighter read <link>",
    "choose": "Choosing the idea is your decision. Compare them with: allnighter open. Then choose one there, or with: allnighter choose \"<name>\"",
}
PROMPT = (
    RUN_PROMPT + ": {command} next {agent}{skipped}{mine}\n"
    "This session is cut off at {end}, whatever you are doing then, so look at the clock. Commit each part that works and is tested. From {last_call} on, start nothing new: commit what works, say in a note what is missing, and finish the task if it is done.\n"
    "Nobody is watching, so never wait for an answer. What only a person can decide, give or do, you ask, and then you go on: {command} ask \"<one question>\" --options \"A|B\" --meanwhile \"<what you go on with>\". Decide everything else yourself. Change files only in this folder. Never use git push: Allnighter pushes your commits after this step. Never publish or post anything. Finish with one plain sentence that says what a person has now that they didn't have before, without names of files.\n"
    "{clash}" + NAMES_STEP + "{name}"
)
CLASH = "First of all: the last session was stopped while it joined two versions, and these files still hold both: {files}. Join them so that nothing of either is lost, look into `git stash list` too, and run their tests.\n"


def share_board(project):
    """At once, because teammates wait for what a step brought, and see what the next one is."""
    if read_team(project):
        start_saving(project, now=True)


def stop_file(project):
    return Path(project) / ".allnighter" / "run.stop"


@contextmanager
def only_one(project):
    """Two runs in one folder would work against each other."""
    with hold_lock(Path(project) / ".allnighter" / "run.lock", "Allnighter is already working in this folder. To stop that: allnighter run --stop"):
        stop_file(project).unlink(missing_ok=True)
        yield


def make_command(agent, prompt, step="", pace="", can_change=True):
    """Return (the command, what it reads from its input). pace: how careful the team is with tokens. can_change: False for a session that only reads and answers."""
    program = shutil.which(AGENTS[agent]["program"])
    if program is None:
        raise ValueError(f"{AGENTS[agent]['name']} is not installed.")
    command = [program, *make_options(agent, get_choice(agent, find_kind(step), step, pace))]
    options = AGENTS[agent]["run_options" if can_change else "read_options"]
    if agent == "antigravity":  # it takes the prompt as an argument
        return [*command, "-p", prompt, *options], ""
    return [*command, *options], prompt


def read_result(output):
    """Return (new tokens, the last answer) from the JSON that all three agents print.

    Tokens that came from a cache aren't counted, because they cost very little.
    """
    tokens, answer = 0, ""
    for line in output.splitlines():
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        usage = data.get("usage") or {}
        cached = usage.get("cached_input_tokens", 0)  # Codex counts them as input. Claude Code and Antigravity count them apart
        tokens += usage.get("input_tokens", 0) - cached + usage.get("cache_creation_input_tokens", 0) + usage.get("output_tokens", 0)
        item = data.get("item") or {}
        answer = data.get("result") or data.get("response") or item.get("text") or answer
    return tokens, str(answer)


def find_reason(output):
    """Why a program ended without an answer, as short as it says it itself."""
    for line in reversed(output.splitlines()):
        with suppress(ValueError, TypeError, AttributeError):
            if error := json.loads(line).get("error"):
                return one_line(error if isinstance(error, str) else json.dumps(error), 300)
    return one_line(output[-300:])


def read_limits(output):
    """{window: {"used": 0.83, "resets": a time}} from what Claude Code says about the person's plan, or {}. The newest counts."""
    found = {}
    for line in output.splitlines():
        if '"rate_limit_event"' in line:
            try:
                info = json.loads(line)["rate_limit_info"]
                windows = info.get("unifiedWindows") or {info["rateLimitType"]: {"utilization": 1 if info["status"] == "rejected" else 0, "resetsAt": info["resetsAt"]}}
                found = {name: {"used": float(window["utilization"]), "resets": float(window["resetsAt"])} for name, window in windows.items()}
            except (KeyError, TypeError, ValueError, AttributeError):
                continue  # another version can say it in another way, and then we only try again later
    return found


def keep_limits(project, agent, limits):
    """Only on this laptop, because how much somebody has used is their own business."""
    if limits:
        write_file(limits_file(project), json.dumps({**load_limits(project), agent: limits}))


def limits_file(project):
    return Path(project) / ".allnighter" / "limits.json"


def load_limits(project):
    """{agent: {window: {"used", "resets"}}}, without the windows that have ended."""
    try:
        saved = json.loads(read_file(limits_file(project)) or "{}")
    except json.JSONDecodeError:
        return {}
    return {agent: left for agent, windows in saved.items() if (left := {name: window for name, window in windows.items() if window["resets"] > time.time()})}


def find_reset(project, agent, used=ALMOST):
    """When this agent can work again, if its plan is used up, or 0. A session that is cut off in the middle costs tokens and brings nothing."""
    return max((window["resets"] + 60 for window in load_limits(project).get(agent, {}).values() if window["used"] >= used), default=0)


def show_new_lines(project, output, steps=None):
    """Print what the agent did since the last look. The page shows what we print, and in the chat also each step with its details."""
    while line := output.readline():
        if not line.endswith(b"\n"):  # the agent is still writing it, so read it again next time
            output.seek(-len(line), os.SEEK_CUR)
            return
        if steps:
            steps.read(line)
        if said := describe_line(line):
            print("  " + one_line(said.replace(str(project) + os.sep, ""), 300), flush=True)


def forget_steps(project):
    with suppress(OSError):  # the page reads it right now
        find_steps_file(project, LIVE).unlink(missing_ok=True)


def watch_step(project, agent, step, name):
    """Where the page reads what the agent does in this step, live. None for an agent that doesn't say it."""
    forget_steps(project)  # of a step that was cut off
    delete_old(project)
    return StepsFile(project, LIVE, Conversation(project, f"{step}/{name}", STEP_LASTS)) if agent == "claude" else None


def run_agent(project, agent, skip, step="", name="", mine=False):
    """Let one agent do one step. mine: only the tasks with this person's name. Returns {"tokens", "answer", "failed", "out_of_usage"}."""
    skipped = f" --skip {','.join(sorted(skip))}" if skip else ""  # otherwise the agent would be sent back to that step
    end, last_call = (time.strftime("%H:%M", time.localtime(time.time() + get_time_limit(project) - early)) for early in (0, LAST_CALL))
    steps = watch_step(project, agent, step, name)
    goes_on = GO_ON if steps and steps.conversation.goes_on else ""
    prompt = PROMPT.format(end=end, last_call=last_call, command=allnighter_command(), agent=agent, skipped=skipped, mine=" --mine" if mine else "", name=name, clash=goes_on + (CLASH.format(files=", ".join(clashing)) if (clashing := list_clashing(project)) else ""))
    result = run_prompt(project, agent, prompt, step, stop_file(project).exists, steps)
    if steps:
        steps.close()
        forget_steps(project)  # otherwise its list would stand there while something else runs
        if not (result or {}).get("cut"):
            steps.conversation.forget()
    return result


def get_time_limit(project):
    """No step may eat the time that is kept for the video and the form."""
    brief = get(project, "brief")
    left = min(get_freeze_time(brief), get_last_call(brief)) - time.time() if brief else STEP_TIMEOUT
    return min(STEP_TIMEOUT, max(SILENT, left))


def run_prompt(project, agent, prompt, step, should_stop, steps=None, can_change=True):
    """One session without a person. Returns the same as run_agent. steps: where it writes what the agent does, for the page."""
    leads = step == "talk"  # the agent of the chat leads the project
    is_saving, conversation = name_pace(read_board(project)) == "saver", steps and steps.conversation
    command, text = make_command(agent, prompt, step, *(["saver"] if is_saving else []), **({} if can_change else {"can_change": False}))
    options = conversation.get_options() if conversation and agent == "claude" else []
    result = run_session(project, agent, [*command, *options], text, should_stop, steps, leads)
    if options and result["failed"] and not result["trouble"] and not result["tokens"] and not should_stop():  # it doesn't know this conversation any more
        conversation.forget()
        result = run_session(project, agent, command, text.replace(GO_ON, "").replace(SHORT, "", 1), should_stop, steps, leads)
    if result["trouble"] == "model" and (plain := drop_effort(agent, command)) != command and not should_stop():
        print(f"{AGENTS[agent]['name']} refused the effort that is chosen for it, so it works with its usual one now.", flush=True)
        result = run_session(project, agent, plain, text, should_stop, steps, leads)
    if result["trouble"] or not result["failed"]:  # one that was stopped says nothing about the agent
        note_trouble(project, agent, result["trouble"])
    return result


def drop_effort(agent, command):
    """The same command without its level of effort. The model that the person chose stays."""
    option = AGENTS[agent]["choose"]["effort"]
    start = next((place for place in range(len(command)) if command[place] == option[0] and re.fullmatch(re.escape(option[1]).replace(r"\{\}", r"\w+"), command[place + 1])), None)
    return command if start is None else command[:start] + command[start + 2:]


def run_session(project, agent, command, text, should_stop, steps, leads=False):
    # A file and not a pipe: a server that the agent leaves running would keep a pipe open, and we would wait for it all night.
    # It is opened twice, because the agent's place for writing and our place for reading would be the same otherwise.
    ours, slept, is_taken, next_look = list_own(project, agent), 0, False, time.time() + LOOK_FOR_OWNER
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, open(Path(folder, "output"), "wb") as file, open(Path(folder, "output"), "rb") as reader:
        process = subprocess.Popen(
            command, cwd=project, stdin=subprocess.PIPE, stdout=file, stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
            # Claude Code can refuse to start inside of Claude Code, and the lead agent is asked from there. What the lead starts doesn't lead.
            env={**{name: value for name, value in os.environ.items() if name not in ("CLAUDECODE", LEADS)}, "ALLNIGHTER_AGENT": agent, **({LEADS: "1"} if leads else {}), **AGENTS[agent].get("run_settings", {})},
        )
        try:
            process.stdin.write(text.encode("utf-8"))
            process.stdin.close()
        except OSError:
            pass  # it ended before it read anything, and its output says why
        began = last = sign = time.time()
        limit, quiet, read = get_time_limit(project), find_patience(agent), 0
        seen = read_actions(project, agent)[1] if agent == "antigravity" and not steps else None
        try:
            while process.poll() is None and last - began - slept < limit and last - sign < quiet and not should_stop():
                time.sleep(0.2)
                show_new_lines(project, reader, steps)
                gap, last = time.time() - last, time.time()
                if reader.tell() > read:
                    read, sign = reader.tell(), last
                    quiet = find_patience(agent, reader)
                if gap > SLEPT:  # the laptop slept, and the agent goes on now. That isn't its fault
                    slept, sign = slept + gap, sign + gap
                    fetch_everything(project)
                if gap > SLEPT or last > next_look:
                    next_look = last + LOOK_FOR_OWNER
                    if seen is not None:
                        seen = show_actions(project, agent, seen)
                    is_taken = any(is_lost(project, name) for name in ours)
                    if is_taken:
                        break
                    ours = list_own(project, agent) or ours  # it can give a task back that has to wait, and take another one
                    rows = read_rows(project)
                    claims = [rows[f"claim/{name}"] for name in ours if f"claim/{name}" in rows]
                    sign = max([sign, *(row["time"] for row in claims)])  # its hook renews them at work
                    is_over = agent == "claude" and not list_own(project, agent) and has_answered(reader)
                    quiet = LEFT_OVER if is_over else find_patience(agent, reader)
                    if read and last - sign < LOOK_FOR_OWNER:  # otherwise a teammate could take the step of an agent whose hook is off
                        for holder in {row["value"] for row in claims if row["value"]}:
                            renew(project, holder, RENEW_AFTER, WORK_LASTS)
        finally:  # also when the person presses Ctrl+C
            was_stopped = process.poll() is None
            if was_stopped:
                stop(process)
        show_new_lines(project, reader, steps)
        reader.seek(0)
        output = reader.read().decode("utf-8", errors="replace")
    with open(Path(project) / ".allnighter" / "run.log", "a", encoding="utf-8") as log:
        log.write(f"--- {time.strftime('%d %b %H:%M')} {agent}\n{output}\n")
    tokens, answer = read_result(output)
    keep_limits(project, agent, read_limits(output))
    if was_stopped and quiet == LEFT_OVER and not should_stop() and not is_taken:
        was_stopped = False  # its work was done
        failed = not answer
    else:
        failed = process.returncode != 0 or not answer
    if was_stopped:
        tokens = tokens or int(TIMEOUT_TOKENS * max(1, (last - began - slept) / SILENT))
        is_stuck = last - began - slept < limit
        answer = "It was stopped." if should_stop() else "A teammate took this over, so it stops here." if is_taken else f"It waited {quiet // 60} minutes for a command that didn't end, so it was stopped." if is_stuck and quiet == ONLY_WAITS else f"It did nothing for {quiet // 60} minutes, so it was stopped." if is_stuck else f"It didn't finish in {limit / 60:.0f} minutes."
    trouble = find_trouble(output) if failed and not was_stopped else ""
    return {
        "taken": is_taken, "tokens": tokens, "answer": answer or say_trouble(trouble, AGENTS[agent]["name"]) or find_reason(output), "failed": failed, "slept": slept,
        "trouble": trouble, "out_of_usage": trouble == "limit", "cut": bool(trouble or was_stopped and not is_taken and (should_stop() or not is_stuck)),  # it could go on later, see resume.py
    }


def has_answered(reader):
    """True if the newest line is Claude Code's last answer. It goes on by itself if a command in the background ends, and then newer lines follow."""
    place = reader.tell()
    reader.seek(0)
    lines = reader.read(place).splitlines()
    reader.seek(place)
    try:
        return bool(lines) and json.loads(lines[-1]).get("type") == "result"
    except (ValueError, AttributeError):
        return False


def find_patience(agent, reader=None):
    """How long an agent may give no sign of life."""
    if agent == "claude":
        return STUCK
    if reader:
        place = reader.tell()
        reader.seek(max(0, place - 300))
        only_waits = WAITS in reader.read(place)
        reader.seek(place)
        if only_waits:
            return ONLY_WAITS
    return SILENT


def show_actions(project, agent, after):
    """Antigravity prints nothing before its end, and looked as if it was stuck. Its hook tells what it does. Returns the newest event's id."""
    actions, last = read_actions(project, agent, after)
    for action in actions:
        print("  " + one_line(f"> {action['text']}" if action["kind"] == "command" else f"Edit {action['text']}".replace(str(project) + os.sep, ""), 300), flush=True)
    return last


def needs_a_person(project, step):
    return step == "choose" or step == "read" and not has_sources(project)


def go_on_with_own_idea(project, name, person):
    """The team decided for this idea long ago, so the night doesn't have to stop for it. A better one stays a suggestion."""
    choose_idea(project, name, person)
    council = get(project, "council", {})
    best = max(council, key=lambda idea: council[idea].get("total", 0), default=name)
    advice = f' The council prefers {best} ({council[best]["total"]:.0f} against {council.get(name, {}).get("total", 0):.0f} of 100). To change: allnighter choose "{best}" --change' if best != name else ""
    add_note(project, f"Nobody was there to choose, so the agents went on with the team's own idea, {name}.{advice}")
    print(f"I go on with your own idea, {name}.{advice}", flush=True)


def pick_agent(project, agents, resting, rounds_done, person):
    """The task's own agent if it can work now, or else the one that worked least."""
    ready = [agent for agent in agents if resting.get(agent, 0) <= time.time()]
    if not ready:
        return None
    tasks = list_open_tasks(read_board(project), person)
    if tasks and tasks[0].get("agent") in ready:
        return tasks[0]["agent"]
    return min(ready, key=lambda agent: rounds_done.get(agent, 0))


def pick_tester(project, agents, resting):
    """The one that wrote the least of the code, because authors try what they thought of. Each look gets another agent, if there are enough."""
    ready = [agent for agent in agents if resting.get(agent, 0) <= time.time()]
    did = [item["agent"] for item in (get(project, "test") or {}).get("looks", {}).values()]
    return min(sort_judges(project, ready), key=did.count, default=None)


NO_PROGRESS = ("claim/", "usage/", "note/", "memory/", "direction", "active/", "person/", "push/", "repairing", "talk/", "finding/", "goal", "named/", "good", "found/", "did/", "hosting", "question/")


def look(project):
    """Changes whenever our agent really changed the code or the plan. A note alone, such as "I can't do this", is no progress,
    and what teammates or our own researchers write meanwhile says nothing about our agent."""
    return get_code_version(project), max((row["time"] for key, row in read_rows(project).items() if row["person"] == ME and not key.startswith(NO_PROGRESS)), default=0)


def count_usage(project, person):
    """Everything that this person's agents used, also in the chat and for research."""
    return sum(tokens for key, tokens in list_values(read_board(project), "usage").items() if key.startswith(f"{person}/"))


def ask_agents(project, step, agents, resting):
    """Steps where Python asks an agent only a short question. Returns "" if it worked, or the problem."""
    ready = [agent for agent in sort_judges(project, agents) if resting.get(agent, 0) <= time.time()]
    if step in ("explore", "council", "rank"):  # several opinions are better than one
        try:
            if step == "explore":
                if explore(project, ready) is not None:  # otherwise it has said who still works on it, and that has to stay the last line
                    print(describe_longlist(read_board(project)))
            elif step == "council":
                print(describe_council(ask_council(project, ready)))
            else:
                print(describe_ranking(rank(project, ready)))
        except RuntimeError as error:  # nobody could answer, so a limit is reached or the internet is gone
            resting.update({agent: time.time() + (REST if OUT_OF_USAGE.search(str(error)) else SHORT_REST) for agent in ready})
            raise
        return ""
    problem = "No agent can work right now, because each one failed or reached its limit a moment ago."
    for agent in ready:
        try:
            print(describe_eyes(*look_with_fresh_eyes(project, agent)))
            return ""
        except RuntimeError as error:
            print(error, flush=True)
            problem = str(error)
            resting[agent] = time.time() + (REST if OUT_OF_USAGE.search(str(error)) else SHORT_REST)
    return problem


def can_answer(agent):
    """One tiny question. If the agent answers it, the internet, the sign-in and the limit are fine."""
    from allnighter.agent_model import ask_agent

    try:
        return bool(ask_agent(agent, "Answer with the word OK.", timeout=60))
    except (RuntimeError, ValueError):
        return False


def set_aside(project, task_id, answer):
    """An agent tried this task twice. A person must look at it, and the others go on."""
    task = get(project, f"task/{task_id}")
    put(project, f"task/{task_id}", {**task, "by_hand": True, "given_up": time.time(), "notes": f"{task.get('notes', '')} Several tries didn't finish it. The last one said: {one_line(answer)}".strip()})
    print(f"I leave this task to you, because two tries didn't finish it: {task['title']}")


def give_up_fixing(project):
    for key, problems in (("check", "problems"), ("final", "repairable")):
        result = get(project, key)
        if result:
            put(project, key, {**result, "tries": {name_problem(problem): max(TRIES.values()) for problem in result.get(problems, [])}})


def join_team_work(project, person):
    """Get the finished work of teammates into our code. Otherwise three laptops can end with three projects that only work alone."""
    if any(not has_arrived for _, _, has_arrived in find_missing_work(project, read_board(project), person)):
        try:
            git(project, "fetch", "--quiet", "origin")
        except ValueError as error:
            print(f"The work of teammates couldn't be fetched: {one_line(str(error))}", flush=True)
    if is_in_the_middle(project):
        return  # somebody solves a merge right now, and "merge --abort" would throw that away
    for friend, task, has_arrived in find_missing_work(project, read_board(project), person):
        if not has_arrived:
            continue
        if run_git(project, "merge", "--no-edit", task["commit"]) is None:
            run_git(project, "merge", "--abort")
            print(f"{friend}'s work \"{one_line(task['title'], 80)}\" changes the same lines as ours, or a file with changes that aren't committed here, so I left it out. An agent hears about it in its next step.", flush=True)
        else:
            Path(project, ".allnighter", "untested_join").touch()  # push.py tests it before it reaches the others
            print(f"Joined {friend}'s finished work: {one_line(task['title'], 80)}", flush=True)


def stop_running(project):
    """Ask the run in this folder to end. It also ends the agent that is working for it."""
    try:
        with only_one(project):
            return "Nothing is running in this folder."
    except ValueError:
        stop_file(project).touch()
        return "The run ends in a few seconds."


def pause(project, seconds):
    """Wait, but hear it when somebody presses Stop."""
    wake = time.time() + seconds
    while time.time() < wake and not stop_file(project).exists():
        time.sleep(min(5, max(0, wake - time.time())))


@contextmanager
def scouting(project, night):
    """Another agent looks into things on the web while the first one builds. It ends together with the run."""
    if not night.goal:
        yield
        return
    is_over = threading.Event()

    def scout():
        log = Path(project) / ".allnighter" / "scout.log"
        while not is_over.wait(LOOK_AGAIN / 3):
            free = [agent for agent in night.builders if (agent != night.working or len(night.builders) == 1) and night.resting.get(agent, 0) <= time.time()]
            try:
                board = read_board(project)
                if not free or is_target_reached(board) or is_exhausted(board) or not find_angles(board, read_rows(project)):
                    continue
                known = set(list_values(board, "finding"))
                with open(log, "w", encoding="utf-8") as file:
                    process = subprocess.Popen(
                        [sys.executable, "-P", "-m", "allnighter.cli", "research", "--next", "--agents", ",".join(free)], cwd=project,
                        stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONIOENCODING": "utf-8"}, start_new_session=os.name != "nt",
                    )
                    while process.poll() is None:
                        if is_over.wait(1):
                            stop(process)
                if process.returncode and not is_over.is_set():
                    said = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
                    print(f"  The research beside it didn't work: {one_line(said[-1] if said else '', 300)}", flush=True)
                    is_over.wait(SHORT_REST)
                for finding_id, finding in list_values(read_board(project), "finding").items():
                    if finding_id not in known and finding["person"] == night.person and finding["agent"]:
                        print(f"  Found out beside it: {finding['summary']}", flush=True)
            except Exception as error:  # research is a help. Whatever goes wrong with it, such as a busy database, must not end it for the night
                print(f"  The research beside it stopped: {error}", flush=True)
                is_over.wait(SHORT_REST)

    thread, started = threading.Thread(target=scout, daemon=True), time.time()
    thread.start()
    try:
        yield
    finally:
        is_over.set()
        thread.join(30)
        for agent in night.builders:  # if it was in the middle of something, a teammate may look into that now
            release(project, f"{night.person}/{agent}+scout")
        say_stopped(project, night.person, started, lambda who: "+scout" in who)


def run(project, agents, person, rounds, hours, max_tokens, goal=0, skip=(), auto=False, mine=False):
    """Returns why it stopped. Whatever fails on the way, it should still reach the video and the submission.

    goal: when the team pressed "Go for first place". Then the run goes on until we lead.
    auto: the switch Autopilot started it. Then it ends when there is nothing to do, because pilot.py starts it again.
    mine: only the tasks with this person's name.
    """
    builders = [agent for agent in agents if can_edit(project, get_saved_role(project, agent))]
    if not builders:
        raise ValueError("Every step writes files, but none of these agents may edit. Give one a role that can: allnighter on --role claude=builder")
    night = SimpleNamespace(
        builders=builders, person=person, rounds=rounds, give_up=time.time() + hours * 3600, hours=hours, max_tokens=max_tokens, used=0, number=0,
        crashes=0, waiting_for="", last_step="", same_check=0, resting={}, failures={}, rounds_done={}, tries={}, idle={}, skip={*skip}, left_out={*skip},
        goal=goal, again=False, quick={}, working="", watched=0, before=count_usage(project, person), auto=auto, mine=mine,
    )
    if "claude" in builders and os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is set on this laptop, so Claude Code charges that key and not your plan. If you don't want that, remove it and start again.", flush=True)
    free = measure_disk(project)
    if free < LOW_DISK:
        print(f"Only {free:.1f} GB are free on this disk. Builds, videos and the database can fail in the night, so make room now.", flush=True)
    with only_one(project), keep_awake(), scouting(project, night):
        while night.number < rounds:
            started = time.time()
            try:
                with saver(project):  # whatever an agent starts pays for each answer only once
                    reason = do_round(project, night)
            except Exception as error:  # a locked file or a browser that hangs must not end the night
                night.crashes += 1
                if rounds == 1 or time.time() > night.give_up:
                    raise
                print(f"Something went wrong, so I try again soon: {type(error).__name__}: {one_line(error)}", flush=True)
                if night.crashes % 3 == 0 and night.last_step in SKIPPABLE:
                    night.skip.add(night.last_step)
                    print(f"I go on without the step '{night.last_step}' for now.", flush=True)
                pause(project, min(REST, night.crashes * LOOK_AGAIN))
                continue
            finally:
                for agent in builders:  # nobody may wait for a step that has ended
                    release(project, f"{person}/{agent}", started)
            night.crashes = 0
            if reason:
                return reason
            share_board(project)
    return f"All {rounds} rounds are done. Run it again to go on." if rounds > 1 else ""  # the agent's own words are the last line


def do_round(project, night):
    """Do one step. Returns why the night is over, or "" to go on."""
    if night.auto and not read_settings(project)["autopilot"].get("on"):
        return "Autopilot was turned off, so it ends after this step."
    if night.auto and read_settings(project)["autopilot"].get("gives_way"):
        return "What you lined up comes first. Autopilot goes on after it."
    if night.auto:  # it runs for a day, and the person can turn an agent on or off meanwhile
        night.builders = [agent for agent in list_agents(project) if can_edit(project, get_saved_role(project, agent))] or night.builders
    if measure_disk(project) < NO_DISK:
        if night.rounds == 1:
            return "The disk of this laptop is full. Make room, then start it again."
        if night.waiting_for != "disk":
            print("The disk of this laptop is full, so I wait until there is room again.", flush=True)
            night.waiting_for = "disk"
        pause(project, LOOK_AGAIN)
        return ""
    board, skip = read_board(project), set(night.skip)
    if night.mine:
        step, owner = choose_own_step(board, get_code_version(project), night.person), ""
    else:
        step, owner = choose_free_step(board, read_rows(project), get_code_version(project), night.person, skip)
    is_climbing = bool(night.goal) and "brief" in board and get_phase(board["brief"]) == "build"
    if step == "done" and not owner and not is_climbing:
        if (missing := sorted(night.skip - night.left_out)) and not night.again and night.rounds > 1:
            night.again, night.skip = True, {*night.left_out}  # what failed may have been the internet
            night.idle.clear()
            night.tries.clear()
            return ""
        if missing:
            return f"What could be done is done, but it isn't ready. These steps didn't work: {', '.join(missing)}. The reasons stand above. Start them again on the page, or check yourself that you can submit without them."
        return "All tasks with your name are done." if night.mine else "Everything is ready. Check the submission yourself, then submit it."
    if step == "over":
        return "The deadline has passed."
    if step == "early":
        begin = get_begin(board["brief"])
        if night.rounds == 1 or night.auto or begin > night.give_up:
            return f"The hackathon begins on {format_date(begin)}, and code from before that can disqualify you. The plan is ready. If the rules allow it: allnighter early"
        if night.waiting_for != "early":
            print(f"The plan is ready. I begin to build on {format_date(begin)}, when the hackathon starts.", flush=True)
            night.waiting_for = "early"
        pause(project, min(LOOK_AGAIN, max(1, begin - time.time())))
        return ""
    if night.goal and not board.get("goal"):
        return "Somebody stopped this for the whole team."
    if step == "choose" and night.rounds > 1 and (own := get(project, "ours")) and own["name"] not in find_unchecked(board):
        go_on_with_own_idea(project, own["name"], night.person)
        return ""
    if needs_a_person(project, step) and (step != "choose" or night.rounds == 1 or night.auto):
        return NEEDS_A_PERSON[step]
    if stop_file(project).exists():
        return "Stopped, because you asked for it."
    night.used = count_usage(project, night.person) - night.before
    if night.used >= night.max_tokens:
        return f"The token limit is reached: {night.used:,} of {night.max_tokens:,}."
    is_enough = time.time() > night.give_up or night.used >= FOR_THE_END * night.max_tokens
    ending = bool(night.goal) and has_plan(board) and needs_ending(board, skip)
    goes_on_tomorrow = night.auto and find_midnight(days=1) < get_last_call(board["brief"]) if ending else False  # with a new limit
    if ending and is_enough and not goes_on_tomorrow and 0 < get_last_call(board["brief"]) - time.time() < ONE_NIGHT:
        if night.waiting_for != "the end":
            print(f"Your limit is nearly reached. I keep the rest for the video and the form, and go on at {format_date(get_last_call(board['brief']))}. Waiting costs nothing. Press Stop if you want to do them yourself.", flush=True)
            night.waiting_for = "the end"
        pause(project, LOOK_AGAIN)
        fetch_everything(project)
        return ""
    if time.time() > night.give_up and not (ending and is_last_call(board)):
        return f"{night.hours} hours are over."
    if step == "choose":
        if night.waiting_for != "choose":
            print(NEEDS_A_PERSON["choose"] + ". I wait, and go on by myself then.", flush=True)
            night.waiting_for = "choose"
        if find_unchecked(board) and "council" not in night.left_out:  # nobody may choose before the council, so try it again
            night.skip.discard("council")
            night.tries.clear()
        pause(project, LOOK_AGAIN)
        fetch_everything(project)
        return ""
    if owner:
        return wait_for(project, night, step, owner)
    if step == "done":
        return watch(project, night, board)

    night.same_check = night.same_check + 1 if step in ("check", "final") and step == night.last_step else 0
    night.last_step = step
    if night.same_check == 2:
        return f"The step '{step}' changes files of the project each time, so its result is always outdated. Add what your build writes to .gitignore."
    scan_if_old(project)
    if look_if_old(project):
        print("The organisers changed their page, so an agent reads it again.", flush=True)
        return ""
    if step in ("build", "fix", "improve", "check", "final", "test", "rank"):  # what teammates finished belongs to it, and the longer we wait, the more clashes
        join_team_work(project, night.person)
        if step not in ("check", "final") and (said := update_online(project, night.person)):  # a version that passed on a teammate's laptop
            print(said, flush=True)
    if step in ("check", "final"):
        night.number += 1
        print(f"\nRound {night.number}: {step}", flush=True)
        say_active(project, night.person, "allnighter", "Builds the project, runs its tests and tries the demo")
        try:
            print(describe_checks(run_checks(project)) if step == "check" else describe_final(run_final_check(project)))
            if said := update_online(project, night.person):
                print(said, flush=True)
        finally:
            say_done(project, night.person, "allnighter")
        return ""
    if step == "evidence" and is_settled(project):
        return ""
    for agent in night.builders:
        if (reset := find_reset(project, agent)) > max(time.time(), night.resting.get(agent, 0)):
            night.resting[agent] = reset
            print(f"{AGENTS[agent]['name']} has nearly used up its plan's limit, so it goes on at {time.strftime('%H:%M', time.localtime(reset))}.", flush=True)
    workers = [agent for agent in night.builders if step != "hunt" or not AGENTS[agent].get("without_github")]
    if step in TESTERS:
        agent = pick_tester(project, workers, night.resting)
    else:
        agent = pick_agent(project, workers, night.resting, night.rounds_done, night.person)
    if agent is None and step == "hunt":
        return scan_alone(project, night)
    if agent is None:
        wake = min(night.resting[agent] for agent in night.builders)
        if wake > night.give_up:
            return "Every agent has reached its usage limit, or fails. See .allnighter/run.log"
        print(f"No agent can work right now. Trying again at {time.strftime('%H:%M', time.localtime(wake))}.", flush=True)
        pause(project, wake - time.time())
        return ""

    started = time.time()
    step, task, owner = take_next(project, night.person, agent, skip=skip, **({"mine": True} if night.mine else {}))
    if owner:
        return wait_for(project, night, step, owner)
    if step in ("over", "done", "check", "final"):  # the lock brought news, and the next round begins with them
        pause(project, 1)
        return ""
    night.waiting_for = ""
    night.number += 1
    print(f"\nRound {night.number}: {step}", flush=True)
    by_python = step in ("explore", "council", "eyes", "rank")
    say_active(project, night.person, agent, name_step(step, task))
    share_board(project)
    night.working = agent
    try:
        if by_python:
            ask_for_step(project, night, step)
            return ""
        return let_agent_work(project, night, step, agent, started, name_step(step, task), task["id"] if task else "")
    finally:
        night.working = ""
        say_done(project, night.person, agent)


def scan_alone(project, night):
    """No agent that can use GitHub is free. Python's own scan finds many rivals too, and the night goes on."""
    if night.rounds == 1:
        raise ValueError("Claude Code or Antigravity must lead this search, and neither can work right now. Codex works in a sandbox without your GitHub sign-in. Without an agent you always can: allnighter scan")
    print("No agent can lead the search for rivals right now, so I scan without one.", flush=True)
    night.skip.add("hunt")
    scan(project)
    return ""


def needs_ending(board, skip):
    """Without video and form there is nothing to hand in, whatever limit is reached."""
    return "video" not in skip and is_missing(board, "video") or is_missing(board, "submission") or "final" not in board


def wait_for(project, night, step, owner):
    """A teammate's agent is doing the only thing there is to do. A session of ours would only find that out."""
    if night.rounds == 1 or night.auto:
        return f"{owner} is already doing the step '{step}'. There is nothing else to do right now."
    if night.waiting_for != owner:
        print(f"{owner} is doing the step '{step}', so I wait.", flush=True)
        night.waiting_for = owner
    pause(project, LOOK_AGAIN)
    fetch_everything(project)
    return ""


def watch(project, night, board):
    """On the way to first place there is nothing to build right now. That costs no tokens, and rivals go on."""
    if night.rounds == 1:
        return "There is nothing to do right now."
    if night.auto:
        return "Nothing is worth building right now. Autopilot looks again when something changes."
    if not night.watched:
        print("We lead in our own estimate. I look again when rivals change." if is_target_reached(board) else
              "New ideas didn't raise our score for a while, so I only watch the rivals now. A person should look at the user and the main path." if is_exhausted(board) else
              "Nothing is worth building right now. I go on when there is something new to go by.", flush=True)
    night.watched += 1
    if night.watched * LOOK_AGAIN >= REST:  # what didn't work an hour ago can work now
        night.watched = 0
        night.skip.clear()
        night.idle.clear()
    pause(project, LOOK_AGAIN)
    fetch_everything(project)
    return ""


def describe_result(project, step):
    board = read_board(project)
    return describe_ranking(board["ranking"], criteria=board["brief"]["criteria"], has_video=bool(board.get("video"))) if step == "rank" and "ranking" in board else describe_council(board["council"]) if step == "council" and board.get("council") else ""


def ask_for_step(project, night, step):
    try:
        problem = ask_agents(project, step, night.builders, night.resting)
    except (RuntimeError, ValueError) as error:
        print(error)
        problem = str(error)
    book_spent(project, night.person)
    if problem and night.rounds == 1:  # a person started this one step, and waits for its result
        raise ValueError(problem)
    if OUT_OF_USAGE.search(problem):
        return  # that says nothing about the step, so it's no try
    if not problem:
        check_step(project, night, step, describe_result(project, step))
    night.tries[step] = night.tries.get(step, 0) + 1 if problem else 0
    if night.tries[step] == 2:
        print(f"I go on without the step '{step}'.")
        night.skip.add(step)


def judge_session(result, has_changed):
    """In one word, for the page Activity. "nothing" is what we want to see less of: tokens without a result."""
    if result.get("out_of_usage"):
        return "limit"
    if result.get("failed"):
        return "stopped" if result["answer"] == "It was stopped." else "failed"
    return "done" if has_changed else "nothing"


def check_step(project, night, step, result):
    """The lead looks at it before others build on it."""
    if result and night.rounds != 1:  # a person who starts one step looks at it themselves
        check_result(project, step, result, stop_file(project).exists)
        share_board(project)


def let_agent_work(project, night, step, agent, started, name, own_task=""):
    """own_task: the task that it was sent for. It can take more small ones along, and those are no try if it didn't reach them."""
    look_at_result = (lambda: get(project, RESULT_OF[step])) if step in RESULT_OF else (lambda: look(project))
    before = look_at_result()
    result = run_agent(project, agent, night.skip, step, name, *([True] if night.mine else []))
    held = release(project, f"{night.person}/{agent}", started)  # finished or not, someone else may go on now
    minutes = (time.time() - started - result.get("slept", 0)) / 60
    add_usage(project, night.person, agent, result["tokens"])
    note_session(project, step, agent, result["tokens"], minutes, name, result["answer"], judge_session(result, look_at_result() != before))
    night.rounds_done[agent] = night.rounds_done.get(agent, 0) + 1
    print(f"{AGENTS[agent]['name']}, {minutes:.1f} minutes, {result['tokens']:,} new tokens: {one_line(result['answer'], 300)}", flush=True)

    # Also after an agent that failed at the end, because it commits only what it has tested.
    if not stop_file(project).exists() and (said := push_work(project, night.person)):
        print(said, flush=True)

    if result.get("failed") and night.rounds == 1:
        raise ValueError(f"{AGENTS[agent]['name']} didn't finish: {one_line(result['answer'], 300)}")
    if result.get("taken"):
        return ""
    # The internet is gone, nobody is signed in, or a limit is reached. That says nothing about the step, so it's no try.
    night.failures[agent] = night.failures.get(agent, 0) + 1 if result.get("failed") else 0
    if result["out_of_usage"] or result.get("failed"):
        night.resting[agent] = find_reset(project, agent, 0.9) or time.time() + REST if result["out_of_usage"] else time.time() + min(REST, night.failures[agent] * SHORT_REST)
        if result["out_of_usage"] or minutes < LONG_TRY:
            for task_id in [own_task] if own_task in held and step == "build" and not result.get("trouble") and not result["out_of_usage"] else ():
                night.quick[task_id] = night.quick.get(task_id, 0) + 1
                if night.quick[task_id] >= 3 and can_answer(agent):  # so the task is what it can't do, and not the internet
                    set_aside(project, task_id, result["answer"])
                    night.resting.clear()
            return ""

    if night.rounds == 1 and look_at_result() == before:  # a person started this one step, and "Finished" would be a lie
        raise ValueError(f"{AGENTS[agent]['name']} ended, but saved nothing, so this step is still open. It said: {one_line(result['answer'], 300)}")
    if step == "improve":
        put(project, "improved", time.time())
    check_step(project, night, step, result["answer"] if step != "build" else describe_unseen(project, night.person, started)) if not result.get("failed") and look_at_result() != before else None
    tasks = read_tasks(read_board(project))
    for task_id in [task_id for task_id in held if own_task in ("", task_id)]:
        if step == "build" and task_id in tasks and tasks[task_id]["status"] == "open":
            night.tries[task_id] = night.tries.get(task_id, 0) + (1 if look_at_result() == before else 0.4)  # five sessions that bring something, or two that bring nothing
            if night.tries[task_id] >= 2:
                set_aside(project, task_id, result["answer"])
                night.idle[step] = 0
    night.idle[step] = night.idle.get(step, 0) + 1 if look_at_result() == before else 0
    if not night.idle[step]:
        if step != "build":  # a finished task says it itself
            put(project, f"did/{night.person}/{step}", {"agent": agent, "said": one_line(result["answer"], 160)})
        return ""
    if any(night.resting.get(other, 0) <= time.time() for other in night.builders if other != agent):
        night.resting[agent] = max(night.resting.get(agent, 0), time.time() + SHORT_REST)  # another agent may know how
    if night.idle[step] < max(2, len(night.builders)):
        return ""
    if step == "fix":
        give_up_fixing(project)
    elif step in SKIPPABLE:
        night.skip.add(step)
    else:
        return "Several tries in a row changed nothing, so I stopped before wasting more tokens. See .allnighter/run.log"
    print(f"Several tries of the step '{step}' changed nothing, so I go on without it.")
    night.idle[step] = 0
    return ""
