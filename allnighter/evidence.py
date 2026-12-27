"""`allnighter evidence`: real proof that the project works, checked by Python and not by an agent.

- add: a merged pull request, a public page or a file
- run: keep a program running for hours and record what really happened
- confirm: a person read a page or file, and it really shows the claim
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

from allnighter.board import get, list_values, put, read_board
from allnighter.git_tools import stop
from allnighter.github import ask

PULL_REQUEST = re.compile(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)")
SAVE_EVERY = 60  # seconds
HANGS = 60  # seconds that a repeated command may always take


def check_pull_request(project, repository, number):
    pull = ask(project, f"repos/{repository}/pulls/{number}")
    author, merger = pull["user"]["login"], (pull["merged_by"] or {}).get("login", "")
    if not pull["merged"]:
        return False, f"the pull request is {pull['state']}, not merged"
    if author == merger:
        return True, f"merged into {repository}, but by its own author {author}, which judges trust less"
    return True, f"{merger} merged {author}'s pull request into {repository} on {pull['merged_at'][:10]}"


def check_proof(project, proof):
    """Return (what we know, what exactly we checked). None means: it is there, but a person must say if it shows the claim."""
    pull_request = PULL_REQUEST.match(proof)
    if pull_request:
        return check_pull_request(project, pull_request[1], pull_request[2])
    if re.match(r"https?://", proof):
        try:
            answer = httpx.get(proof, timeout=20, follow_redirects=True)
        except httpx.HTTPError as error:
            return False, f"the page can't be reached ({type(error).__name__})"
        return None if answer.status_code < 400 else False, f"the page answered {answer.status_code}"
    root, path = Path(project).resolve(), (Path(project) / proof).resolve()
    if not path.is_file():
        return False, "there is no such link or file"
    if not path.is_relative_to(root) or ".allnighter" in path.relative_to(root).parts:
        raise ValueError("Judges can't open this file. Put it into the project, for example into an evidence folder.")
    return None, f"the file exists (sha256 {hashlib.sha256(path.read_bytes()).hexdigest()[:12]})"


def add(project, claim, proof):
    known, how = check_proof(project, proof)
    evidence_id = secrets.token_hex(3)
    put(project, f"evidence/{evidence_id}", {"claim": claim, "proof": proof, "verified": known is True, "attached": known is None, "how": how, "time": time.time()})
    return evidence_id, known, how


def confirm(project, evidence_id, person):
    """A person says that this page or file really shows the claim."""
    item = get(project, f"evidence/{evidence_id}")
    if not item or not item.get("attached"):
        raise ValueError(f"There is nothing to confirm with the ID {evidence_id}.")
    who = "a person" if person == "me" else person
    put(project, f"evidence/{evidence_id}", {**item, "verified": True, "how": f"{item['how']}, and {who} confirmed that it shows the claim"})


def describe_state(item):
    if item["verified"]:
        return "VERIFIED"
    return "RUNNING" if item.get("running") else "ATTACHED, nobody confirmed it yet" if item.get("attached") else "NOT VERIFIED"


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
        "how": describe_run(run) + ("" if finished else " (still running)"), "time": time.time(), "run": run, "running": not finished,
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
        process, next_start, last_save, before, started = start(command, project, log), 0, 0, time.time(), time.time()
        try:
            while run["active"] < run["planned"]:
                time.sleep(min(tick, max(0.05, run["planned"] - run["active"])))
                now = time.time()
                run["active"] += min(now - before, 3 * tick)  # a longer gap means that the laptop slept
                before = now
                if every and process and process.poll() is None and now - started > max(every, HANGS):
                    stop(process)  # it hangs, and that counts as a failure
                if process and process.poll() is not None:
                    if not every:
                        run["exit_code"] = process.returncode
                        break
                    run["passed" if process.returncode == 0 else "failed"] += 1
                    process, next_start = None, now + every
                if every and process is None and now >= next_start:
                    process, started = start(command, project, log), now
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
    return "\n".join(f"{key}  {describe_state(item)}  {item['claim']}: {item['how']} ({item['proof']})" for key, item in items.items())
