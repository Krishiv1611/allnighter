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


def ask_agent(agent, question):
    program = shutil.which(AGENTS[agent]["program"])
    if program is None:
        raise RuntimeError(f"{AGENTS[agent]['name']} is not installed.")

    # We run in an empty folder, so the agent can't read or change the project
    # and Allnighter doesn't record this question as part of the user's work.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty_folder:
        command = [program, *AGENTS[agent]["ask_options"]]
        if agent == "antigravity":  # it takes the question as an argument
            command.append(question)
            question = ""
        try:
            result = subprocess.run(
                command, input=question, cwd=empty_folder, timeout=ANSWER_TIMEOUT,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"{AGENTS[agent]['name']} did not answer within {ANSWER_TIMEOUT // 60} minutes.")

    answer = result.stdout.strip()
    if result.returncode != 0 or not answer:
        reason = " ".join((result.stderr or answer).split())[-200:]
        raise RuntimeError(f"{AGENTS[agent]['name']} did not give an answer. {reason}".strip())
    return answer


def get_agent_model(agent):
    """Wrap the agent so it can be one step in a LangChain chain."""
    return RunnableLambda(lambda prompt: ask_agent(agent, prompt.to_string()))
