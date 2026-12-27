"""`allnighter run`: do the next steps one after another, with whichever agent still has usage left.

Each step is a new, short session, because a long one sends its whole history again
with every action. Checks and rankings need no such session, so Python runs those itself.
"""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from allnighter.agents import AGENTS
from allnighter.board import get, put, read_board, read_rows, release
from allnighter.checks import describe_checks, run_checks
from allnighter.code_version import get_code_version
from allnighter.council import ask_council, describe_council
from allnighter.final_check import describe_final, run_final_check
from allnighter.git_tools import stop
from allnighter.hackathon import SKIPPABLE, TRIES, choose_step, list_open_tasks, name_problem, one_line, read_tasks
from allnighter.judge import describe_ranking, rank, sort_judges
from allnighter.roles import can_edit
from allnighter.settings import get_saved_role
from allnighter.sources import has_sources
from allnighter.tasks import RUN_PROMPT
from allnighter.team_notes import allnighter_command

STEP_TIMEOUT = 45 * 60  # seconds
REST = 30 * 60  # seconds before we try an agent again that reached its limit
OUT_OF_USAGE = re.compile(
    r"(usage|session|weekly|rate).?limit|hit your .{0,20}limit|limit reached|out of .{0,20}usage|quota|credit balance|too many requests"
    r"|resource.?exhausted|(error|status)\W{1,5}429", re.IGNORECASE)
NEEDS_A_PERSON = {
    "read": "Give me the hackathon's page first: allnighter read <link>",
    "choose": "Choosing the idea is your decision. Compare them with: allnighter open. Then choose one there, or with: allnighter choose \"<name>\"",
    "evidence": "WAITING FOR YOU: evidence often needs a person, for example to ask users or to leave a laptop running. "
                "Open an agent and ask: what evidence should we collect? I go on with the other steps.",
}
PROMPT = (
    RUN_PROMPT + ": {command} next {agent}{skipped}\n"
    "Nobody is watching, so don't ask questions. Never push, publish or post anything. Finish with one sentence about the result."
)


def make_command(agent, prompt):
    """Return (the command, what it reads from its input)."""
    program = shutil.which(AGENTS[agent]["program"])
    if program is None:
        raise ValueError(f"{AGENTS[agent]['name']} is not installed.")
    if agent == "antigravity":  # it takes the prompt as an argument
        return [program, "-p", prompt, *AGENTS[agent]["run_options"]], ""
    return [program, *AGENTS[agent]["run_options"]], prompt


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
        cached = usage.get("cached_input_tokens", 0) + usage.get("cache_read_tokens", 0)  # part of Codex's and Antigravity's input
        tokens += usage.get("input_tokens", 0) - cached + usage.get("cache_creation_input_tokens", 0) + usage.get("output_tokens", 0)
        item = data.get("item") or {}
        answer = data.get("result") or data.get("response") or item.get("text") or answer
    return tokens, str(answer)


def run_agent(project, agent, skip):
    """Let one agent do one step. Returns {"tokens", "answer", "failed", "out_of_usage"}."""
    skipped = f" --skip {','.join(sorted(skip))}" if skip else ""  # otherwise the agent would be sent back to that step
    command, text = make_command(agent, PROMPT.format(command=allnighter_command(), agent=agent, skipped=skipped))
    process = subprocess.Popen(
        command, cwd=project, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
    )
    try:
        output = process.communicate(text.encode("utf-8"), STEP_TIMEOUT)[0].decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        stop(process)
        output = ""
    with open(Path(project) / ".allnighter" / "run.log", "a", encoding="utf-8") as log:
        log.write(f"--- {time.strftime('%d %b %H:%M')} {agent}\n{output}\n")
    tokens, answer = read_result(output)
    failed = process.returncode != 0 or not answer
    return {"tokens": tokens, "answer": answer or one_line(output[-300:]), "failed": failed, "out_of_usage": failed and bool(OUT_OF_USAGE.search(output))}


def needs_a_person(project, step):
    return step == "choose" or step == "read" and not has_sources(project)


def pick_agent(project, agents, resting, rounds_done, person):
    """The task's own agent if it can work now, or else the one that worked least."""
    ready = [agent for agent in agents if resting.get(agent, 0) <= time.time()]
    if not ready:
        return None
    tasks = list_open_tasks(read_board(project), person)
    if tasks and tasks[0].get("agent") in ready:
        return tasks[0]["agent"]
    return min(ready, key=lambda agent: rounds_done.get(agent, 0))


def look(project):
    """Changes whenever the code or the board really changed. A note alone, such as "I can't do this", is no progress."""
    return get_code_version(project), max((row["time"] for key, row in read_rows(project).items() if not key.startswith(("claim/", "usage/", "note/", "fixing"))), default=0)


def add_usage(project, person, agent, tokens):
    key = f"usage/{person}/{agent}"
    put(project, key, get(project, key, 0) + tokens)


def ask_agents(project, step, agents, resting):
    """Steps where Python asks an agent only a short question. Returns True if it worked."""
    ready = [agent for agent in sort_judges(project, agents) if resting.get(agent, 0) <= time.time()]
    if step == "council":
        print(describe_council(ask_council(project, ready)))
        return True
    for agent in ready:
        try:
            print(describe_ranking(rank(project, [agent])))
            return True
        except RuntimeError as error:
            print(error, flush=True)
            resting[agent] = time.time() + REST
    return False


def set_aside(project, task_id, answer):
    """An agent tried this task twice. A person must look at it, and the others go on."""
    task = get(project, f"task/{task_id}")
    put(project, f"task/{task_id}", {**task, "by_hand": True, "notes": f"Two tries didn't finish it. The last one said: {one_line(answer)}"})
    print(f"I leave this task to you, because two tries didn't finish it: {task['title']}")


def give_up_fixing(project):
    check = get(project, "check")
    put(project, "check", {**check, "tries": {name_problem(problem): max(TRIES.values()) for problem in check["problems"]}})


def run(project, agents, person, rounds, hours, max_tokens):
    """Returns why it stopped. Whatever fails on the way, it should still reach the video and the submission."""
    builders = [agent for agent in agents if can_edit(project, get_saved_role(project, agent))]
    if not builders:
        raise ValueError("Every step writes files, but none of these agents may edit. Give one a role that can: allnighter on --role claude=builder")
    give_up, used, number = time.time() + hours * 3600, 0, 0
    resting, rounds_done, tries, idle, skip = {}, {}, {}, {}, set()
    while number < rounds:
        step = choose_step(read_board(project), get_code_version(project), skip)
        if step == "done":
            return "Everything is ready. Check the submission yourself, then submit it."
        if step == "over":
            return "The deadline has passed."
        if needs_a_person(project, step):
            return NEEDS_A_PERSON[step]
        if step == "evidence":
            print(f"\n{NEEDS_A_PERSON[step]}", flush=True)
            skip.add(step)
            continue
        if time.time() > give_up:
            return f"{hours} hours are over."
        if used >= max_tokens:
            return f"The token limit is reached: {used:,} of {max_tokens:,}."

        if step in ("check", "final"):
            number += 1
            print(f"\nRound {number}: {step}", flush=True)
            print(describe_checks(run_checks(project)) if step == "check" else describe_final(run_final_check(project)))
            continue
        agent = pick_agent(project, builders, resting, rounds_done, person)
        if agent is None:
            wake = min(resting[agent] for agent in builders)
            if wake > give_up:
                return "Every agent has reached its usage limit."
            print(f"Every agent has reached its limit. Trying again at {time.strftime('%H:%M', time.localtime(wake))}.", flush=True)
            time.sleep(max(0, wake - time.time()))
            continue

        number += 1
        print(f"\nRound {number}: {step}", flush=True)
        if step in ("council", "rank"):
            try:
                worked = ask_agents(project, step, agents, resting)
            except (RuntimeError, ValueError) as error:
                print(error)
                worked = False
            tries[step] = 0 if worked else tries.get(step, 0) + 1
            if tries[step] == 2 or step == "council" and not worked:
                print(f"I go on without the step '{step}'.")
                skip.add(step)
            continue

        before, started = look(project), time.time()
        result = run_agent(project, agent, skip)
        held = release(project, f"{person}/{agent}", started)  # finished or not, someone else may go on now
        used += result["tokens"]
        add_usage(project, person, agent, result["tokens"])
        rounds_done[agent] = rounds_done.get(agent, 0) + 1
        print(f"{AGENTS[agent]['name']}, {(time.time() - started) / 60:.1f} minutes, {result['tokens']:,} new tokens: {one_line(result['answer'], 300)}")
        # An agent that crashes, for example because nobody is signed in, must not end the night for the others.
        others_can_go_on = any(resting.get(other, 0) <= time.time() for other in builders if other != agent)
        if result["out_of_usage"] or result.get("failed") and others_can_go_on:
            resting[agent] = time.time() + REST
            continue

        tasks = read_tasks(read_board(project))
        for task_id in held:
            if step == "build" and not result.get("failed") and task_id in tasks and tasks[task_id]["status"] == "open":
                tries[task_id] = tries.get(task_id, 0) + 1
                if tries[task_id] == 2:
                    set_aside(project, task_id, result["answer"])
                    idle[step] = 0
        idle[step] = idle.get(step, 0) + 1 if look(project) == before else 0
        if idle[step] < 2:
            continue
        if step == "fix":
            give_up_fixing(project)
        elif step in SKIPPABLE:
            skip.add(step)
        else:
            return "Two steps in a row changed nothing, so I stopped before wasting more tokens. See .allnighter/run.log"
        print(f"Two tries of the step '{step}' changed nothing, so I go on without it.")
    return f"All {rounds} rounds are done. Run it again to go on." if rounds > 1 else ""  # the agent's own words are the last line
