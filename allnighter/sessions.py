"""A list of what the agents did on this laptop: which step, for how long, with how many tokens, and what came out.

The daily limit of Autopilot counts from it, and the page Activity shows it. It's a file with one JSON line for each
session, so two programs can add to it at the same moment. It stays on this laptop.
"""
import json
import time
from pathlib import Path

from allnighter.secrets_filter import hide_secrets

KEPT_DAYS = 14  # that the page shows
SHOWN = 60  # sessions in its list
RESULTS = ("done", "nothing", "failed", "limit", "stopped")  # "nothing": it ended without a change, so its tokens were wasted


def sessions_path(project):
    return Path(project) / ".allnighter" / "sessions.jsonl"


def note_session(project, step, agent, tokens, minutes=0, title="", said="", result="done"):
    line = {"time": time.time(), "step": step or "other", "agent": agent, "tokens": int(tokens), "minutes": round(minutes, 1), "title": hide_secrets(title)[:200], "said": hide_secrets(said)[:300], "result": result}
    path = sessions_path(project)
    path.parent.mkdir(exist_ok=True)
    with open(path, "a", encoding="utf-8") as file:
        file.write(json.dumps(line, ensure_ascii=False) + "\n")


def read_sessions(project, since=0):
    """The oldest first. A line that was cut off, for example by a crash, is left out."""
    path, found = sessions_path(project), []
    if not path.exists():
        return found
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            session = json.loads(line)
            if session["time"] >= since:
                found.append(session)
        except (ValueError, KeyError, TypeError):
            continue
    return found


def find_midnight(now=None, days=0):
    """When this day began here, or the one `days` later. A day can have 23 or 25 hours, so Python's calendar counts."""
    today = time.localtime(now or time.time())
    return time.mktime((today.tm_year, today.tm_mon, today.tm_mday + days, 0, 0, 0, 0, 0, -1))


def count_today(project):
    return sum(session["tokens"] for session in read_sessions(project, find_midnight()))


def describe_sessions(project):
    """For the page Activity: each day, each step, and the newest sessions."""
    first = find_midnight(days=1 - KEPT_DAYS)
    sessions = read_sessions(project, first)
    days = [{"time": find_midnight(days=number + 1 - KEPT_DAYS), "tokens": 0} for number in range(KEPT_DAYS)]
    steps = {}
    for session in sessions:
        day = next(day for day in reversed(days) if session["time"] >= day["time"])
        day["tokens"] += session["tokens"]
        step = steps.setdefault(session["step"], {"step": session["step"], "tokens": 0, "sessions": 0, "minutes": 0, "wasted": 0})
        step["tokens"] += session["tokens"]
        step["sessions"] += 1
        step["minutes"] += session["minutes"]
        step["wasted"] += session["tokens"] if session["result"] != "done" else 0
    return {
        "today": sum(session["tokens"] for session in sessions if session["time"] >= find_midnight()),
        "total": sum(session["tokens"] for session in sessions), "count": len(sessions), "wasted": sum(step["wasted"] for step in steps.values()),
        "days": days, "steps": sorted(steps.values(), key=lambda step: step["tokens"], reverse=True), "newest": sessions[::-1][:SHOWN],
    }
