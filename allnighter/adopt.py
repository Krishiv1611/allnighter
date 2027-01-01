"""Take over a project that began without Allnighter: only an idea, half of the code, or almost everything.

1. Python sees the code when the brief is saved, or a person says which idea the team has: `allnighter adopt "..."`.
2. An agent finds out what works and what is missing, and saves it as "ours".
3. The search for ideas then starts from it: a better version, or another idea, has to beat what the team has.
   If the team wants to keep its idea, or if little time is left, the work goes on right away.
"""
import secrets
import time
from pathlib import Path

from allnighter.board import get, list_values, put, read_board
from allnighter.code_version import list_project_files, run_git
from allnighter.hackathon import check_idea, get_phase, need, need_list, read_begin

CODE = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".vue", ".svelte", ".html", ".css", ".java", ".kt", ".swift", ".go", ".rs", ".rb", ".php", ".cs",
    ".c", ".cpp", ".h", ".ino", ".dart", ".ex", ".scala", ".sol", ".sh", ".sql", ".ipynb",
}
STATE = ("works", "missing", "runs", "keep")  # what "ours" says about the code, and not about the idea
README_SHOWN = 1500


def list_code(project):
    return [path for path in list_project_files(project) if path.suffix.lower() in CODE]


def hand_over(project, text="", person="me"):
    """The team has an idea or code already. Returns what to tell the person."""
    board = read_board(project)
    if "idea" in board:
        raise ValueError(f'Allnighter knows your idea already: {board["idea"]["name"]}. To build another one: allnighter choose "<name>" --change')
    files = len(list_code(project))
    if not text.strip() and not files:
        raise ValueError('There is no code in this folder yet. Say what your idea is: allnighter adopt "An app that ..."')
    put(project, "handover", {"text": text.strip(), "files": files, "person": person})
    put(project, "ours", None)
    return "Saved. The next step of an agent takes it over from here." if "brief" in board else "Saved. Now read the hackathon, then an agent takes it over from here."


def notice_code(project):
    """Somebody opened a project that has code already. Nobody has to tell us."""
    files = len(list_code(project))
    if files and not {"idea", "ours", "handover"} & {*read_board(project)}:
        put(project, "handover", {"text": "", "files": files})


def save_ours(project, ours):
    """What the team has at the handover. What works becomes finished tasks, so nobody builds it again."""
    board = read_board(project)
    if "idea" in board:
        raise ValueError(f"You are building {board['idea']['name']} already.")
    check_idea({"different": "unknown", "evidence": ["unknown"], **ours, "approved_by": "the team"} if isinstance(ours, dict) else ours)
    need_list(ours.get("works", []), dict, "works", '[{"what": "Login", "how": "I signed in with a new account"}]')
    need_list(ours.get("missing", []), str, "missing", '["The export button does nothing"]')
    for item in ours.get("works", []):
        need(item, "what", "how")
    if not isinstance(ours.get("runs"), bool):
        raise ValueError('Say if somebody can use the main path from start to end right now: "runs": true or false')
    if ours["runs"] and ours.get("frontend", board["brief"]["frontend"]) and "demo" not in board:
        raise ValueError("The main path works, so save its demo steps first: allnighter save demo .allnighter/demo.json. Then Python can check it after every change.")
    put(project, "ours", ours)
    for key in ("longlist", "ideas", "council", "answered"):  # they were found without it
        put(project, key, None)
    keeps = ours.get("keep") is True
    if keeps or get_phase(board["brief"]) != "build":
        keep_ours(project, ours)
    for number, item in enumerate(ours.get("works", [])):
        name = secrets.token_hex(3)
        put(project, f"task/{name}", {"title": item["what"], "done_when": item["how"], "kind": "feature", "added": True, "idea": ours["name"], "status": "open", "order": time.time() + number / 1000})
        put(project, f"result/{name}", {"status": "done", "result": f"It worked at the handover: {item['how']}", "time": time.time()})
    if "idea" in read_board(project):
        return f"Taken over. The idea stays {ours['name']}" + ("." if keeps else ", because too little time is left for another one.")
    return "Taken over. Next, Allnighter looks for a stronger version of this idea, and the team chooses."


def keep_ours(project, ours):
    idea = {name: value for name, value in ours.items() if name not in STATE}
    put(project, "idea", {"different": "not compared with rivals yet", "evidence": [], **idea, "approved_by": "the team, before the handover"})


def describe_handover(project, board):
    """What Python can see, so that the agent doesn't have to look for it."""
    said, begin = board.get("handover", {}).get("text"), read_begin(board["brief"])
    commits = [int(line) for line in (run_git(project, "log", "--format=%ct") or "").split()]
    lines = [f"The team says: {said}" if said else "The team said nothing about its idea yet."]
    lines += [f"{person} also says: {words}" for person, words in list_values(board, "about").items() if words != said]
    if commits:
        old = sum(moment < begin for moment in commits)
        lines.append(f"{len(commits)} commits, from {time.strftime('%d %b %Y', time.localtime(commits[-1]))} to {time.strftime('%d %b %Y', time.localtime(commits[0]))}.")
        if old:
            lines.append(f"{old} of them are older than the hackathon's start. The rules about old code: {board['brief'].get('old_code') or 'unknown, so look them up'}")
    readme = next((path for path in list_project_files(project) if path.as_posix().lower() == "readme.md"), None)
    if readme:
        lines.append("The README begins:\n" + (Path(project) / readme).read_text(encoding="utf-8", errors="replace")[:README_SHOWN])
    if get_phase(board["brief"]) != "build":
        lines.append("Little time is left, so the idea stays as it is. What counts now: it works, the video, the submission.")
    return "\n".join(lines)


def describe_ours(board):
    """For the steps that look for the idea and plan the work."""
    ours = board.get("ours")
    if not ours:
        return ""
    works = "; ".join(item["what"] for item in ours.get("works", [])) or "nothing yet"
    return (
        f"The team began before Allnighter. Its idea: {ours['name']}: {ours['one_line']} For: {ours['user']}. Path: {ours['main_path']}\n"
        f"Works already: {works}. The main path {'works' if ours['runs'] else 'does not work yet'}. Missing: {'; '.join(ours.get('missing', [])) or 'nothing known'}"
    )


def describe_better(board):
    """What the search for ideas has to do when the team has one already."""
    if "ours" not in board:
        return ""
    return describe_ours(board) + (
        f"\nSo the search starts from this idea. One of your 3 must be {board['ours']['name']} under this name, in its best version: a narrower user, a stronger use of what judges score, or the one thing that no rival has. "
        "For another idea, reuse as much of the code as you can. Add to each idea: \"changes\": \"what stays of the code, what changes, and which criterion gains\". "
        "\"hours\" are the hours that are still missing. Recommend another idea only if it wins clearly more than the lost hours cost, and say so honestly if the team's own idea is the best one."
    )
