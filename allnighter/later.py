"""`allnighter later`: a long test goes on in the background, and its agent goes on building.

Waiting was the most expensive thing that an agent did: one watched its tests for 34 of 51 minutes. So the test is a program
of its own, which also survives the agent's session. When it ends, the agent hears it with its next action. If that agent has
finished its task meanwhile, a failure becomes the next repair.
"""
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from allnighter.activity import one_line
from allnighter.board import read_board, read_rows
from allnighter.code_version import get_code_version
from allnighter.credits import saver
from allnighter.evidence import MAX_REPAIRS
from allnighter.evidence import start as start_program
from allnighter.git_tools import DETACHED, keep_awake, stop
from allnighter.hackathon import add_tasks, edit_task, find_holder, read_tasks
from allnighter.notes import tell_result
from allnighter.secrets_filter import hide_secrets
from allnighter.settings import write_file

MOST = 2  # at the same moment. shortcut: for a laptop with 16 GB that also runs Docker, make it a setting when somebody has more
LONGEST = 3 * 60 * 60  # seconds. What needs longer is proof, and `allnighter evidence run` does that
SILENT = 60  # seconds without a sign of life, after which it was cut off, for example by a restart of the laptop
SHOWN = 30 * 60  # seconds that a result stays on the page
KEPT = 24 * 60 * 60  # seconds
LAST_WORDS = 1000  # characters of the output


def find_file(project, test_id, kind="json"):
    return Path(project) / ".allnighter" / "later" / f"{test_id}.{kind}"


def save(project, test):
    write_file(find_file(project, test["id"]), json.dumps(test, ensure_ascii=False))


def list_tests(project):
    """The oldest first, each with its "state": running, passed, failed, stopped or lost."""
    tests = []
    for path in find_file(project, "").parent.glob("*.json"):
        try:
            test, seen = json.loads(path.read_text(encoding="utf-8")), path.stat().st_mtime
        except (OSError, ValueError):  # it is being written right now
            continue
        tests.append({**test, "state": test.get("state") or ("running" if time.time() - seen < SILENT else "lost")})
    return sorted(tests, key=lambda test: test["started"])


def start(project, what, command, task_id=""):
    """Returns what to tell the agent."""
    what, tests = one_line(what, 120), list_tests(project)
    if not what or not command:
        raise ValueError('Say what the test shows, and write its command after two dashes: allnighter later "A round survives a lost connection" -- python tests/cuts.py')
    if shutil.which(command[0]) is None:
        raise ValueError(f"{command[0]} wasn't found.")
    if task_id and task_id not in read_tasks(read_board(project)):
        raise ValueError(f"There is no task {task_id}.")
    running = [test for test in tests if test["state"] == "running"]
    if any(test["command"] == command for test in running):
        raise ValueError("Exactly this test runs in the background already. Go on with your work, and you hear how it ends.")
    if len(running) >= MOST:
        raise ValueError(f"{MOST} tests run in the background already, and more would slow this laptop down. Go on with your work, and start this one when one of them has ended.")
    for test in tests:  # the old ones, and those that this one replaces
        if test["command"] == command or test["state"] != "running" and time.time() - test["started"] > KEPT:
            for kind in ("json", "log", "stop"):
                find_file(project, test["id"], kind).unlink(missing_ok=True)
    test = {"id": secrets.token_hex(3), "what": what, "command": command, "task": task_id, "started": time.time()}
    find_file(project, test["id"]).parent.mkdir(parents=True, exist_ok=True)
    save(project, test)
    begin(project, test["id"])
    return (
        f"It runs in the background ({test['id']}). Don't wait for it and don't look at it: go on with the next part of your work. You hear how it ends, and it goes on if your session ends first. "
        "If nothing else is missing, finish your task now, and say in its result that this test still runs: a failure becomes the next repair by itself."
    )


def begin(project, test_id):
    with open(Path(project) / ".allnighter" / "errors.log", "ab") as errors:
        subprocess.Popen(
            [sys.executable, "-P", "-m", "allnighter.cli", "later", "--watch", test_id], cwd=project,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors, **DETACHED,
        )


def stop_test(project, test_id):
    if all(test["id"] != test_id or test["state"] != "running" for test in list_tests(project)):
        raise ValueError("This test has ended already.")
    find_file(project, test_id, "stop").touch()


# ---------- The program that waits, so that no agent has to ----------

def run_once(project, test):
    """Returns "passed", "failed" or "stopped"."""
    path, stop_file, began = find_file(project, test["id"]), find_file(project, test["id"], "stop"), time.time()
    with open(find_file(project, test["id"], "log"), "wb") as log:
        process = start_program(test["command"], project, log)
        try:
            while process.poll() is None:
                os.utime(path)  # the sign of life
                if stop_file.exists():
                    return "stopped"
                if time.time() - began > LONGEST:
                    log.write(f"\nIt ran for {LONGEST // 3600} hours, and that is the longest time for a test in the background.\n".encode())
                    return "failed"
                time.sleep(1)
        finally:
            if process.poll() is None:
                stop(process)
    return "passed" if process.returncode == 0 else "failed"


def watch(project, test_id, person):
    test = json.loads(find_file(project, test_id).read_text(encoding="utf-8"))
    with keep_awake(), saver(project):
        before = get_code_version(project)
        state = run_once(project, test)
        if state == "failed" and get_code_version(project) != before:  # others changed files under it, so this may say nothing about them
            state = run_once(project, test)
    test.update(state=state, ended=time.time())
    save(project, test)
    if state != "stopped":
        report(project, test, person)


def report(project, test, person):
    """To the agent that still works on this task. A failure that nobody would hear becomes a repair."""
    log = find_file(project, test["id"], "log")
    said = hide_secrets(log.read_text(encoding="utf-8", errors="replace")[-LAST_WORDS:].strip(), raw_output=True)
    board, minutes = read_board(project), max(1, round((test["ended"] - test["started"]) / 60))
    place = log.relative_to(project).as_posix()
    if find_holder(read_rows(project), test["task"] or "-").startswith(f"{person}/"):
        tell_result(project, f'Your test "{test["what"]}" {test["state"]} after {minutes} min. All of its output: {place}' + (f"\nIts last lines:\n{said}" if test["state"] == "failed" else ""))
    elif test["state"] == "failed":
        title = one_line(f"Repair: {test['what']}", 120)
        same = [task for task in read_tasks(board).values() if task["title"] == title]
        if any(task["status"] == "open" for task in same):
            return
        [task_id] = add_tasks(project, [{
            "title": title, "done_when": "Its cause is repaired, and the same test passes", "kind": "fix", "person": person, "by_hand": len(same) >= MAX_REPAIRS,
            "notes": f"A test in the background failed after {minutes} min, while the building went on. Start it again like this: allnighter later \"{test['what']}\" --task <this task> -- {subprocess.list2cmdline(test['command'])}\nIts last lines:\n{said}",
        }])
        edit_task(project, task_id, is_next=True)


# ---------- What people and agents see ----------

def describe_tests(project):
    """For the page: what runs, and what ended a moment ago."""
    shown = {"running": KEPT, "lost": KEPT, "passed": SHOWN, "failed": SHOWN}
    return [
        {"id": test["id"], "what": test["what"], "state": test["state"], "since": test["started"], "ended": test.get("ended", 0)}
        for test in list_tests(project) if time.time() - test.get("ended", test["started"]) < shown.get(test["state"], 0)
    ]


def say_tests(project):
    """For agents, so that nobody starts the same test twice. "" if there is nothing."""
    words = {"running": "runs since {since}, so don't wait for it and don't start it again", "lost": "was cut off. Start it again if it still matters: allnighter later \"{what}\" -- {command}"}
    lines = [
        f"- {test['what']}: " + words[test["state"]].format(what=test["what"], since=time.strftime("%H:%M", time.localtime(test["started"])), command=subprocess.list2cmdline(test["command"]))
        for test in list_tests(project) if test["state"] in words and time.time() - test["started"] < KEPT
    ]
    return "TESTS IN THE BACKGROUND\n" + "\n".join(lines) if lines else ""
