"""`allnighter evidence`: real proof that the project works, checked by Python and not by an agent.

- add: a merged pull request, a public page or a file
- run: keep a program running for hours and record what really happened
"""
import hashlib
import os
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path

import httpx

from allnighter.board import list_values, put, read_board
from allnighter.git_tools import stop
from allnighter.github import ask

PULL_REQUEST = re.compile(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)")
SAVE_EVERY = 60  # seconds


def check_pull_request(project, repository, number):
    pull = ask(project, f"repos/{repository}/pulls/{number}")
    author, merger = pull["user"]["login"], (pull["merged_by"] or {}).get("login", "")
    if not pull["merged"]:
        return False, f"the pull request is {pull['state']}, not merged"
    if author == merger:
        return True, f"merged into {repository}, but by its own author {author}, which judges trust less"
    return True, f"{merger} merged {author}'s pull request into {repository} on {pull['merged_at'][:10]}"


def check_proof(project, proof):
    """Return (is it verified?, what exactly we checked)."""
    pull_request = PULL_REQUEST.match(proof)
    if pull_request:
        return check_pull_request(project, pull_request[1], pull_request[2])
    if re.match(r"https?://", proof):
        try:
            answer = httpx.get(proof, timeout=20, follow_redirects=True)
        except httpx.HTTPError as error:
            return False, f"the page can't be reached ({type(error).__name__})"
        works = answer.status_code < 400
        return works, f"the page answered {answer.status_code}. Only the link was checked, not what it says"
    path = Path(project) / proof
    if path.is_file():
        code = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        return True, f"the file exists (sha256 {code}). Only that was checked, not what it says"
    return False, "there is no such link or file"


def add(project, claim, proof):
    verified, how = check_proof(project, proof)
    evidence_id = secrets.token_hex(3)
    put(project, f"evidence/{evidence_id}", {"claim": claim, "proof": proof, "verified": verified, "how": how, "time": time.time()})
    return evidence_id, verified, how


# ---------- Long runs ----------

def describe_run(run):
    hours = f"{run['active'] / 3600:.1f} hours" if run["active"] >= 3600 else f"{run['active'] / 60:.1f} minutes"
    if run["every"]:
        return f"{run['passed']} of {run['passed'] + run['failed']} runs passed in {hours}"
    if run["exit_code"] is None:
        return f"ran for {hours} without stopping"
    return f"stopped by itself after {hours} with exit code {run['exit_code']}"


def save_run(project, evidence_id, claim, run, log, finished):
    # A long run counts when it lasted as long as promised. Repeated runs count when none failed.
    lasted = run["active"] >= run["planned"] * 0.99
    fine = run["failed"] == 0 and run["passed"] > 0 if run["every"] else run["exit_code"] in (None, 0)
    put(project, f"evidence/{evidence_id}", {
        "claim": claim, "proof": log.relative_to(project).as_posix(), "verified": finished and lasted and fine,
        "how": describe_run(run) + ("" if finished else " (still running)"), "time": time.time(), "run": run,
    })


def start(command, project, log):
    program = shutil.which(command[0])
    if program is None:
        raise ValueError(f"{command[0]} wasn't found.")
    return subprocess.Popen(
        [program, *command[1:]], cwd=project, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
    )


def run_long(project, claim, command, hours, every=0):
    """Run a command for hours, or again every few seconds, and record what happened.

    Time when the laptop slept isn't counted: only the ticks that we really saw.
    """
    tick = min(5, every or 5)  # seconds between two looks
    evidence_id = secrets.token_hex(3)
    log_path = Path(project) / ".allnighter" / "evidence" / f"{evidence_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    run = {"command": " ".join(command), "every": every, "planned": hours * 3600, "active": 0, "passed": 0, "failed": 0, "exit_code": None, "started": time.time()}
    print(f"Evidence {evidence_id}: running for {hours} hours. Keep this window open and the laptop awake.\nLog: {log_path}", flush=True)

    with open(log_path, "ab") as log:
        process, next_start, last_save, before = start(command, project, log), 0, 0, time.time()
        try:
            while run["active"] < run["planned"]:
                time.sleep(min(tick, max(0.05, run["planned"] - run["active"])))
                now = time.time()
                run["active"] += min(now - before, 3 * tick)  # a longer gap means that the laptop slept
                before = now
                if process and process.poll() is not None:
                    if not every:
                        run["exit_code"] = process.returncode
                        break
                    run["passed" if process.returncode == 0 else "failed"] += 1
                    process, next_start = None, now + every
                if every and process is None and now >= next_start:
                    process = start(command, project, log)
                if now - last_save > SAVE_EVERY:
                    save_run(project, evidence_id, claim, run, log_path, finished=False)
                    last_save = now
        finally:  # also after Ctrl+C, so an honest record stays
            if process and process.poll() is None:
                stop(process)
            save_run(project, evidence_id, claim, run, log_path, finished=True)
    return evidence_id, describe_run(run)


def describe_evidence(project):
    items = list_values(read_board(project), "evidence")
    if not items:
        return "No evidence yet."
    return "\n".join(f"{key}  {'VERIFIED' if item['verified'] else 'NOT VERIFIED'}  {item['claim']}: {item['how']} ({item['proof']})" for key, item in items.items())
