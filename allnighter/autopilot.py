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
from allnighter.git_tools import stop
from allnighter.hackathon import choose_step, list_open_tasks, one_line
from allnighter.judge import choose_judge, describe_ranking, rank
from allnighter.roles import can_edit
from allnighter.settings import get_saved_role
from allnighter.sources import has_sources
from allnighter.team_notes import allnighter_command

STEP_TIMEOUT = 45 * 60  # seconds
REST = 30 * 60  # seconds before we try an agent again that reached its limit
OUT_OF_USAGE = re.compile(r"usage limit|rate.?limit|hit your limit|limit reached|quota|too many requests|resource.?exhausted", re.IGNORECASE)
NEEDS_A_PERSON = {
    "read": "Give me the hackathon's page first: allnighter read <link>",
    "idea": "Choosing the idea is your decision. Compare them with: allnighter open. Then choose one there, or with: allnighter choose \"<name>\"",
    "evidence": "Evidence often needs you, for example to post something or to leave a laptop running. "
                "Open an agent and ask: what evidence should we collect?",
}
PROMPT = (
    "Run this command and do exactly the one step that it describes, then stop: {command} next {agent}\n"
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


def run_agent(project, agent):
    """Let one agent do one step. Returns {"tokens", "answer", "out_of_usage"}."""
    command, text = make_command(agent, PROMPT.format(command=allnighter_command(), agent=agent))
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
    return {"tokens": tokens, "answer": answer or one_line(output[-300:]), "out_of_usage": failed and bool(OUT_OF_USAGE.search(output))}


def needs_a_person(project, step):
    if step == "read":
        return not has_sources(project)
    if step == "idea":
        return bool(get(project, "ideas"))  # an agent proposes, and the team chooses
    return step in NEEDS_A_PERSON


def pick_agent(project, agents, resting, rounds_done):
    """The task's own agent if it can work now, or else the one that worked least."""
    ready = [agent for agent in agents if resting.get(agent, 0) <= time.time()]
    if not ready:
        return None
    tasks = list_open_tasks(read_board(project))
    if tasks and tasks[0].get("agent") in ready:
        return tasks[0]["agent"]
    return min(ready, key=lambda agent: rounds_done.get(agent, 0))


def look(project):
    """Changes whenever the code or the board really changed."""
    return get_code_version(project), max((row["time"] for key, row in read_rows(project).items() if not key.startswith(("claim/", "usage/"))), default=0)


def add_usage(project, person, agent, tokens):
    key = f"usage/{person}/{agent}"
    put(project, key, get(project, key, 0) + tokens)


def run(project, agents, person, rounds, hours, max_tokens):
    """Returns why it stopped."""
    builders = [agent for agent in agents if can_edit(project, get_saved_role(project, agent))]
    if not builders:
        raise ValueError("Every step writes files, but none of these agents may edit. Give one a role that can: allnighter on --role claude=builder")
    give_up, resting, rounds_done, used, idle = time.time() + hours * 3600, {}, {}, 0, 0
    for number in range(1, rounds + 1):
        step = choose_step(read_board(project), get_code_version(project))
        if step == "done":
            return "Everything is ready. Check the submission yourself, then submit it."
        if step == "over":
            return "The deadline has passed."
        if needs_a_person(project, step):
            return NEEDS_A_PERSON[step]
        if time.time() > give_up:
            return f"{hours} hours are over."
        if used >= max_tokens:
            return f"The token limit is reached: {used:,} of {max_tokens:,}."

        print(f"\nRound {number}: {step}", flush=True)
        if step == "check":
            print(describe_checks(run_checks(project)))
            continue
        if step == "rank":
            print(describe_ranking(rank(project, [choose_judge(project, agents)])))
            continue

        agent = pick_agent(project, builders, resting, rounds_done)
        if agent is None:
            wake = min(resting.values())
            if wake > give_up:
                return "Every agent has reached its usage limit."
            print(f"Every agent has reached its limit. Trying again at {time.strftime('%H:%M', time.localtime(wake))}.", flush=True)
            time.sleep(max(0, wake - time.time()))
            continue
        before, started = look(project), time.time()
        result = run_agent(project, agent)
        release(project, f"{person}/{agent}", started)  # finished or not, someone else may go on now
        used += result["tokens"]
        add_usage(project, person, agent, result["tokens"])
        rounds_done[agent] = rounds_done.get(agent, 0) + 1
        print(f"{AGENTS[agent]['name']}, {(time.time() - started) / 60:.1f} minutes, {result['tokens']:,} new tokens: {one_line(result['answer'], 300)}")
        if result["out_of_usage"]:
            resting[agent] = time.time() + REST
            continue
        idle = idle + 1 if look(project) == before else 0
        if idle == 2:
            return "Two steps in a row changed nothing, so I stopped before wasting more tokens. See .allnighter/run.log"
    return f"All {rounds} rounds are done. Run it again to go on." if rounds > 1 else ""  # the agent's own words are the last line
