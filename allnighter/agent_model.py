"""Use an agent that is already installed as a LangChain model.

This needs no API key. It asks Claude Code, Codex or Antigravity one question
through its command line and uses the account the person already has.
"""
import json
import shutil
import subprocess
import tempfile

from langchain_core.runnables import RunnableLambda

from allnighter.agents import AGENTS, NO_RIGHTS
from allnighter.models import get_choice, make_options

ANSWER_TIMEOUT = 120  # seconds
PICTURE_COSTS = 6000  # characters that cost about as much as one picture
SEARCH_COSTS = 40_000  # the same for an answer that needs the web. Measured once with Codex
WEB_TOOLS = "WebSearch,WebFetch"
LONGEST_COMMAND = 30_000  # characters. Windows starts no program with more than 32,767
BY_INPUT = ["--input-format", "stream-json", "--output-format", "stream-json"]  # how Antigravity reads its question from its input
spent = []  # (agent, tokens) of each question, for the token limit of `allnighter run`. About 4 characters are a token


def read_response(output):
    """Antigravity's answer, if it got its question through its input. Then it prints one JSON line for each thing that happens."""
    for line in reversed(output.splitlines()):
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if data.get("event") == "result":
            return data["result"].get("response") or ""
    return ""


def ask_agent(agent, question, pictures=(), timeout=ANSWER_TIMEOUT, think=False, choice=None, search=False, step=""):
    """think: this answer decides a lot, so it gets the model and the effort for that, or what the person chose for this step. choice: use exactly these instead.

    search: the agent may look on the web, because it can't know what exists today. Antigravity always can.
    """
    program = shutil.which(AGENTS[agent]["program"])
    if program is None:
        raise RuntimeError(f"{AGENTS[agent]['name']} is not installed.")
    if choice is None:
        choice = get_choice(agent, "think" if think else "quick", step)
    if choice.get("effort") in ("xhigh", "max"):
        timeout *= 3  # it thinks for much longer

    # We run in an empty folder, so the agent can't read or change the project
    # and Allnighter doesn't record this question as part of the user's work.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty_folder:
        command, asked = [program, *make_options(agent, choice), *AGENTS[agent]["ask_options"]], len(question)
        if pictures:
            asked += len(pictures) * PICTURE_COSTS
            names = [shutil.copy(picture, empty_folder) for picture in pictures]
            if agent == "antigravity":  # pictures are files
                command[command.index("--settings") + 1] = json.dumps({"permissions": {"deny": [right for right in NO_RIGHTS if not right.startswith("read_file")]}})
            if agent == "claude":
                command[command.index("--tools") + 1] = "Read"
            if agent == "codex":
                command[-1:-1] = [f"--image={name}" for name in names]
        if search:
            asked += SEARCH_COSTS
            if agent == "claude":
                command[command.index("--tools") + 1] = WEB_TOOLS
                command[1:1] = [f"--allowedTools={WEB_TOOLS}"]
            if agent == "codex":
                command[1:1] = ["-c", 'web_search="live"']
        by_input = agent == "antigravity" and len(subprocess.list2cmdline([*command, question])) > LONGEST_COMMAND
        if by_input:
            command[-1:-1] = BY_INPUT  # before -p
            command.append("")
            question = json.dumps({"event": "user", "message": {"role": "user", "content": question}}) + "\n"
        elif agent == "antigravity":  # it takes the question as an argument
            command.append(question)
            question = ""
        try:
            result = subprocess.run(
                command, input=question, cwd=empty_folder, timeout=timeout,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
        except subprocess.TimeoutExpired:
            spent.append((agent, asked // 4))
            raise RuntimeError(f"{AGENTS[agent]['name']} did not answer within {timeout // 60} minutes.")
        except OSError as error:  # the others can still answer
            raise RuntimeError(f"{AGENTS[agent]['name']} couldn't be started. {error}")

    answer = (read_response(result.stdout) if by_input else result.stdout).strip()
    spent.append((agent, (asked + len(answer)) // 4))
    if result.returncode != 0 or not answer:
        lines = (answer or result.stderr).strip().splitlines()
        reason = next((line for line in reversed(lines) if "error" in line.lower()), " ".join(lines)[-200:])[:300]
        raise RuntimeError(f"{AGENTS[agent]['name']} did not give an answer. {reason}".strip())
    return answer


def get_agent_model(agent):
    """Wrap the agent so it can be one step in a LangChain chain."""
    return RunnableLambda(lambda prompt: ask_agent(agent, prompt.to_string()))
