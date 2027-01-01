"""Start the project's own app for a check or a recording, if it isn't running yet.

At 3 AM nobody is there to start it, and a check that fails only for that reason
would cost a whole agent session.
"""
import os
import re
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryFile
from urllib.parse import urlparse

import httpx

from allnighter.code_version import list_project_files
from allnighter.credits import saver
from allnighter.git_tools import stop
from allnighter.settings import find_manager, find_parts, read_package, read_settings
from allnighter.sources import NO_ANSWER

RELOADS = re.compile(r"\b(dev|develop|watch|nodemon|vite|flask|streamlit|gradio|serve|http\.server)\b|--reload|--debug", re.IGNORECASE)  # these take new code without a new start
START_TIME = 60  # seconds that an app may need until it answers


class NoAnswer(ValueError):
    """The app isn't there. That is a problem of the project, unlike a missing browser."""


def is_local(address):
    """True if only this laptop can open it."""
    parts = urlparse(address)
    return parts.scheme == "file" or parts.hostname in ("localhost", "127.0.0.1", "0.0.0.0", "::1")


def find_online(board):
    """The link that judges open, or ""."""
    demo = (board.get("demo") or {}).get("url", "")
    return board.get("online") or (demo if demo and not is_local(demo) else "")


def answers(address):
    try:
        httpx.get(address, timeout=10, trust_env=not is_local(address))  # a proxy can't reach this laptop
    except NO_ANSWER:
        return False
    return True


def find_start(project):
    """Return (folder, command). The command comes from this laptop's settings or the project's own files, never from the board."""
    chosen = read_settings(project)["start_command"]
    if chosen:
        return Path(project), chosen
    for folder in find_parts(project):
        scripts = read_package(folder).get("scripts", {})
        name = next((name for name in ("dev", "start") if name in scripts), None)
        if name:
            return folder, f"{find_manager(project, folder)} run {name}"
    return None


def find_listener(port):
    """(the process that answers at this port, how many seconds ago it started), or None if nobody can say."""
    try:
        if os.name == "nt":
            lines = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=15).stdout
            process = re.search(rf"^\s*TCP\s+\S+:{port}\s+\S+:0\s+\S+\s+(\d+)", lines, re.MULTILINE)[1]
            ask = f"((Get-Date) - (Get-Process -Id {process}).StartTime).TotalSeconds.ToString([cultureinfo]::InvariantCulture)"
            return process, float(subprocess.run(["powershell", "-NoProfile", "-Command", ask], capture_output=True, text=True, timeout=30).stdout)
        process = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], capture_output=True, text=True, timeout=15).stdout.split()[0]
        parts = re.findall(r"\d+", subprocess.run(["ps", "-o", "etime=", "-p", process], capture_output=True, text=True, timeout=15).stdout)
        return process, sum(int(part) * size for part, size in zip(reversed(parts), (1, 60, 3600, 86400)))
    except (OSError, ValueError, TypeError, IndexError, subprocess.SubprocessError):
        return None


def find_old_server(project, address):
    """The process at this address if it started before our newest code, or "". It would show a product that doesn't exist any more."""
    if not is_local(address) or urlparse(address).scheme == "file" or not answers(address):
        return ""
    found = find_start(project)
    if found is None or RELOADS.search(found[1]) or RELOADS.search(str(read_package(found[0]).get("scripts", {}).get(found[1].rpartition(" ")[2], ""))):
        return ""  # we couldn't start it ourselves, or it takes new code by itself
    listener = find_listener(urlparse(address).port or 80)
    changed = [(Path(project) / name).stat().st_mtime for name in list_project_files(project) if name.suffix.lower() not in (".md", ".txt") and (Path(project) / name).is_file()]
    return listener[0] if listener and changed and time.time() - listener[1] < max(changed) - 2 else ""


@contextmanager
def running(project, address, fresh=False):
    """While this block runs, the address answers. Otherwise it raises NoAnswer and says what to do. fresh: see saver()."""
    if urlparse(address).scheme == "file" or answers(address):
        yield
        return
    if not is_local(address):
        raise NoAnswer(f"nothing answers at {address}. Check your internet, and that the project is still online.")
    found = find_start(project)
    if found is None:
        raise NoAnswer(f'nothing answers at {address}. Start your app, or say how: allnighter on --start "python app.py"')

    folder, command = found
    print(f"  starting the app: {command}...", flush=True)
    with saver(project, fresh), TemporaryFile() as log:
        process = subprocess.Popen(
            command, cwd=folder, shell=True, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
            env={**os.environ, "PORT": str(urlparse(address).port or 80), "BROWSER": "none"},
        )
        try:
            give_up = time.time() + START_TIME
            while not answers(address):
                if process.poll() is not None or time.time() > give_up:
                    log.seek(0)
                    words = log.read().decode("utf-8", errors="replace").strip()[-300:]
                    raise NoAnswer(f'"{command}" was started, but nothing answers at {address}. {words}')
                time.sleep(0.5)
            yield
        finally:
            stop(process)
