"""Tells a person what only they can do, also when nobody looks at the page: a Windows notification, and one sentence a day from their agent."""
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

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


def remember(project, name, now):
    write_file(state_path(project), json.dumps({**read_state(project), name: now}))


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
