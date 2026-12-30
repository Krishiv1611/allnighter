"""Work that takes minutes or hours and was started on the page. One job at a time, as programs of their own."""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from allnighter.board import release, say_stopped
from allnighter.git_tools import DETACHED, stop
from allnighter.hack_commands import get_person

SHOWN_LINES = 80


class Worker:
    def __init__(self, project, log="job.log", beside=""):
        self.project = Path(project)
        self.log = self.project / ".allnighter" / log
        self.beside = beside  # "chat" or "research" go on next to a step. Empty: it does the step, and the plan waits for it
        self.lock = threading.Lock()
        self.process = None
        self.job = None  # {"name", "started", "ended", "result"}
        # What the person started meanwhile, see waiting_line.py
        self.turn, self.waiting, self.is_paused, self.left_out = threading.RLock(), [], False, None
        self.on_end = lambda: None

    def start(self, name, commands, if_unfinished=None):
        """Run these `allnighter` commands one after another. The next one starts only if the last one worked. if_unfinished: what to do if one didn't."""
        with self.lock:
            if self.job and not self.job["ended"]:
                raise ValueError("Something is already running. Wait for it, or stop it first.")
            self.log.parent.mkdir(exist_ok=True)
            self.log.write_text("", encoding="utf-8")  # first, because the page reads it as soon as there is a job
            self.job = {"name": name, "started": time.time(), "ended": None, "result": ""}
        threading.Thread(target=self.run, args=[self.job, commands, if_unfinished], daemon=True).start()

    def run(self, job, commands, if_unfinished=None):
        environment = {**os.environ, "PYTHONUNBUFFERED": "1"}
        result = "failed"  # also if a program can't even start
        try:
            for arguments in commands:
                with open(self.log, "ab") as log, self.lock:
                    if job["result"] == "stopped":
                        return
                    # -P ignores files in the user's project that have the same name as one of Python's.
                    self.process = subprocess.Popen(
                        [sys.executable, "-P", "-m", "allnighter.cli", *arguments], cwd=self.project, env=environment,
                        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **DETACHED,
                    )
                if self.process.wait() != 0:
                    return
            result = "finished"
        finally:
            job["result"] = job["result"] or result
            job["ended"] = time.time()
            if if_unfinished and job["result"] != "finished":
                if_unfinished()
            self.on_end()

    def stop(self):
        self.is_paused = True  # nothing may begin by itself after somebody said stop, or while the app closes
        with self.lock:
            if self.job and not self.job["ended"]:
                self.job["result"] = "stopped"
                if self.process and self.process.poll() is None:
                    stop(self.process)
                person = get_person(self.project)
                if not self.beside:
                    release(self.project, f"{person}/", self.job["started"])  # the stopped agent can't do it
                # If another window of this agent is open, it soon shows up again.
                say_stopped(self.project, person, self.job["started"], self.is_ours)

    def is_ours(self, who):
        """Is this one of the agents that we started? who: "claude" for a step, or such as "claude+chat" and "claude+research-1a2b"."""
        what = who.partition("+")[2].partition("-")[0]
        return what == self.beside or what == "scout" and not self.beside

    def describe(self):
        if self.job is None:
            return None
        lines = self.log.read_text(encoding="utf-8", errors="replace").splitlines()[-SHOWN_LINES:]
        return {**self.job, "lines": [line[:400] for line in lines]}
