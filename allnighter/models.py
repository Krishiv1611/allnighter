"""Which model and how much effort an agent uses, for each kind of work and for each step.

The defaults are in agents.py. What a person chose instead is kept in their home folder,
because it depends on their accounts and counts for all their hackathons.
A choice for one step counts more than one for its kind of work.
"""
import json
import os
import re
import shutil
import subprocess
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from allnighter.agents import AGENTS, leave_out
from allnighter.git_tools import run_program
from allnighter.settings import write_file

KINDS = {
    "think": ("Deciding and testing", "Rivals, research, the idea, the council, the plan, testing, the ranking, the choice of proof and our own jury. What they miss, nobody finds later."),
    "work": ("All other steps", "Reading the rules, building, repairs, the video and the submission. They write the most."),
    "quick": ("Small questions", "Only summaries and tries. Nothing that decides your result."),
}
STAGES = {  # every step of which a person can choose the model
    "Find the idea": {
        "read": "Read the rules", "reread": "Read changed rules", "hunt": "Find the rivals", "research": "Study past winners", "adopt": "Take over your project", "scout": "Research for you, and scouting",
        "explore": "Look for ideas", "idea": "Test the best ideas", "council": "Attack the ideas", "answer": "Answer the council", "name": "Suggest a name",
    },
    "Plan and build": {"plan": "Plan", "build": "Build", "fix": "Repair", "talk": "Answer you"},
    "Test and prove": {"test": "Try to break it", "eyes": "Look at it like a stranger", "evidence": "Choose the proof"},
    "Compare and hand in": {"rank": "Compare with the rivals", "improve": "Choose what to improve", "video": "Make the video", "paper": "Make slides", "submit": "Write the submission", "jury": "Play the jury", "stage": "Prepare the final"},
}
STEPS = {step: name for steps in STAGES.values() for step, name in steps.items()}
THINK_HARD = ("hunt", "research", "scout", "explore", "idea", "council", "answer", "plan", "test", "eyes", "evidence", "rank", "improve", "jury", "stage")  # steps that get more effort: what they miss, nobody finds later
LIST_TIMEOUT = 30  # seconds
known = {}  # {agent: its models}, because asking the programs takes seconds


# ---------- What is used ----------

def models_path():
    return Path.home() / ".allnighter" / "models.json"


def read_choices():
    """What the person chose, as {agent: {kind or step: {"model", "effort"}}}. What is missing keeps its default."""
    path = models_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def find_kind(step):
    return "think" if step in THINK_HARD else "work"


def get_choice(agent, kind, step="", pace=""):
    """What a person chose counts most, then what saves tokens if the team wants that (see pace.py), then the default."""
    chosen, saving = read_choices().get(agent, {}), AGENTS[agent].get("saver", {}) if pace == "saver" else {}
    return {**AGENTS[agent][kind], **saving.get(kind, {}), **chosen.get(kind, {}), **chosen.get(step, {})}


def make_options(agent, choice):
    """The choice as options for the agent's program. They stand right after its name."""
    return [part.format(choice[name]) for name, parts in AGENTS[agent]["choose"].items() if name in choice for part in parts]


# ---------- Choosing ----------

def save_choice(agent, kind, model="", effort=""):
    """Use this from now on, for a kind of work or for one step. Empty means the default. A choice that doesn't work would stop every step, so it is tried first."""
    if agent not in AGENTS or kind not in (*KINDS, *STEPS):
        raise ValueError(f"Choose an agent ({', '.join(AGENTS)}), and a kind of work ({', '.join(KINDS)}) or a step ({', '.join(STEPS)}).")
    if model and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/\[\]-]{0,99}", model):
        raise ValueError("A model's name has only letters, digits, dots and dashes, such as opus.")
    if effort and effort not in AGENTS[agent]["efforts"]:
        raise ValueError(f"{AGENTS[agent]['name']} knows these levels of effort: {', '.join(AGENTS[agent]['efforts'])}.")
    chosen = {name: value for name, value in (("model", model), ("effort", effort)) if value}
    if chosen:
        from allnighter.agent_model import ask_agent  # it is slow to load, and it needs this file

        try:
            before = AGENTS[agent][kind] if kind in KINDS else get_choice(agent, find_kind(kind))
            ask_agent(agent, "Reply with only the word ready.", choice={**before, **chosen})
        except RuntimeError as error:
            raise ValueError(f"Nothing was changed. {error}")
    choices, path = read_choices(), models_path()
    choices.setdefault(agent, {})[kind] = chosen
    path.parent.mkdir(exist_ok=True)
    write_file(path, json.dumps(choices, indent=1))
    return "Saved. It works, and counts from the next step." if chosen else "The default is back."


# ---------- What there is to choose ----------

def read_claude_models(text):
    """Its first entry, "default", tells which model that is right now."""
    answers = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    models = next(answer["response"]["response"]["models"] for answer in answers if answer.get("type") == "control_response")
    default = next((model.get("resolvedModel") for model in models if model["value"] == "default"), None)
    listed = [model for model in models if model["value"] != "default"]
    usual = next((model["value"] for model in listed if default and model.get("resolvedModel") == default), None)
    return [{"id": model["value"], "name": model["displayName"], "default": model["value"] == usual} for model in listed]


def read_codex_models(text):
    """Its default is in its settings, and may be an older model that it doesn't list any more."""
    path = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
    default = tomllib.loads(path.read_text(encoding="utf-8")).get("model") if path.is_file() else None
    models = [{"id": model["slug"], "name": model["display_name"], "default": model["slug"] == default} for model in json.loads(text)["models"] if model["visibility"] == "list"]
    if default and not any(model["default"] for model in models):
        models.append({"id": default, "name": default.replace("gpt", "GPT"), "default": True})
    return models


def read_antigravity_models(text):
    """It lists each model once for each effort, such as "gemini-helium-high   Gemini Helium (High)". It doesn't tell its default."""
    models = {}
    for line in text.splitlines():
        found = re.fullmatch(r"(\S+?)(?:-(?:none|low|medium|high|xhigh|max))?\t(.+?)(?: \(\w+\))?", line.strip())
        if found:
            models.setdefault(found[1], found[2])
    # Some names leave out the version that the ID has, such as "gemini-4-hydrogen   Gemini Hydrogen".
    return [{"id": model, "name": name if set(re.findall(r"\d", model)) <= set(name) else model.replace("-", " ").title(), "default": False} for model, name in models.items()]


READERS = {"claude": read_claude_models, "codex": read_codex_models, "antigravity": read_antigravity_models}


def list_models(agent):
    """The models that this agent's program offers. Empty if it can't say, and then a person can still type a name."""
    if agent not in known:
        try:
            command = [shutil.which(AGENTS[agent]["program"]), *AGENTS[agent]["list_models"]]
            found = READERS[agent](run_program(command, AGENTS[agent].get("list_question", ""), None, LIST_TIMEOUT).stdout)
        except (OSError, ValueError, KeyError, TypeError, StopIteration, subprocess.TimeoutExpired):
            found = []
        if not found:
            return []
        known[agent] = found
    return known[agent]


def describe_models():
    """For the page: each installed agent with its models, what is chosen, and the defaults."""
    choices, here = read_choices(), leave_out([agent for agent in AGENTS if shutil.which(AGENTS[agent]["program"])])
    with ThreadPoolExecutor(len(AGENTS)) as pool:
        models = dict(zip(here, pool.map(list_models, here)))
    return {
        "kinds": [{"id": kind, "name": name, "text": text} for kind, (name, text) in KINDS.items()],
        "stages": [{"name": stage, "steps": [{"id": step, "name": name, "kind": find_kind(step)} for step, name in steps.items()]} for stage, steps in STAGES.items()],
        "agents": [
            {"id": agent, "name": AGENTS[agent]["name"], "models": models[agent], "efforts": AGENTS[agent]["efforts"],
             "defaults": {kind: AGENTS[agent][kind] for kind in KINDS}, "chosen": {name: choices.get(agent, {}).get(name, {}) for name in (*KINDS, *STEPS)}}
            for agent in here
        ],
    }


def describe_choices():
    """For the terminal."""
    lines = []
    for kind, (name, text) in KINDS.items():
        lines.append(f"{kind}: {name}. {text}")
        for agent in leave_out(AGENTS):
            choice, chosen = get_choice(agent, kind), read_choices().get(agent, {}).get(kind)
            lines.append(f"  {AGENTS[agent]['name']}: model {choice.get('model', 'its own')}, effort {choice.get('effort', 'its own')}{' (your choice)' if chosen else ''}")
    for agent, chosen in read_choices().items():
        lines += [f"{AGENTS[agent]['name']}, only the step {step}: {', '.join(chosen[step].values())} (your choice)" for step in STEPS if chosen.get(step)]
    return "\n".join([*lines, "Change one, for a kind of work or for one step: allnighter models claude build --model sonnet --effort medium. Go back: allnighter models claude build --default"])
