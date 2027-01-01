"""`allnighter learn`: what one hackathon taught helps in the next one.

Lessons live in the person's home folder, because every hackathon is a new project.
When a new brief is saved, they are put on its board, so that a team shares them.
"""
import json
import time
from pathlib import Path

from allnighter.board import get, list_values, put
from allnighter.hackathon import one_line, read_tasks
from allnighter.secrets_filter import hide_secrets
from allnighter.settings import write_file

SHOWN = 12  # the newest ones


def lessons_path():
    return Path.home() / ".allnighter" / "lessons.json"


def read_lessons():
    path = lessons_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def share_lessons(project, person):
    lessons = [f"{lesson['text']} ({lesson['hackathon']})" for lesson in read_lessons()[-SHOWN:]]
    if lessons:
        put(project, f"lessons/{person}", lessons)


def add_lesson(project, person, text):
    if not text.strip():
        raise ValueError("Write what you would do differently, in one sentence.")
    name = (get(project, "brief") or {}).get("name") or Path(project).name
    lessons = [*read_lessons(), {"text": hide_secrets(one_line(text, 300)), "hackathon": name, "time": time.time()}]
    path = lessons_path()
    path.parent.mkdir(exist_ok=True)
    write_file(path, json.dumps(lessons, indent=1, ensure_ascii=False))
    share_lessons(project, person)


def list_lessons(board):
    return list(dict.fromkeys(lesson for lessons in list_values(board, "lessons").values() for lesson in lessons))


def describe_end_of_hackathon(board):
    """Facts from which a person or an agent can learn something."""
    from allnighter.judge import find_place  # it loads much, and only this needs it

    tasks, evidence = read_tasks(board).values(), list_values(board, "evidence").values()
    ranking = board.get("ranking") or {}
    set_aside = [task["title"] for task in tasks if task["status"] == "open" and task.get("by_hand") and "Two tries" in task.get("notes", "")]
    lines = [
        f"- {sum(task['status'] == 'done' for task in tasks)} of {len(tasks)} tasks were finished, and {sum(item['verified'] for item in evidence)} of {len(evidence)} proofs were verified.",
        f"- Our own estimate was place {' of '.join(map(str, find_place(ranking)))}." if ranking else "",
        f"- Agents couldn't finish: {'; '.join(set_aside)}" if set_aside else "",
        *(f"- Never repaired: {one_line(problem)}" for problem in (board.get("check") or {}).get("problems", [])[:3]),
    ]
    return "\n".join(filter(None, lines))
