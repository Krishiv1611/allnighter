"""Use an agent that is already installed as a LangChain model.

This needs no API key. It asks Claude Code, Codex or Antigravity one question
through its command line and uses the account the person already has.
"""
import shutil
import subprocess
import tempfile

from langchain_core.runnables import RunnableLambda

from allnighter.agents import AGENTS

ANSWER_TIMEOUT = 120  # seconds
PICTURE_COSTS = 6000  # characters that cost about as much as one picture
spent = []  # (agent, tokens) of each question, for the token limit of `allnighter run`. About 4 characters are a token


def ask_agent(agent, question, pictures=(), timeout=ANSWER_TIMEOUT, think=False):
    """think: use the account's best model and more effort, because this answer decides a lot."""
    program = shutil.which(AGENTS[agent]["program"])
    if program is None:
        raise RuntimeError(f"{AGENTS[agent]['name']} is not installed.")

    # We run in an empty folder, so the agent can't read or change the project
    # and Allnighter doesn't record this question as part of the user's work.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty_folder:
        command, asked = [program, *AGENTS[agent]["think" if think else "quick"], *AGENTS[agent]["ask_options"]], len(question)
        if pictures:
            asked += len(pictures) * PICTURE_COSTS
            names = [shutil.copy(picture, empty_folder) for picture in pictures]
            if agent == "claude":
                command[command.index("--tools") + 1] = "Read"
            if agent == "codex":
                command[-1:-1] = [f"--image={name}" for name in names]
        if agent == "antigravity":  # it takes the question as an argument
            command.append(question)
            question = ""
        try:
            result = subprocess.run(
                command, input=question, cwd=empty_folder, timeout=timeout,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"{AGENTS[agent]['name']} did not answer within {timeout // 60} minutes.")

    answer = result.stdout.strip()
    spent.append((agent, (asked + len(answer)) // 4))
    if result.returncode != 0 or not answer:
        reason = " ".join((result.stderr or answer).split())[-200:]
        raise RuntimeError(f"{AGENTS[agent]['name']} did not give an answer. {reason}".strip())
    return answer


def get_agent_model(agent):
    """Wrap the agent so it can be one step in a LangChain chain."""
    return RunnableLambda(lambda prompt: ask_agent(agent, prompt.to_string()))
