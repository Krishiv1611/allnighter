"""Tells a person what only they can do, also when nobody looks at the page: a Windows notification, and one sentence a day from their agent."""
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from allnighter.board import list_values
from allnighter.questions import list_open
from allnighter.settings import read_file, read_settings, write_file, write_settings

COOLDOWN = 2 * 3600
DUE_SOON = 12 * 3600
DAY = 24 * 3600
QUIET_START = 23  # 11 PM
QUIET_END = 8     # 8 AM
APP = "Allnighter"  # Windows shows notifications only from an app that it knows by name

# The words come from agents and web pages, so they never become a part of the script. It reads them from its environment.
SCRIPT = """
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
$toast = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$lines = $toast.GetElementsByTagName('text')
$lines.Item(0).AppendChild($toast.CreateTextNode($env:ALLNIGHTER_TITLE)) > $null
$lines.Item(1).AppendChild($toast.CreateTextNode($env:ALLNIGHTER_TEXT)) > $null
$toast.DocumentElement.SetAttribute('activationType', 'protocol')
$toast.DocumentElement.SetAttribute('launch', $env:ALLNIGHTER_LINK)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:ALLNIGHTER_APP).Show([Windows.UI.Notifications.ToastNotification]::new($toast))
"""


def is_quiet_hour(now, deadline=0):
    """Quiet between 11 PM and 8 AM unless the hackathon deadline is less than 12 hours away."""
    if deadline and 0 < deadline - now < DUE_SOON:
        return False
    hour = datetime.fromtimestamp(now).hour
    return hour >= QUIET_START or hour < QUIET_END


def is_urgent_item(item, now):
    due = item.get("due") or 0
    return bool(item.get("first") or due and due - now <= DUE_SOON)


def list_mine(items, person):
    """What this person can do. Something without an owner is everybody's."""
    return [item for item in items if item.get("person", "") in ("", person)]


def should_remind(items, now, last_sent=0, enabled=True, deadline=0):
    """Return True when a notification should fire right now."""
    if not enabled or now - last_sent < COOLDOWN or is_quiet_hour(now, deadline) or deadline and now > deadline:
        return False
    return any(is_urgent_item(item, now) for item in items)


def state_path(project):
    return Path(project) / ".allnighter" / "reminders.json"


def read_state(project):
    try:
        return json.loads(read_file(state_path(project)) or "{}")
    except json.JSONDecodeError:
        return {}


def remember(project, name, value):
    write_file(state_path(project), json.dumps({**read_state(project), name: value}))


def clean(text, length):
    """One line that Windows can show. A sign that no notification may hold would stop all of it."""
    return "".join(sign if sign.isprintable() else " " for sign in text)[:length]


def show_notification(title, text, link, app=APP):
    """Returns True if Windows took it. A click opens the link."""
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{app}") as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, app)
        words = {"ALLNIGHTER_TITLE": clean(title, 80), "ALLNIGHTER_TEXT": clean(text, 200), "ALLNIGHTER_LINK": link, "ALLNIGHTER_APP": app}
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT], env={**os.environ, **words},
            timeout=20, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def name_item(item):
    return item["text"].split(". Done when:")[0]


def maybe_notify(project, items, person, now=None, deadline=0, address="", notifier=None):
    """items: what waits for people, the most important first. Returns True if a notification went out."""
    now, mine = now or time.time(), list_mine(items, person)
    if not should_remind(mine, now, read_state(project).get("last_notified", 0), read_settings(project)["remind_me"], deadline):
        return False
    top = next(item for item in mine if is_urgent_item(item, now))
    place = f"build/{top['task']}" if top.get("task") and top.get("page") == "build" else top.get("page", "tonight")
    if not (notifier or show_notification)("Allnighter needs you", name_item(top), f"{address}/#/{place}"):
        return False
    remember(project, "last_notified", now)
    return True


def list_alerts(board, person, job, pilot, since):
    """What a person should hear about at once, and only once: an agent asks, or the work has stopped. since: what happened before the app was opened stands on the page."""
    alerts = [{"id": f"question/{question['id']}", "title": "An agent asks you", "text": question["text"], "page": "tonight"} for question in list_open(board) if question["person"] in ("", person)]
    if job and job.get("ended") and job["ended"] > since and job.get("result") == "failed":
        reason = next((line.strip() for line in reversed(job.get("lines", [])) if line.strip()), "")
        alerts.append({"id": f"job/{job['ended']}", "title": "Your agents stopped", "text": reason or "The last step didn't work.", "page": "tonight"})
    if pilot and pilot["state"] == "limit":
        alerts.append({"id": f"limit/{pilot['resets']}", "title": "Autopilot reached its limit for today", "text": "It goes on at midnight. You can raise the limit on the page Now.", "page": "tonight"})
    alerts += [
        {"id": f"yours/{task_id}", "title": "An agent needs your hands", "text": task["title"], "page": f"build/{task_id}"}
        for task_id, task in list_values(board, "task").items() if task.get("given_up", 0) > since and f"result/{task_id}" not in board and task.get("person", "") in ("", person)
    ]
    if trouble := board.get("online_trouble"):
        alerts.append({"id": f"online/{trouble['since']}", "title": "Judges can't open your project", "text": f"{trouble['link']} {trouble['text']}", "page": "check"})
    return alerts


def alert(project, alerts, now=None, deadline=0, address="", notifier=None):
    """One notification for everything that is new. At night it waits until the morning. Returns True if it went out."""
    now, told = now or time.time(), read_state(project).get("told", [])
    new = [item for item in alerts if item["id"] not in told]
    if not new or not read_settings(project)["remind_me"] or is_quiet_hour(now, deadline):
        return False
    title, text = (new[0]["title"], new[0]["text"]) if len(new) == 1 else (f"{len(new)} things need you", "; ".join(item["text"] for item in new))
    if not (notifier or show_notification)(title, text, f"{address}/#/{new[0]['page'] if len(new) == 1 else 'tonight'}"):
        return False
    remember(project, "told", [*told, *(item["id"] for item in new)][-100:])
    return True


def daily_agent_hint(project, list_items, person, now=None):
    """For the agent that a person talks to, at most once a day. list_items is called only when it's time, because it takes a moment."""
    now = now or time.time()
    if not read_settings(project)["remind_me"] or now - read_state(project).get("last_hint", 0) < DAY:
        return ""
    mine = list_mine(list_items(), person)
    if not mine:
        return ""
    remember(project, "last_hint", now)
    return f"Allnighter: at the end of your answer, remind the user in one sentence of what only a person can do next: {clean(name_item(mine[0]), 300)}"


def set_remind_me(project, enabled):
    write_settings(project, {**read_settings(project), "remind_me": bool(enabled)})
