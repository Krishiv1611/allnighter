"""`allnighter run`: do the next steps one after another, with whichever agent still has usage left.

Each step is a new, short session, because a long one sends its whole history again
with every action. Python builds, tests, counts and asks for scores itself. After that, an
agent goes further: testers after the check, a jury at the end.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from allnighter.agents import AGENTS, describe_line
from allnighter.board import get, put, read_board, read_rows, release
from allnighter.checks import describe_checks, run_checks
from allnighter.code_version import get_code_version, run_git
from allnighter.council import ask_council, describe_council
from allnighter.credits import saver
from allnighter.evidence_plan import is_settled
from allnighter.explore import describe_longlist, explore
from allnighter.final_check import describe_final, run_final_check
from allnighter.fresh_eyes import describe_eyes, look_with_fresh_eyes
from allnighter.git_tools import hold_lock, keep_awake, stop
from allnighter.find_rivals import scan, scan_if_old
from allnighter.hack_commands import find_missing_work
from allnighter.hackathon import NOT_BLOCKING, SKIPPABLE, TRIES, add_note, choose_idea, choose_step, find_holder, list_open_tasks, name_problem, one_line, read_tasks, take_next
from allnighter.judge import describe_ranking, rank, sort_judges
from allnighter.models import get_choice, make_options
from allnighter.push import push_work
from allnighter.roles import can_edit
from allnighter.settings import get_saved_role
from allnighter.sources import has_sources
from allnighter.tasks import NAMES_STEP, RUN_PROMPT, name_step
from allnighter.team_notes import allnighter_command
from allnighter.team_sync import fetch_everything, read_team, start_saving

STEP_TIMEOUT = 45 * 60  # seconds
THINK_HARD = ("idea", "plan", "evidence", "test", "improve", "jury")  # steps that get more effort: what they miss, nobody finds later
TESTERS = ("test", "jury")  # steps for an agent that didn't write the code
RESULT_OF = {"test": "test", "jury": "jury", "evidence": "proof_plan"}  # these end only with a save. Changed code alone would start them again for ever
REST = 30 * 60  # seconds before we try an agent again that reached its limit
SHORT_REST = 5 * 60  # the same after an error, and longer each time it fails again
LONG_TRY = 10  # minutes. An agent that worked this long and failed did try the task
TIMEOUT_TOKENS = 100_000  # shortcut: a guess, because a stopped agent doesn't say what it used. Read its transcript if limits matter more
LOOK_AGAIN = 60  # seconds before we look again whether a teammate has finished
MAX_CRASHES = 10  # errors of our own in one night
OUT_OF_USAGE = re.compile(
    r"(usage|session|weekly|rate).?limit|hit your .{0,20}limit|limit reached|out of .{0,20}usage|quota|credit balance|too many requests"
    r"|resource.?exhausted|(error|status)\W{1,5}429", re.IGNORECASE)
NEEDS_A_PERSON = {
    "read": "Give me the hackathon's page first: allnighter read <link>",
    "choose": "Choosing the idea is your decision. Compare them with: allnighter open. Then choose one there, or with: allnighter choose \"<name>\"",
}
PROMPT = (
    RUN_PROMPT + ": {command} next {agent}{skipped}\n"
    "Nobody is watching, so don't ask questions. Change files only in this folder. Never use git push: Allnighter pushes your commits after this step. Never publish or post anything. Finish with one sentence about the result.\n"
    + NAMES_STEP + "{name}"
)


def share_board(project):
    if read_team(project):
        start_saving(project)


def stop_file(project):
    return Path(project) / ".allnighter" / "run.stop"


@contextmanager
def only_one(project):
    """Two runs in one folder would work against each other."""
    with hold_lock(Path(project) / ".allnighter" / "run.lock", "Allnighter is already working in this folder. To stop that: allnighter run --stop"):
        stop_file(project).unlink(missing_ok=True)
        yield


def make_command(agent, prompt, step=""):
    """Return (the command, what it reads from its input)."""
    program = shutil.which(AGENTS[agent]["program"])
    if program is None:
        raise ValueError(f"{AGENTS[agent]['name']} is not installed.")
    command = [program, *make_options(agent, get_choice(agent, "think" if step in THINK_HARD else "work"))]
    if agent == "antigravity":  # it takes the prompt as an argument
        return [*command, "-p", prompt, *AGENTS[agent]["run_options"]], ""
    return [*command, *AGENTS[agent]["run_options"]], prompt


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


def show_new_lines(project, output):
    """Print what the agent did since the last look. The page shows what we print."""
    while line := output.readline():
        if not line.endswith(b"\n"):  # the agent is still writing it, so read it again next time
            output.seek(-len(line), os.SEEK_CUR)
            return
        if said := describe_line(line):
            print("  " + one_line(said.replace(str(project) + os.sep, ""), 300), flush=True)


def run_agent(project, agent, skip, step="", name=""):
    """Let one agent do one step. Returns {"tokens", "answer", "failed", "out_of_usage"}."""
    skipped = f" --skip {','.join(sorted(skip))}" if skip else ""  # otherwise the agent would be sent back to that step
    return run_prompt(project, agent, PROMPT.format(command=allnighter_command(), agent=agent, skipped=skipped, name=name), step, stop_file(project).exists)


def run_prompt(project, agent, prompt, step, should_stop):
    """One session without a person. Returns the same as run_agent."""
    command, text = make_command(agent, prompt, step)
    # A file and not a pipe: a server that the agent leaves running would keep a pipe open, and we would wait for it all night.
    # It is opened twice, because the agent's place for writing and our place for reading would be the same otherwise.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, open(Path(folder, "output"), "wb") as file, open(Path(folder, "output"), "rb") as reader:
        process = subprocess.Popen(
            command, cwd=project, stdin=subprocess.PIPE, stdout=file, stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
            env={**os.environ, **AGENTS[agent].get("run_settings", {})},
        )
        try:
            process.stdin.write(text.encode("utf-8"))
            process.stdin.close()
        except OSError:
            pass  # it ended before it read anything, and its output says why
        late = time.time() + STEP_TIMEOUT
        try:
            while process.poll() is None and time.time() < late and not should_stop():
                time.sleep(0.2)
                show_new_lines(project, reader)
        finally:  # also when the person presses Ctrl+C
            was_stopped = process.poll() is None
            if was_stopped:
                stop(process)
        show_new_lines(project, reader)
        reader.seek(0)
        output = reader.read().decode("utf-8", errors="replace")
    with open(Path(project) / ".allnighter" / "run.log", "a", encoding="utf-8") as log:
        log.write(f"--- {time.strftime('%d %b %H:%M')} {agent}\n{output}\n")
    tokens, answer = read_result(output)
    failed = process.returncode != 0 or not answer
    if was_stopped:
        tokens = tokens or TIMEOUT_TOKENS
        answer = "It was stopped." if should_stop() else f"It didn't finish in {STEP_TIMEOUT // 60} minutes."
    return {"tokens": tokens, "answer": answer or one_line(output[-300:]), "failed": failed, "out_of_usage": failed and bool(OUT_OF_USAGE.search(output[-2000:]))}  # the end says why. Before it stands what the agent read and tested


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


def look(project):
    """Changes whenever the code or the board really changed. A note alone, such as "I can't do this", is no progress."""
    return get_code_version(project), max((row["time"] for key, row in read_rows(project).items() if not key.startswith(("claim/", "usage/", "note/", "active/", "person/", "push/", "repairing", "talk/"))), default=0)


def add_usage(project, person, agent, tokens):
    key = f"usage/{person}/{agent}"
    put(project, key, get(project, key, 0) + tokens)


def ask_agents(project, step, agents, resting):
    """Steps where Python asks an agent only a short question. Returns "" if it worked, or the problem."""
    ready = [agent for agent in sort_judges(project, agents) if resting.get(agent, 0) <= time.time()]
    if step in ("explore", "council", "rank"):  # several opinions are better than one
        try:
            if step == "explore":
                explore(project, ready)
                print(describe_longlist(read_board(project)))
            elif step == "council":
                print(describe_council(ask_council(project, ready)))
            else:
                print(describe_ranking(rank(project, ready)))
        except RuntimeError:  # nobody could answer, so the internet may be gone
            resting.update({agent: time.time() + SHORT_REST for agent in ready})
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


def set_aside(project, task_id, answer):
    """An agent tried this task twice. A person must look at it, and the others go on."""
    task = get(project, f"task/{task_id}")
    put(project, f"task/{task_id}", {**task, "by_hand": True, "notes": f"Two tries didn't finish it. The last one said: {one_line(answer)}"})
    print(f"I leave this task to you, because two tries didn't finish it: {task['title']}")


def give_up_fixing(project):
    for key, problems in (("check", "problems"), ("final", "repairable")):
        result = get(project, key)
        if result:
            put(project, key, {**result, "tries": {name_problem(problem): max(TRIES.values()) for problem in result.get(problems, [])}})


def join_team_work(project, person):
    """Get the finished work of teammates into our code. Otherwise three laptops can end with three projects that only work alone."""
    if run_git(project, "status", "--porcelain", "--untracked-files=no"):
        return  # somebody is in the middle of something
    for friend, task, has_arrived in find_missing_work(project, read_board(project), person):
        if not has_arrived:
            continue
        if run_git(project, "merge", "--no-edit", task["commit"]) is None:
            run_git(project, "merge", "--abort")
            print(f"{friend}'s work \"{one_line(task['title'], 80)}\" and ours changed the same lines, so I left it out. An agent hears about it in its next step.", flush=True)
        else:
            print(f"Joined {friend}'s finished work: {one_line(task['title'], 80)}", flush=True)


def stop_running(project):
    """Ask the run in this folder to end. It also ends the agent that is working for it."""
    try:
        with only_one(project):
            return "Nothing is running in this folder."
    except ValueError:
        stop_file(project).touch()
        return "The run ends in a few seconds."


def run(project, agents, person, rounds, hours, max_tokens):
    """Returns why it stopped. Whatever fails on the way, it should still reach the video and the submission."""
    builders = [agent for agent in agents if can_edit(project, get_saved_role(project, agent))]
    if not builders:
        raise ValueError("Every step writes files, but none of these agents may edit. Give one a role that can: allnighter on --role claude=builder")
    night = SimpleNamespace(
        builders=builders, person=person, rounds=rounds, give_up=time.time() + hours * 3600, hours=hours, max_tokens=max_tokens, used=0, number=0,
        crashes=0, waiting_for="", last_step="", same_check=0, resting={}, failures={}, rounds_done={}, tries={}, idle={}, skip=set(),
    )
    free = shutil.disk_usage(project).free / 1024 ** 3
    if free < 5:
        print(f"Only {free:.1f} GB are free on this disk. Builds, videos and the database can fail in the night, so make room now.", flush=True)
    with only_one(project), keep_awake():
        while night.number < rounds:
            started = time.time()
            try:
                with saver(project):  # whatever an agent starts pays for each answer only once
                    reason = do_round(project, night)
            except Exception as error:  # a locked file or a browser that hangs must not end the night
                night.crashes += 1
                if rounds == 1 or night.crashes == MAX_CRASHES:
                    raise
                print(f"Something went wrong, so I try again in a minute: {type(error).__name__}: {one_line(error)}", flush=True)
                time.sleep(LOOK_AGAIN)
                continue
            finally:
                for agent in builders:  # nobody may wait for a step that has ended
                    release(project, f"{person}/{agent}", started)
            if reason:
                return reason
            share_board(project)
    return f"All {rounds} rounds are done. Run it again to go on." if rounds > 1 else ""  # the agent's own words are the last line


def do_round(project, night):
    """Do one step. Returns why the night is over, or "" to go on."""
    rows, skip = read_rows(project), set(night.skip)
    busy = {name: find_holder(rows, name) for name in NOT_BLOCKING if find_holder(rows, name)}  # one agent is enough for these
    step = choose_step(read_board(project), get_code_version(project), skip | {*busy})
    if step == "done" and not busy:
        return "Everything is ready. Check the submission yourself, then submit it."
    if step == "over":
        return "The deadline has passed."
    if step == "choose" and night.rounds > 1 and (own := get(project, "ours")):
        go_on_with_own_idea(project, own["name"], night.person)
        return ""
    if needs_a_person(project, step):
        return NEEDS_A_PERSON[step]
    if stop_file(project).exists():
        return "Stopped, because you asked for it."
    if time.time() > night.give_up:
        return f"{night.hours} hours are over."
    if night.used >= night.max_tokens:
        return f"The token limit is reached: {night.used:,} of {night.max_tokens:,}."
    if step == "done":
        return wait_for(project, night, *next(iter(busy.items())))

    night.same_check = night.same_check + 1 if step in ("check", "final") and step == night.last_step else 0
    night.last_step = step
    if night.same_check == 2:
        return f"The step '{step}' changes files of the project each time, so its result is always outdated. Add what your build writes to .gitignore."
    scan_if_old(project)
    if step in ("check", "final"):
        night.number += 1
        print(f"\nRound {night.number}: {step}", flush=True)
        join_team_work(project, night.person)
        print(describe_checks(run_checks(project)) if step == "check" else describe_final(run_final_check(project)))
        return ""
    if step == "evidence" and is_settled(project):
        return ""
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
        while time.time() < wake and not stop_file(project).exists():
            time.sleep(min(5, max(0, wake - time.time())))
        return ""

    started = time.time()
    step, task, owner = take_next(project, night.person, agent, skip=skip | {*busy})
    if owner:
        return wait_for(project, night, step, owner)
    night.waiting_for = ""
    night.number += 1
    print(f"\nRound {night.number}: {step}", flush=True)
    if step in ("explore", "council", "eyes", "rank"):
        ask_for_step(project, night, step)
        return ""
    return let_agent_work(project, night, step, agent, started, name_step(step, task))


def scan_alone(project, night):
    """No agent that can use GitHub is free. Python's own scan finds many rivals too, and the night goes on."""
    if night.rounds == 1:
        raise ValueError("Claude Code or Antigravity must lead this search, and neither can work right now. Codex works in a sandbox without your GitHub sign-in. Without an agent you always can: allnighter scan")
    print("No agent can lead the search for rivals right now, so I scan without one.", flush=True)
    night.skip.add("hunt")
    scan(project)
    return ""


def wait_for(project, night, step, owner):
    """A teammate's agent is doing the only thing there is to do. A session of ours would only find that out."""
    if night.rounds == 1:
        return f"{owner} is already doing the step '{step}'. There is nothing else to do right now."
    if night.waiting_for != owner:
        print(f"{owner} is doing the step '{step}', so I wait.", flush=True)
        night.waiting_for = owner
    time.sleep(LOOK_AGAIN)
    fetch_everything(project)
    return ""


def ask_for_step(project, night, step):
    from allnighter.agent_model import spent  # loads LangChain, so wait until we need it

    before = len(spent)
    try:
        problem = ask_agents(project, step, night.builders, night.resting)
    except (RuntimeError, ValueError) as error:
        print(error)
        problem = str(error)
    for agent, tokens in spent[before:]:
        night.used += tokens
        add_usage(project, night.person, agent, tokens)
    if problem and night.rounds == 1:  # a person started this one step, and waits for its result
        raise ValueError(problem)
    night.tries[step] = night.tries.get(step, 0) + 1 if problem else 0
    if night.tries[step] == 2:
        print(f"I go on without the step '{step}'.")
        night.skip.add(step)


def let_agent_work(project, night, step, agent, started, name):
    look_at_result = (lambda: get(project, RESULT_OF[step])) if step in RESULT_OF else (lambda: look(project))
    before = look_at_result()
    result = run_agent(project, agent, night.skip, step, name)
    held = release(project, f"{night.person}/{agent}", started)  # finished or not, someone else may go on now
    put(project, f"active/{night.person}/{agent}", False)  # an agent that crashed can't say so itself
    minutes = (time.time() - started) / 60
    night.used += result["tokens"]
    add_usage(project, night.person, agent, result["tokens"])
    night.rounds_done[agent] = night.rounds_done.get(agent, 0) + 1
    print(f"{AGENTS[agent]['name']}, {minutes:.1f} minutes, {result['tokens']:,} new tokens: {one_line(result['answer'], 300)}", flush=True)

    # Also after an agent that failed at the end, because it commits only what it has tested.
    if not stop_file(project).exists() and (said := push_work(project, night.person)):
        print(said, flush=True)

    if result.get("failed") and night.rounds == 1:
        raise ValueError(f"{AGENTS[agent]['name']} didn't finish: {one_line(result['answer'], 300)}")
    # The internet is gone, nobody is signed in, or a limit is reached. That says nothing about the step, so it's no try.
    night.failures[agent] = night.failures.get(agent, 0) + 1 if result.get("failed") else 0
    if result["out_of_usage"] or result.get("failed"):
        night.resting[agent] = time.time() + (REST if result["out_of_usage"] else min(REST, night.failures[agent] * SHORT_REST))
        if result["out_of_usage"] or minutes < LONG_TRY:
            return ""

    tasks = read_tasks(read_board(project))
    for task_id in held:
        if step == "build" and task_id in tasks and tasks[task_id]["status"] == "open":
            night.tries[task_id] = night.tries.get(task_id, 0) + 1
            if night.tries[task_id] == 2:
                set_aside(project, task_id, result["answer"])
                night.idle[step] = 0
    night.idle[step] = night.idle.get(step, 0) + 1 if look_at_result() == before else 0
    if not night.idle[step]:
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
