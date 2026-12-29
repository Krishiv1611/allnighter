"""`allnighter eyes`: an agent that knows nothing about the project says what it sees.

The ranking reads only READMEs, and whoever built a page can't see it as a stranger
does. So an agent gets the pictures that judges get, in an empty folder, once before
the first ranking and once for the video. It gives no score, so it can't flatter us.
"""
import json
import re
import time
from pathlib import Path

from allnighter.board import get, put, read_board
from allnighter.code_version import get_code_version
from allnighter.competitors import make_own_card
from allnighter.hackathon import add_tasks, get_phase, needs_fresh_eyes, one_line
from allnighter.human_judges import describe_judges
from allnighter.locks import only_one_member

MOST = 3  # weaknesses
PICTURES = {"app": ["check/desktop.png", "check/phone.png"], "video": ["video/overview.png"]}
SHOWN = {
    "app": "The pictures show the product on a computer and on a phone, at the end of its demo. Below is the start of its README.",
    "video": "The picture shows one moment of each scene of the product's video. Below are the words that the video speaks, in order.",
}
QUESTION = """You are a tired judge of a hackathon. You have two minutes for this project, and you have never heard of it.
Look at these pictures in the current folder first: {pictures}. {shown}

How you judge:
{criteria}

{judges}

{text}

Then be honest, because the team can still fix it. Name only what you really see, and the weaknesses that would cost the most points first.
Answer with only this JSON:
{{"what": "what it is, at most 20 words", "who": "who it is for, or unclear", "confused": "what confused you most, at most 25 words, or nothing",
 "retell": "an hour and twenty projects later, another judge asks which one this was. What do you really say? At most 20 words",
 "weaknesses": [{{"problem": "at most 25 words", "fix": "what to change, at most 25 words"}}]}}  (at most {most})"""


def read_story(project):
    path = Path(project) / ".allnighter" / "video" / "story.json"
    if not path.is_file():
        return ""
    return "\n".join(str(scene["say"]) for scene in json.loads(path.read_text(encoding="utf-8-sig")).get("scenes", []) if scene.get("say"))


def read_eyes(text):
    match = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        answer = json.loads(match[0])
        weaknesses = [{"problem": one_line(item["problem"], 250), "fix": one_line(item["fix"], 250)} for item in answer["weaknesses"][:MOST]]
        return {**{name: one_line(answer.get(name) or "", 250) for name in ("what", "who", "confused", "retell")}, "weaknesses": weaknesses}
    except (TypeError, KeyError, ValueError, AttributeError):
        raise ValueError("The answer wasn't complete. Please run it again.")


@only_one_member("eyes")
def look_with_fresh_eyes(project, agent, what=""):
    """Returns ("app" or "video", what the agent saw). For the app, the weaknesses become tasks."""
    from allnighter.agent_model import ask_agent  # loads LangChain, so wait until we need it

    board = read_board(project)
    if "brief" not in board:
        raise ValueError("This needs the brief first. Run: allnighter next <agent>")
    what = what or needs_fresh_eyes(board) or ("video" if "video" in board else "app")
    pictures = [path for name in PICTURES[what] if (path := Path(project) / ".allnighter" / name).is_file()]
    if not pictures:
        put(project, "eyes", {**board.get("eyes", {}), what: {"time": time.time(), "missing": True}})  # nobody may wait for them
        raise ValueError("The pictures aren't on this laptop. Make them here with: allnighter check, or on the laptop that made the video: allnighter eyes")
    question = QUESTION.format(
        pictures=", ".join(path.name for path in pictures), shown=SHOWN[what], most=MOST,
        criteria="\n".join(f"- {item['name']}: {item.get('means', '')}" for item in board["brief"]["criteria"]),
        judges=describe_judges(board), text=make_own_card(project)["readme"] if what == "app" else read_story(project),
    )
    seen = {**read_eyes(ask_agent(agent, question, pictures, timeout=300, think=True, step="eyes")), "time": time.time(), "agent": agent, "code_version": get_code_version(project), "looks": (board.get("eyes", {}).get(what) or {}).get("looks", 0) + 1}
    put(project, "eyes", {**(get(project, "eyes") or {}), what: seen})
    if what == "app" and get_phase(board["brief"]) != "over":
        add_tasks(project, [
            {"title": item["fix"], "done_when": f"A stranger who sees the screen wouldn't say this any more: {item['problem']}", "kind": "fix"}
            for item in seen["weaknesses"]
        ])
    return what, seen


def describe_eyes(what, seen):
    lines = [f"A stranger looked at the {what}.", f"What it is: {seen['what']}", f"Who it is for: {seen['who']}", f"What confused them: {seen['confused']}"]
    lines += [f"What they would tell another judge an hour later: {seen['retell']}"] if seen.get("retell") else []
    lines += [f"- {item['problem']} Better: {item['fix']}" for item in seen["weaknesses"]]
    if what == "app" and seen["weaknesses"]:
        lines.append("These are now tasks. Drop one if it's wrong.")
    return "\n".join(lines)
