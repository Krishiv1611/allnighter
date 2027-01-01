"""`allnighter evidence`: real proof that the project works, checked by Python and not by an agent.

- plan: choose the proof that would convince these judges (evidence_plan.py)
- add: a merged pull request, a public page or a file
- measure: run a benchmark once. Every number of the claim must stand in its output
- run: keep a program running for hours and record what really happened
- confirm: a person read a page or file, and it really shows the claim

Results of `measure` and `run` become a file in the folder "evidence", because a judge must be able to open them.
"""
import hashlib
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path

import httpx

from allnighter.board import get, list_values, put, read_board
from allnighter.code_version import run_git
from allnighter.competitors import get_own_name
from allnighter.credits import saver
from allnighter.git_tools import DETACHED, keep_awake, stop
from allnighter.github import ask
from allnighter.proof_kinds import get_kind
from allnighter.hackathon import add_tasks, finish_task, read_begin, read_tasks
from allnighter.secrets_filter import hide_secrets
from allnighter.sources import NO_ANSWER

PULL_REQUEST = re.compile(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
LASTED = re.compile(rf"({NUMBER.pattern})[\s-]*(day|hour|minute)", re.IGNORECASE)  # shortcut: "six hours" in words isn't noticed, add words if somebody writes them
IN_HOURS = {"day": 24, "hour": 1, "minute": 1 / 60}
LONGEST = 10  # hours. shortcut: also for a server that is never switched off, make it a setting when a team has one
SAVE_EVERY = 60  # seconds
HANGS = 60  # seconds that a repeated command may always take
ENOUGH = 0.9  # of repeated runs must pass. The number of failures is always shown
SILENT = 15 * 60  # seconds without a sign of life, after which a run has ended without saying so
MEASURE_TIMEOUT = 40 * 60  # seconds
SHOWN_LINES = 40  # of the output in a report
MAX_REPAIRS = 2  # of the same run by agents. After that, a person must look at it


# ---------- One piece of evidence ----------

RESULT = re.compile(
    r"\d[\d,.]*\s?(?:%|percent\b|x\b|times\b|ms\b|seconds\b|minutes\b|hours\b|users\b|people\b|parents\b|students\b|patients\b|customers\b|tests\b|requests\b"
    r"|runs\b|merged\b|pull requests\b|files\b|documents\b)", re.IGNORECASE)


IS_ERROR = re.compile(r"(?:Traceback \(most|[\w.]*(?:Error|Exception)(?::|$))")


def find_unproven_numbers(project, *texts):
    """Results in our own words that no recorded proof contains. Only a hint, because "a 3 minute video" is no result."""
    known = "\n".join(f"{item['claim']} {item['how']}" for item in list_values(read_board(project), "evidence").values() if item["verified"] or item.get("attached"))
    for path in (Path(project) / "evidence").glob("*"):
        if path.suffix in (".md", ".txt", ".csv", ".log", ".json"):
            known += "\n" + path.read_text(encoding="utf-8", errors="replace")
    known = re.sub(r"(?m)^- (?:Code|Finished|Command):.*$|\d{4}-\d\d-\d\d\S*|\b\d\d?:\d\d(?::\d\d)?\b", "", known)  # a date is no result
    numbers = {number.strip(".,") for number in re.findall(r"\d[\d,.]*", known)}
    found = [match[0] for text in texts for match in RESULT.finditer(text) if re.match(r"[\d,.]+", match[0])[0].strip(".,") not in numbers]
    return list(dict.fromkeys(" ".join(words.split()) for words in found))[:10]


def check_pull_request(project, repository, number):
    pull = ask(project, f"repos/{repository}/pulls/{number}")
    author, merger = pull["user"]["login"], (pull["merged_by"] or {}).get("login", "")
    if not pull["merged"]:
        return False, f"the pull request is {pull['state']}, not merged"
    if repository.lower() == get_own_name(project):
        return False, "it was merged into our own repository, so it says nothing about strangers"
    board = read_board(project)
    if author.lower() not in {name.lower() for name in list_values(board, "person")}:
        return None, f"{merger} merged it on {pull['merged_at'][:10]}, but its author {author} isn't somebody we know. A person must say that this is our work"
    if "brief" in board and datetime.fromisoformat(pull["merged_at"]).timestamp() < read_begin(board["brief"]):
        return None, f"it was merged on {pull['merged_at'][:10]}, before the hackathon began. A person must say if it counts"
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
        except NO_ANSWER as error:
            return False, f"the page can't be reached ({type(error).__name__})"
        return None if answer.status_code < 400 else False, f"the page answered {answer.status_code}"
    root, path = Path(project).resolve(), (Path(project) / proof).resolve()
    if not path.is_file():
        return False, "there is no such link or file"
    if not path.is_relative_to(root) or ".allnighter" in path.relative_to(root).parts:
        raise ValueError("Judges can't open this file. Put it into the project, for example into an evidence folder.")
    return None, f"the file exists (sha256 {hashlib.sha256(path.read_bytes()).hexdigest()[:12]})"


def find_file(project, proof):
    """The file of the project that this proof names, or None. A teammate can have written the name, so it must never lead out of the project."""
    root = Path(project).resolve()
    with suppress(OSError, ValueError):  # words that can't be a file's name
        path = (root / proof).resolve()
        if path.is_file() and path.is_relative_to(root) and not {".allnighter", ".git"} & {*path.relative_to(root).parts}:
            return path
    return None


def find_task(project, task_id):
    """What to save about the task that this proof belongs to."""
    if not task_id:
        return {}
    task = read_tasks(read_board(project)).get(task_id)
    if task is None:
        raise ValueError(f"There is no task {task_id}.")
    return {"task": task_id, **({"kind": task["proof_kind"]} if task.get("proof_kind") else {})}


def finish(project, belongs, how):
    """The proof is there, so nobody has to finish its task by hand."""
    task_id = belongs.get("task")
    if task_id and read_tasks(read_board(project))[task_id]["status"] == "open":
        finish_task(project, task_id, how)


def add(project, claim, proof, task_id=""):
    if not claim.strip() or not proof.strip():
        raise ValueError("Say what it shows, and where a judge can see it: a link or a file.")
    belongs = find_task(project, task_id)
    known, how = check_proof(project, proof)
    evidence_id = secrets.token_hex(3)
    put(project, f"evidence/{evidence_id}", {
        "claim": claim, "proof": proof, "verified": known is True, "attached": known is None, "how": how, "time": time.time(), **belongs,
    })
    if known is not False:
        finish(project, belongs, how)
    return evidence_id, known, how


def confirm(project, evidence_id, person):
    """A person says that this page or file really shows the claim."""
    item = get(project, f"evidence/{evidence_id}")
    if not item or not item.get("attached"):
        raise ValueError(f"There is nothing to confirm with the ID {evidence_id}.")
    who = "a person" if person == "me" else person
    put(project, f"evidence/{evidence_id}", {
        **item, "verified": True, "how": f"{item['how']}, and {who} confirmed that it shows the claim", "time": time.time(),
    })


def is_running(item):
    """A laptop that was switched off can't say that its run ended."""
    return bool(item.get("running")) and time.time() - item["time"] < SILENT


def describe_state(item):
    if item["verified"]:
        return "MEASURED by our own program" if item.get("measured") else "VERIFIED"
    return "RUNNING" if is_running(item) else "ATTACHED, nobody confirmed it yet" if item.get("attached") else "NOT VERIFIED"


def describe_evidence(project):
    items = list_values(read_board(project), "evidence")
    if not items:
        return "No evidence yet."
    return "\n".join(f"{key}  {describe_state(item)}  {item['claim']}: {item['how']} ({item['proof']})" for key, item in items.items())


# ---------- Reports ----------

def write_report(project, evidence_id, claim, command, how, output):
    """Returns the path. The folder is a normal part of the project, so the report is published with it."""
    words = "-".join(re.findall(r"[a-z0-9]+", claim.lower()))[:50].strip("-") or "result"
    path = Path(project) / "evidence" / f"{words}-{evidence_id}.md"
    path.parent.mkdir(exist_ok=True)
    commit = (run_git(project, "rev-parse", "--short", "HEAD") or "").strip() or "none"
    changed = " with changes that weren't committed" if (run_git(project, "status", "--porcelain") or "").strip() else ""
    lines = "\n".join(output.splitlines()[-SHOWN_LINES:]).replace("```", "'''")
    path.write_text(hide_secrets("\n".join([
        f"# {claim}", "", f"**Result:** {how}", "",
        f"- Command: `{command}`", f"- Code: commit {commit}{changed}", f"- Finished: {time.strftime('%d %B %Y, %H:%M %z')}", "",
        "Allnighter recorded this by itself. The last lines of the output:", "", "```text", lines, "```", "",
    ])), encoding="utf-8")
    return path.relative_to(project).as_posix()


def start(command, project, output):
    program = shutil.which(command[0])
    if program is None:
        raise ValueError(f"{command[0]} wasn't found.")
    return subprocess.Popen(
        [program, *command[1:]], cwd=project, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
    )


# ---------- One measurement ----------

def list_numbers(text):
    return {number.replace(",", "") for number in NUMBER.findall(text)}


def measure(project, claim, command, task_id=""):
    """Run a benchmark once. The claim may only use numbers that the program printed."""
    if get_kind({"claim": claim, "proof": ""}) in ("users", "expert"):
        raise ValueError("No program can measure that people used it or checked it. Save what shows it, such as a form's answers or a photo, and a person confirms it: allnighter evidence add \"<claim>\" <file or link>")
    if len(command) > 1 and command[1] in ("-c", "-e", "--eval") or command[0] in ("echo", "printf"):
        raise ValueError("Judges open this report, so the measurement must be a program in the project that really runs the product, and no line typed here.")
    project, belongs = Path(project), find_task(project, task_id)
    with saver(project, fresh=True):  # a saved answer would measure nothing
        return measure_now(project, claim, command, belongs)


def measure_now(project, claim, command, belongs):
    process = start(command, project, subprocess.PIPE)
    try:
        output = process.communicate(timeout=MEASURE_TIMEOUT)[0].decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        stop(process)
        raise ValueError(f"The measurement took more than {MEASURE_TIMEOUT // 60} minutes. Make it smaller, or use: allnighter evidence run")
    if process.returncode != 0:
        raise ValueError(f"The measurement failed with exit code {process.returncode}, so nothing was saved. {hide_secrets(output[-500:].strip())}")
    invented = list_numbers(claim) - list_numbers(output)
    if invented:
        raise ValueError(
            f"The claim says {', '.join(sorted(invented))}, but the program didn't print that. "
            "Use its real result, or let it print every number of the claim."
        )
    last = next((line.strip() for line in reversed(output.splitlines()) if line.strip()), "")
    if IS_ERROR.match(last):
        raise ValueError(f"The program ended with an error, although its exit code is 0, so nothing was saved: {hide_secrets(last[:300])}. Repair it, and let its last line say the result.")
    same = (name for name, item in list_values(read_board(project), "evidence").items() if item.get("measured") and item["claim"] == claim)
    evidence_id = next(same, "") or secrets.token_hex(3)  # the same claim measured again replaces its old result
    how = f"measured on {time.strftime('%d %B')}: {last[:200]}"
    report = write_report(project, evidence_id, claim, " ".join(command), how, output)
    put(project, f"evidence/{evidence_id}", {"claim": claim, "proof": report, "verified": True, "measured": True, "how": how, "time": time.time(), **belongs})
    finish(project, belongs, how)
    return evidence_id, how


# ---------- Long runs ----------

def describe_run(run):
    hours = f"{run['active'] / 3600:.1f} hours" if run["active"] >= 3600 else f"{run['active'] / 60:.1f} minutes"
    if run["every"]:
        return f"{run['passed']} of {run['passed'] + run['failed']} runs passed in {hours}"
    if run["stopped"]:
        return f"stopped by a person after {hours}"
    if run["exit_code"] is None:
        return f"ran for {hours} without stopping"
    return f"stopped by itself after {hours} with exit code {run['exit_code']}"


def save_run(project, evidence_id, claim, run, log, belongs, finished):
    """A long run counts when it lasted as long as promised. Repeated runs count when almost all passed."""
    lasted = run["active"] >= run["planned"] * 0.99
    total = run["passed"] + run["failed"]
    fine = total > 0 and run["passed"] >= ENOUGH * total if run["every"] else run["exit_code"] in (None, 0)
    how = describe_run(run) + ("" if finished else " (still running)")
    output = log.read_text(encoding="utf-8", errors="replace") if finished else ""
    proof = write_report(project, evidence_id, claim, run["command"], how, output) if finished else log.relative_to(project).as_posix()
    put(project, f"evidence/{evidence_id}", {
        "claim": claim, "proof": proof, "verified": finished and lasted and fine, "how": how, "time": time.time(), "run": run, "running": not finished, **belongs,
    })
    if finished and not run["stopped"] and not (lasted and fine):
        ask_for_repair(project, claim, how, output)


def ask_for_repair(project, claim, how, output):
    """A run that failed becomes a task. "It failed after 2 hours, and we fixed that" is a good story."""
    title = f"Repair what stopped the long run: {claim}"
    tries = sum(task["title"] == title for task in read_tasks(read_board(project)).values())
    add_tasks(project, [{
        "title": title, "done_when": "The cause is fixed, and the same run was started again", "kind": "fix", "by_hand": tries >= MAX_REPAIRS,
        "notes": f"It {how}. Last output: {hide_secrets(output[-600:].strip())}",
    }])


def get_stop_file(project, evidence_id):
    return Path(project) / ".allnighter" / "evidence" / f"{evidence_id}.stop"


def stop_run(project, evidence_id):
    """Ask a run on this laptop to end. It still saves what happened."""
    item = get(project, f"evidence/{evidence_id}")
    if not item or not is_running(item):
        raise ValueError(f"No run with the ID {evidence_id} is going on.")
    if not (Path(project) / item["proof"]).is_file():
        raise ValueError("This run is on a teammate's laptop. Only they can stop it.")
    get_stop_file(project, evidence_id).touch()


def start_in_background(project, arguments):
    """Start `allnighter evidence run ...` as a program of its own, which goes on when the agent or the terminal ends."""
    log_path = Path(project) / ".allnighter" / "evidence" / "background.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "wb") as log:
        process = subprocess.Popen(
            [sys.executable, "-P", "-m", "allnighter.cli", "evidence", "run", *arguments], cwd=project,
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **DETACHED,
        )
    text = ""
    for _ in range(100):  # wait until it says that it started
        time.sleep(0.2)
        text = log_path.read_text(encoding="utf-8", errors="replace").strip()
        if "running for" in text or process.poll() is not None:
            break
    if "running for" not in text:
        raise ValueError(f"The run didn't start. {text[-500:]}")
    return text


def check_time(claim, hours):
    """A run of a minute can't show that something works for 6 hours, and no laptop stays on for days."""
    if hours > LONGEST:
        raise ValueError(f"A run lasts at most {LONGEST} hours at a time, because nobody can leave a laptop on for longer. Do several shorter runs on different days, and add up what they really did.")
    for number, unit in LASTED.findall(claim):
        claimed = float(number.replace(",", "")) * IN_HOURS[unit.lower()]
        if claimed * 0.99 > hours:  # as in save_run
            raise ValueError(f"The claim says {number} {unit}s, but this run lasts only {hours:g} hours. Use --hours {claimed:g}, or change the claim.")


def run_long(project, claim, command, hours, every=0, task_id=""):
    """Run a command for hours, or again every few seconds, and record what happened.

    Time when the laptop slept isn't counted: only the ticks that we really saw.
    """
    check_time(claim, hours)
    tick = min(5, every or 5)  # seconds between two looks
    project, belongs, evidence_id = Path(project), find_task(project, task_id), secrets.token_hex(3)
    log_path = project / ".allnighter" / "evidence" / f"{evidence_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    run = {
        "command": " ".join(command), "every": every, "planned": hours * 3600, "active": 0, "passed": 0, "failed": 0, "exit_code": None,
        "stopped": False, "started": time.time(),
    }

    def save(finished):
        save_run(project, evidence_id, claim, run, log_path, belongs, finished)

    with keep_awake(), saver(project, fresh=True), open(log_path, "ab") as log:
        process, next_start, last_save, before, started = start(command, project, log), 0, time.time(), time.time(), time.time()
        print(
            f"Evidence {evidence_id}: running for {hours} hours. Keep the laptop open and charging. "
            f"Stop it with: allnighter evidence stop {evidence_id}\nLog: {log_path}", flush=True,
        )
        save(finished=False)
        finish(project, belongs, f"started, and evidence {evidence_id} will show the result")
        try:
            while run["active"] < run["planned"]:
                if get_stop_file(project, evidence_id).exists():
                    run["stopped"] = True
                    break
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
                    save(finished=False)
                    last_save = now
        except KeyboardInterrupt:
            run["stopped"] = True
            raise
        finally:  # an honest record always stays
            if process and process.poll() is None:
                stop(process)
            log.flush()
            save(finished=True)
    return evidence_id, describe_run(run)
