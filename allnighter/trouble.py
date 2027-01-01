"""Why the work on this laptop stops, in words that a person understands, and when only a person can help.

An agent's program isn't always right about it: Antigravity says "not logged in" also if its server didn't answer for ten
seconds. So we look first whether the internet is there, and ask a person only when the same trouble stays.
What is noted here stays on this laptop.
"""
import json
import os
import re
import shutil
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from allnighter.settings import read_file, write_file

SIGNS = {  # the first that fits counts
    "limit": r"(usage|session|weekly|rate).?limit|hit your .{0,20}limit|limit reached|out of .{0,20}usage|quota|credit balance|too many requests"
             r"|resource.?exhausted|(error|status)\W{1,5}429",
    "disk": r"no space left|disk (is )?full|ENOSPC|not enough space on the disk",
    "model": r"invalid model|unknown model|model .{0,80}(not found|not exist|not supported|not available)|not supported for model",
    "network": r"TLS handshake|network error|ENOTFOUND|ETIMEDOUT|ECONNRE|getaddrinfo|fetch failed|unable to connect|connection (error|refused|reset|timed out)",
    "sign_in": r"authentication (required|failed|error)|not (logged|signed) in|(log|sign) ?in again|please (run|use) .{0,20}login|invalid (api|x-api).?key|oauth token|(error|status)\W{1,5}401",
}
SIGNS = {kind: re.compile(sign, re.IGNORECASE) for kind, sign in SIGNS.items()}
TEXTS = {
    "limit": "{name} has used up its limit for now.",
    "disk": "The disk of this laptop is full, so {name} couldn't save anything.",
    "model": "{name} refused the model or the effort that is chosen for it.",
    "network": "{name} couldn't reach its server. It is tried again in a few minutes.",
    "sign_in": "{name} says that nobody is signed in.",
}
STAYS = 3  # failures in a row. Fewer can be a server that was slow for a moment
LOW_DISK, NO_DISK = 3, 0.5  # GB. Below the second, the database itself is in danger, so nothing new begins
SOME_PAGE = "https://github.com"


def find_trouble(output):
    """One of SIGNS, or "". Only the end of the output says why it ended."""
    kind = next((kind for kind, sign in SIGNS.items() if sign.search(output[-2000:])), "")
    return "network" if kind == "sign_in" and not has_internet() else kind


def has_internet():
    try:
        urlopen(SOME_PAGE, timeout=8).close()
    except HTTPError:
        return True  # it answered
    except (URLError, OSError):
        return False
    return True


def say_trouble(kind, name):
    return TEXTS[kind].format(name=name) if kind in TEXTS else ""


def find_file(project):
    return Path(project) / ".allnighter" / "trouble.json"


def read_troubles(project):
    """{agent: {"kind", "since", "tries"}}, only of agents that didn't work the last time."""
    try:
        return json.loads(read_file(find_file(project)) or "{}")
    except json.JSONDecodeError:
        return {}


def note_trouble(project, agent, kind):
    """After each session. "" means that it worked, or ended for a reason that has nothing to do with the agent's program."""
    troubles = read_troubles(project)
    old = troubles.pop(agent, None)
    if kind:
        is_same = old and old["kind"] == kind
        troubles[agent] = {"kind": kind, "since": old["since"] if is_same else time.time(), "tries": old["tries"] + 1 if is_same else 1}
    if kind or old:
        write_file(find_file(project), json.dumps(troubles))


def measure_disk(project):
    """Free GB."""
    return shutil.disk_usage(project).free / 1024 ** 3


def find_blockers(project, names):
    """What only the person at this laptop can repair, in the form of find_waiting. names: {agent: name} of the agents that work here."""
    blockers, free = [], measure_disk(project)
    if free < LOW_DISK:
        text = "Your agents wait until there is room." if free < NO_DISK else "Builds and your plan's database can break when it is full."
        blockers.append({"id": f"disk/{time.strftime('%d %b')}", "page": "tonight", "link": "ms-settings:storagesense" if os.name == "nt" else "", "text": f"Make room on this laptop, only {free:.1f} GB are free", "more": f"{text} 10 GB are enough."})
    for agent, trouble in read_troubles(project).items():
        if agent in names and trouble["tries"] >= STAYS and trouble["kind"] in ("sign_in", "model"):
            todo = f"Sign in to {names[agent]} again" if trouble["kind"] == "sign_in" else f"Choose another model for {names[agent]}"
            blockers.append({"id": f"{agent}/{trouble['kind']}/{trouble['since']:.0f}", "page": "agents" if trouble["kind"] == "sign_in" else "settings", "agent": agent if trouble["kind"] == "sign_in" else "",
                             "text": todo, "more": f"{say_trouble(trouble['kind'], names[agent])} Your other agents go on meanwhile, and it is used again as soon as it works."})
    return [{"task": "", "person": "", "minutes": 2, "until": "", "due": 0, "first": True, "urgent": True, **blocker} for blocker in blockers]
