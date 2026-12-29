"""Start the project's own app for a check or a recording, if it isn't running yet.

At 3 AM nobody is there to start it, and a check that fails only for that reason
would cost a whole agent session.
"""
import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryFile
from urllib.parse import urlparse

import httpx

from allnighter.credits import saver
from allnighter.git_tools import stop
from allnighter.settings import find_manager, find_parts, read_package, read_settings
from allnighter.sources import NO_ANSWER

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
        httpx.get(address, timeout=10)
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


@contextmanager
def running(project, address):
    """While this block runs, the address answers. Otherwise it raises NoAnswer and says what to do."""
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
    with saver(project), TemporaryFile() as log:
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
