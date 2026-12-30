"""What a person starts while something runs already. It waits its turn and survives a restart (paused)."""
import json
import secrets
from pathlib import Path

from allnighter.board import read_board, read_rows
from allnighter.hackathon import find_holder, read_tasks
from allnighter.pilot import give_way

MOST_WAITING = 20


def line_file(project):
    return Path(project) / ".allnighter" / "line.json"


def save_line(project, worker):
    path = line_file(project)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(worker.waiting, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def load_line(project, worker):
    """Restore queued items once after restart, paused, dropping tasks that are already done or taken."""
    if getattr(worker, "_line_loaded", False):
        return
    worker._line_loaded = True
    path = line_file(project)
    if not path.is_file():
        return
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(saved, list):
            return
    except (OSError, json.JSONDecodeError):
        return
    kept, dropped = [], []
    for item in saved:
        if not isinstance(item, dict) or not isinstance(item.get("data"), dict):
            continue
        try:
            need_open_task(project, item["data"])
            kept.append({"id": str(item.get("id") or secrets.token_hex(3)), "data": item["data"]})
        except ValueError as error:
            dropped.append({**item["data"], "why": str(error)})
    if kept:
        worker.waiting = kept
        worker.is_paused = True
    if dropped:
        worker.left_out = dropped[-1]
    save_line(project, worker)


def is_busy(worker):
    return bool(worker.job and not worker.job["ended"])


def need_open_task(project, data):
    """The task that somebody chose. A teammate can have finished it meanwhile."""
    if not data.get("task"):
        return
    task = read_tasks(read_board(project)).get(data["task"])
    if not task or task["status"] != "open" or task.get("by_hand"):
        raise ValueError("It isn't open for an agent any more.")
    if holder := find_holder(read_rows(project), data["task"]):
        raise ValueError(f"{holder} is on it already.")


def start_or_wait(project, worker, data, start):
    """Start this now, or put it at the end of the line. start(data) really starts it, and says no with a ValueError. Returns what to tell the person."""
    with worker.turn:
        load_line(project, worker)
        if data.get("what") == "task" and data.get("id"):
            data = {**data, "task": data.get("id")}
        need_open_task(project, data)
        worker.left_out = None  # the person has seen it
        if not is_busy(worker):
            start(data)
            worker.is_paused = False
            return ""
        if data.get("what") != "build" and any(item["data"] == data for item in worker.waiting) or data.get("task") and any(item["data"].get("task") == data["task"] for item in worker.waiting):
            raise ValueError("That waits already. You see it at the bottom of this page.")
        if len(worker.waiting) >= MOST_WAITING:
            raise ValueError(f"{MOST_WAITING} things wait already. Remove one at the bottom of this page first.")
        worker.waiting.append({"id": secrets.token_hex(3), "data": data})
        save_line(project, worker)
        if give_way(project, worker):
            return "It waits its turn. Autopilot finishes its step first, then does this, and goes on."
        return "It waits its turn, and starts by itself. You see the line at the bottom of this page."


def start_next(project, worker, start):
    """Called when something ended. What can't start any more is left out, and the page says why."""
    with worker.turn:
        load_line(project, worker)
        while worker.waiting and not worker.is_paused and not is_busy(worker):
            item = worker.waiting.pop(0)
            save_line(project, worker)
            try:
                need_open_task(project, item["data"])
                start(item["data"])
            except Wait:
                worker.waiting.insert(0, item)
                save_line(project, worker)
                return
            except Exception as error:
                if is_busy(worker):
                    worker.waiting.insert(0, item)
                    save_line(project, worker)
                    return
                worker.left_out = {**item["data"], "why": str(error) or type(error).__name__}


class Wait(ValueError):
    """Not now, but soon: an agent in the chat changes the project."""


def leave_line(worker, item_id, project=None):
    with worker.turn:
        worker.waiting = [item for item in worker.waiting if item["id"] != item_id]
        if project is not None:
            save_line(project, worker)


def describe_line(project, worker, board):
    load_line(project, worker)
    tasks = read_tasks(board) if worker.waiting or worker.left_out else {}

    def show(data):
        return {"what": data.get("what", ""), "task": data.get("task", ""), "title": tasks.get(data.get("task"), {}).get("title", "")}

    return {
        "waiting": [{"id": item["id"], **show(item["data"])} for item in list(worker.waiting)],
        "is_paused": worker.is_paused and bool(worker.waiting),
        "left_out": worker.left_out and {**show(worker.left_out), "why": worker.left_out["why"]},
    }
