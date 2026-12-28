"""Which model and how much effort an agent uses, for each kind of work.

The defaults are in agents.py. What a person chose instead is kept in their home folder,
because it depends on their accounts and counts for all their hackathons.
"""
import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from allnighter.agents import AGENTS

KINDS = {
    "think": ("Finding the idea and planning", "The search for ideas, the council, and the steps Idea and Plan. They decide the most."),
    "work": ("All other steps", "Reading, research, building, repairs, the video and the submission. They use the most tokens."),
    "quick": ("Small questions", "Scores for rivals, the choice of proof, fresh eyes and summaries. There are many of them."),
}
LIST_TIMEOUT = 30  # seconds
known = {}  # {agent: its models}, because asking the programs takes seconds


# ---------- What is used ----------

def models_path():
    return Path.home() / ".allnighter" / "models.json"


def read_choices():
    """What the person chose, as {agent: {kind: {"model", "effort"}}}. What is missing keeps its default."""
    path = models_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def get_choice(agent, kind):
    return {**AGENTS[agent][kind], **read_choices().get(agent, {}).get(kind, {})}


def make_options(agent, choice):
    """The choice as options for the agent's program. They stand right after its name."""
    return [part.format(choice[name]) for name, parts in AGENTS[agent]["choose"].items() if name in choice for part in parts]


# ---------- Choosing ----------

def save_choice(agent, kind, model="", effort=""):
    """Use this from now on. Empty means the default. A choice that doesn't work would stop every step, so it is tried first."""
    if agent not in AGENTS or kind not in KINDS:
        raise ValueError(f"Choose an agent ({', '.join(AGENTS)}) and a kind of work ({', '.join(KINDS)}).")
    if model and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/\[\]-]{0,99}", model):
        raise ValueError("A model's name has only letters, digits, dots and dashes, such as opus.")
    if effort and effort not in AGENTS[agent]["efforts"]:
        raise ValueError(f"{AGENTS[agent]['name']} knows these levels of effort: {', '.join(AGENTS[agent]['efforts'])}.")
    chosen = {name: value for name, value in (("model", model), ("effort", effort)) if value}
    if chosen:
        from allnighter.agent_model import ask_agent  # it is slow to load, and it needs this file

        try:
            ask_agent(agent, "Reply with only the word ready.", choice={**AGENTS[agent][kind], **chosen})
        except RuntimeError as error:
            raise ValueError(f"Nothing was changed. {error}")
    choices, path = read_choices(), models_path()
    choices.setdefault(agent, {})[kind] = chosen
    path.parent.mkdir(exist_ok=True)
    new_path = path.with_suffix(".new")
    new_path.write_text(json.dumps(choices, indent=1), encoding="utf-8")
    new_path.replace(path)  # an agent that starts at this moment must never read half a file
    return "Saved. It works, and counts from the next step." if chosen else "The default is back."


# ---------- What there is to choose ----------

def read_codex_models(text):
    return [{"id": model["slug"], "name": model["display_name"]} for model in json.loads(text)["models"] if model["visibility"] == "list"]


def read_antigravity_models(text):
    """It lists each model once for each effort, such as "gemini-helium-high   Gemini Helium (High)"."""
    models = {}
    for line in text.splitlines():
        found = re.fullmatch(r"(\S+?)(?:-(?:none|low|medium|high|xhigh|max))?\t(.+?)(?: \(\w+\))?", line.strip())
        if found:
            models.setdefault(found[1], found[2])
    return [{"id": model, "name": name} for model, name in models.items()]


READERS = {"codex": read_codex_models, "antigravity": read_antigravity_models}


def list_models(agent):
    """The models that this agent's program offers. Empty if it can't say, and then a person can still type a name."""
    if agent not in known:
        try:
            if "models" in AGENTS[agent]:
                found = [{"id": model, "name": model.title()} for model in AGENTS[agent]["models"]]
            else:
                command = [shutil.which(AGENTS[agent]["program"]), *AGENTS[agent]["list_models"]]
                found = READERS[agent](subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=LIST_TIMEOUT).stdout)
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            found = []
        if not found:
            return []
        known[agent] = found
    return known[agent]


def describe_models():
    """For the page: each installed agent with its models, what is chosen, and the defaults."""
    choices, here = read_choices(), [agent for agent in AGENTS if shutil.which(AGENTS[agent]["program"])]
    with ThreadPoolExecutor(len(AGENTS)) as pool:
        models = dict(zip(here, pool.map(list_models, here)))
    return {
        "kinds": [{"id": kind, "name": name, "text": text} for kind, (name, text) in KINDS.items()],
        "agents": [
            {"id": agent, "name": AGENTS[agent]["name"], "models": models[agent], "efforts": AGENTS[agent]["efforts"],
             "defaults": {kind: AGENTS[agent][kind] for kind in KINDS}, "chosen": {kind: choices.get(agent, {}).get(kind, {}) for kind in KINDS}}
            for agent in here
        ],
    }


def describe_choices():
    """For the terminal."""
    lines = []
    for kind, (name, text) in KINDS.items():
        lines.append(f"{kind}: {name}. {text}")
        for agent in AGENTS:
            choice, chosen = get_choice(agent, kind), read_choices().get(agent, {}).get(kind)
            lines.append(f"  {AGENTS[agent]['name']}: model {choice.get('model', 'its own')}, effort {choice.get('effort', 'its own')}{' (your choice)' if chosen else ''}")
    return "\n".join([*lines, "Change one: allnighter models claude work --model sonnet --effort medium. Go back: allnighter models claude work --default"])
