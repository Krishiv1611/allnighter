"""Gentle reminders for tasks that only a person can do (part B4)."""
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from allnighter.settings import read_settings, write_settings

COOLDOWN = 2 * 3600
DUE_SOON = 12 * 3600
DAY = 24 * 3600
QUIET_START = 23  # 11 PM
QUIET_END = 8     # 8 AM


def is_quiet_hour(now, deadline=0):
    """Quiet between 11 PM and 8 AM unless the hackathon deadline is less than 12 hours away."""
    if deadline and 0 < deadline - now < DUE_SOON:
        return False
    hour = datetime.fromtimestamp(now).hour
    return hour >= QUIET_START or hour < QUIET_END


def is_urgent_item(item, now):
    if item.get("first"):
        return True
    due = item.get("due") or 0
    return bool(due and due - now <= DUE_SOON)


def should_remind(items, now, last_sent=0, enabled=True, deadline=0):
    """Return True when a notification should fire right now."""
    if not enabled or not items:
        return False
    if last_sent and now - last_sent < COOLDOWN:
        return False
    if is_quiet_hour(now, deadline):
        return False
    return any(is_urgent_item(item, now) for item in items)


def pick_top_reminder(items, person):
    mine = [item for item in items if item.get("person") in ("", person)]
    return mine[0] if mine else None


def _state_path(project):
    return Path(project) / ".allnighter" / "reminders.json"


def _read_state(project):
    path = _state_path(project)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _write_state(project, state):
    path = _state_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state), encoding="utf-8")


def send_windows_toast(title, body):
    """Best-effort Windows notification; silently returns False on non-Windows or headless systems."""
    if sys.platform != "win32":
        return False
    safe_title = title.replace("'", "''")[:80]
    safe_body = body.replace("'", "''")[:200]
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        f"$t.GetElementsByTagName('text').Item(0).AppendChild($t.CreateTextNode('{safe_title}')) > $null;"
        f"$t.GetElementsByTagName('text').Item(1).AppendChild($t.CreateTextNode('{safe_body}')) > $null;"
        "$n = [Windows.UI.Notifications.ToastNotification]::new($t);"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Allnighter').Show($n)"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", script], check=False, timeout=5, capture_output=True)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def maybe_notify(project, items, person, now=None, deadline=0, notifier=send_windows_toast):
    now = time.time() if now is None else now
    settings = read_settings(project)
    enabled = settings.get("remind_me", True)
    state = _read_state(project)
    mine = [item for item in items if item.get("person") in ("", person)]
    if not should_remind(mine, now, last_sent=state.get("last_notified", 0), enabled=enabled, deadline=deadline):
        return False
    top = mine[0]
    notifier("Allnighter: Needs you", top["text"].split(". Done when:")[0])
    state["last_notified"] = now
    _write_state(project, state)
    return True


def daily_agent_hint(project, items, person, now=None):
    """At most once a day, return one sentence naming the person's most important open item."""
    now = time.time() if now is None else now
    state = _read_state(project)
    if state.get("last_hint") and now - state["last_hint"] < DAY:
        return ""
    top = pick_top_reminder(items, person)
    if not top:
        return ""
    state["last_hint"] = now
    _write_state(project, state)
    return f"Reminder: your top open item is {top['text'].split('. Done when:')[0]}."


def set_remind_me(project, enabled):
    write_settings(project, {**read_settings(project), "remind_me": bool(enabled)})
