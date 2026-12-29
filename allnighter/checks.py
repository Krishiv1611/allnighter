"""`allnighter check`: does it build, pass its tests, work in a browser and leak nothing?

No AI is used, so agents can run this as often as they like.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from allnighter.board import get, put, read_board, read_rows
from allnighter.code_version import get_code_version, list_project_files, run_git
from allnighter.competitors import make_own_card
from allnighter.credits import saver
from allnighter.git_tools import stop
from allnighter.hackathon import ONLY_HERE, has_frontend, is_broken, name_problem, read_tasks
from allnighter.laptops import find_missing_keys, install_new, share_key_names
from allnighter.own_app import NoAnswer, find_old_server, find_online, is_local, running
from allnighter.safe_files import MAX_SIZE, find_secret, has_secret_name
from allnighter.settings import find_manager, find_parts, read_package, read_settings
from allnighter.sponsors import find_unused

CLIPS = "video-clips"  # what a person filmed, for the video
PATIENCE = 15  # seconds that a judge waits for an answer
COMMAND_TIMEOUT = 15 * 60  # seconds
SIZES = {"desktop": (1280, 800), "phone": (390, 844)}
MAX_BUTTONS = 12  # that we click outside of the demo
RISKY = re.compile(r"delete|remove|pay|buy|order|send|submit|log ?out|sign ?out|reset|clear", re.IGNORECASE)
IS_TEST = re.compile(r"(^|/)(test_[^/]+|[^/]+[._]test)\.\w+$|\.spec\.\w+$|(^|/)__tests__/", re.IGNORECASE)
NO_TEST = "no test specified"  # what npm init writes


# ---------- Building and testing ----------

def find_python(project, folder):
    """Prefer the project's own Python, because it has the project's packages."""
    for place in (folder, project):
        for name in (".venv/Scripts/python.exe", ".venv/bin/python", "venv/Scripts/python.exe", "venv/bin/python"):
            if (place / name).exists():
                return str(place / name)
    return shutil.which("python") or shutil.which("python3") or "python"


def find_commands(project, settings_from=None):
    """Return (folder, command) for every build and test of the project. A fresh copy has no settings of its own."""
    project = Path(project)
    chosen = read_settings(settings_from or project)["test_commands"]
    commands = [(project, command) for command in chosen]
    for folder in find_parts(project):
        scripts = read_package(folder).get("scripts", {})
        manager = find_manager(project, folder)
        if "build" in scripts:
            commands.append((folder, [manager, "run", "build"]))
        if chosen:
            continue
        if "test" in scripts and NO_TEST not in scripts["test"]:
            commands.append((folder, [manager, "run", "test"]))
        is_only_tests = folder.name in ("tests", "test")  # these run from the folder above
        if not is_only_tests and any(any(folder.glob(place)) for place in ("test_*.py", "tests/**/test_*.py", "test/**/test_*.py")):
            commands.append((folder, [find_python(project, folder), "-m", "pytest", "-q"]))
        if (folder / "go.mod").exists():
            commands.append((folder, ["go", "test", "./..."]))
        if (folder / "Cargo.toml").exists():
            commands.append((folder, ["cargo", "test"]))
    return commands


def run_command(folder, command, seconds=None):
    """Return "" if it worked, or the end of its output."""
    if isinstance(command, list):
        program = shutil.which(command[0])
        if program is None:
            return f"{command[0]} isn't installed"
        command = [program, *command[1:]]
    # CI=1 stops test tools from waiting for changes. A command that the person chose is run by their shell,
    # which must find the project's own Python and pytest first.
    path = os.pathsep.join([str(Path(find_python(folder, folder)).parent), os.environ.get("PATH", "")])
    # A file and not a pipe, because a program that the command leaves running would keep a pipe open.
    with tempfile.TemporaryFile() as file:
        process = subprocess.Popen(
            command, cwd=folder, shell=isinstance(command, str), env={**os.environ, "CI": "1", "PATH": path}, start_new_session=os.name != "nt",
            stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT,
        )
        try:
            process.wait(seconds or COMMAND_TIMEOUT)
        except subprocess.TimeoutExpired:
            stop(process)
            return f"it didn't finish in {COMMAND_TIMEOUT / 60:.0f} minutes"
        file.seek(0)
        output = file.read().decode("utf-8", errors="replace").replace("\r\n", "\n")
    if process.returncode == 0:
        return ""
    reason = next((line.strip()[:300] for line in output.splitlines() if re.search(r"error|cannot find", line, re.IGNORECASE)), "")
    end = output.strip()[-600:]
    return end if not reason or reason in end else f"{reason}\n{end}" if end else "it failed without a message"


# ---------- Secrets and README ----------

def find_leaks(project):
    """Files that Git would publish although they hold a secret, or our private plan."""
    leaks = []
    if run_git(project, "ls-files", ".allnighter"):
        leaks.append("Git tracks the .allnighter folder, which holds your private plan. Run: git rm -r -q --cached .allnighter")
    for name in list_project_files(project):
        path = Path(project) / name
        if not path.is_file() or path.stat().st_size > MAX_SIZE:
            continue
        if has_secret_name(name):
            leaks.append(f"{name.as_posix()} is a file for secrets and isn't ignored by Git. Add it to .gitignore, and replace its keys if it was ever pushed.")
            continue
        line = find_secret(path.read_text(encoding="utf-8", errors="replace"))
        if line:
            leaks.append(f"{name.as_posix()} contains a secret and isn't ignored by Git: line {line}. Remove it and replace that key. If it is only an example, change it so that it doesn't look real.")
    return leaks


# ---------- The demo ----------

def look_at_page(page, size):
    problems = []
    if page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth + 1"):
        problems.append(f"Demo on a {size}: the page is wider than the screen, so it scrolls sideways.")
    unnamed = page.evaluate(
        "[...document.querySelectorAll('img:not([alt]), button, a[href]')].filter(e => e.tagName === 'IMG' || "
        "!(e.innerText.trim() || e.ariaLabel || e.title || e.querySelector('img[alt]:not([alt=\"\"]), [aria-label], title'))).length")
    if unnamed:
        problems.append(f"Demo on a {size}: {unnamed} images, buttons or links have no name, so screen readers can't use them.")
    return problems


def find_dead_buttons(browser, address):
    """Buttons of the first page that do nothing at all. The demo only shows the path that we prepared, but judges click around."""
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    happened, dead = [], []
    for event in ("request", "popup", "download", "filechooser"):
        page.on(event, lambda _: happened.append(1))
    page.on("dialog", lambda dialog: happened.append(1) or dialog.dismiss())
    page.goto(address, wait_until="load")
    buttons = page.locator("button:not([disabled]), [role=button]").filter(visible=True)
    for number in range(min(buttons.count(), MAX_BUTTONS)):
        page.goto(address, wait_until="load")
        button = buttons.nth(number)
        name = " ".join((button.inner_text() or button.get_attribute("aria-label") or "").split())[:40]
        if RISKY.search(name):
            continue
        page.wait_for_timeout(300)  # until the page has drawn itself
        before, there = page.screenshot(), page.url  # first, because taking a picture changes the page for a moment
        page.evaluate("window.changes = 0; new MutationObserver(() => window.changes++).observe(document, "
                      "{subtree: true, childList: true, attributes: true, characterData: true})")
        happened.clear()
        button.click(timeout=3000)
        page.wait_for_timeout(400)
        if happened or page.url != there or page.evaluate("window.changes || document.activeElement?.matches('input, textarea, select') || false"):
            continue
        page.evaluate("document.activeElement?.blur()")  # its own frame is no answer
        page.mouse.move(0, 0)
        page.wait_for_timeout(300)
        if page.screenshot() == before:
            dead.append(name or f"number {number + 1}, which has no name")
    page.close()
    return [f'Dead button on the first page: "{name}" does nothing when a judge clicks it. Make it work, or take it out.' for name in dead]


def try_demo(project, demo, folder="check"):
    """Do the demo on a computer and on a phone. Returns (the problems, what it can't prove), and saves pictures to look at."""
    from allnighter.browser import do_step, open_browser

    pictures = Path(project) / ".allnighter" / folder
    pictures.mkdir(parents=True, exist_ok=True)
    problems, weak = [], []
    steps = [{"go": "/"}, *demo["steps"]]
    with open_browser(project) as browser:
        for size, (width, height) in SIZES.items():
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            # A missing tab icon isn't worth a repair step.
            page.on("console", lambda message: errors.append(message.text) if message.type == "error" and "favicon" not in message.location.get("url", "") else None)
            step = {"go": "/"}
            try:
                for step, following in zip(steps, [*steps[1:], {}]):
                    text = following.get("see") if {"click", "press"} & {*step} else None
                    if text and page.get_by_text(text).first.is_visible():
                        problems.append(f'Demo that proves nothing: "{text}" was on the page before {json.dumps(step)}, so it says nothing about the result. Let "see" name something new')
                    began = time.time()
                    do_step(page, demo["url"], step)
                    if "see" in step and (waited := time.time() - began) > PATIENCE:
                        problems.append(f'Slow demo on a {size}: a judge waits {waited:.0f} seconds for "{step["see"]}". Make it faster, or show at once what happens meanwhile')
            except Exception as error:  # Playwright has many kinds of errors, and all mean that the demo is broken
                problems.append(f"Demo on a {size}: {json.dumps(step)} didn't work. {str(error).splitlines()[0][:200]}")
                if step == {"go": "/"}:  # there is no page to look at
                    page.close()
                    continue
            try:
                problems += look_at_page(page, size)
                page.screenshot(path=pictures / f"{size}.png")
            except Exception as error:  # for example a font that never arrives
                problems.append(f"Demo on a {size}: no picture could be taken. {str(error).splitlines()[0][:200]}")
            problems += [f"Demo on a {size}: error in the browser: {error[:200]}" for error in dict.fromkeys(errors)]
            page.close()
        if not problems and is_local(demo["url"]):  # clicking everything online could change real data
            try:
                problems += find_dead_buttons(browser, demo["url"])
            except Exception as error:
                weak.append(f"the buttons outside of the demo. {str(error).splitlines()[0][:200]}")
    return list(dict.fromkeys(problems)), weak


def list_clips(project):
    return [path for path in (Path(project) / CLIPS).glob("*") if path.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")]


def ask_for_clips(project, board):
    """Python records only what runs in a browser. The video is made last, and then the device may not be at hand."""
    works = any(task.get("first") and not task.get("by_hand") and task["status"] == "done" for task in read_tasks(board).values())
    if not works or board.get("video") or (board.get("brief") or {}).get("video_seconds") == 0 or list_clips(project):
        return []
    return [f"Film the product now, while everything is at hand: 3 clips of 10 to 20 seconds of its main path, saved in the project's folder {CLIPS}. Allnighter can only record web pages, so without them the video has no product to show"]


def check_demo(project, board):
    """Returns (problems, what was skipped, what only a person can do)."""
    demo, brief = board.get("demo"), board.get("brief") or {}
    if not demo and has_frontend(board) and "idea" in board and not list_clips(project):
        return ["No demo is saved, so nobody checks what judges will click. When the main path works, write its steps into .allnighter/demo.json: "
                '{"url": "http://localhost:3000", "steps": [{"click": "Try it"}, {"type": "text", "into": "field"}, {"see": "result"}]} '
                "Then run: allnighter save demo .allnighter/demo.json. "
                f"If it doesn't run in a browser, such as an app for phones: a person films it instead, 3 clips of 10 to 20 seconds in the folder {CLIPS}"], [], []
    if not demo:
        return [], ["the demo, because nobody saved its steps. Use: allnighter save demo <file>"], ask_for_clips(project, board)
    print(f"  the demo at {demo['url']}...", flush=True)
    person = [f"{ONLY_HERE}: {demo['url']}. Put the project online, then paste its link on the page Check, or save it with: allnighter online <link>"] if not find_online(board) else []
    try:
        if old := find_old_server(project, demo["url"]):
            return [f"Demo: the app at {demo['url']} was started before the newest code, so this check would show the old one. Stop it (process {old}), then check again. Allnighter starts it by itself"], [], person
        with running(project, demo["url"]):
            return *try_demo(project, demo), person
    except NoAnswer as error:
        return [f"Demo: {error}"], [], person
    except ValueError as error:  # there is no browser on this laptop
        return [], [f"the demo: {error}"], person


def check_sponsor_use(project, board):
    """Judges read the code. A sponsor's tool that is only in the README costs more trust than it brings."""
    if "brief" not in board or "idea" not in board:
        return []
    texts = [
        path.read_text(encoding="utf-8", errors="replace") for name in list_project_files(project)
        if name.suffix.lower() not in (".md", ".txt", ".rst") and not name.name.startswith("LICEN") and (path := Path(project) / name).is_file() and path.stat().st_size <= MAX_SIZE
    ]
    return [
        f"Sponsor {tool} isn't used: judges look at its use, and no file of the code names it. Build it into the main path, or tell the user why it doesn't fit"
        for tool in find_unused(board["idea"], board["brief"], texts)
    ]


def count_tries(rows, problems, key="check"):
    """1 when a problem is found, and 1 more for each repair step that didn't remove it.

    An agent may check as often as it likes while it works, so only the first check after a repair step began counts.
    """
    before, repairing = rows.get(key), rows.get("repairing")
    before = before if before and before["value"] else None
    known = before["value"].get("tries", {}) if before else {}
    step = 1 if before and repairing and repairing["time"] >= before["time"] else 0
    return {name: known[name] + step if name in known else 1 for name in map(name_problem, problems)}


def find_lost_tests(project):
    """Test files that existed when everything worked last. The easiest way to a green check is to delete what fails."""
    good = get(project, "good")
    names = (run_git(project, "ls-tree", "-r", "--name-only", good) or "").splitlines() if good else []
    now = {path.as_posix() for path in list_project_files(project) if (Path(project) / path).is_file()}
    before, left = [name for name in names if IS_TEST.search(name)], [name for name in now if IS_TEST.search(name)]
    return sorted({*before} - now) if len(left) < len(before) else []


def run_checks(project):
    """Run everything. Returns the result, which is also saved on the board."""
    from allnighter.hack_commands import get_person

    install_new(project)
    passed, problems, skipped = [], [], []
    commands = find_commands(project)
    if not commands:
        skipped.append('building and testing, because I found no tests. Add one, or name your command: allnighter on --test "..."')
    for folder, command in commands:
        name = command if isinstance(command, str) else " ".join([Path(command[0]).stem, *command[1:]])
        where = folder.relative_to(project).as_posix()
        label = name if where == "." else f"{name} (in {where})"
        print(f"  {label}...", flush=True)
        with saver(project):  # tests that ask a sponsor's API get saved answers
            problem = run_command(folder, command)
        passed.append(label) if not problem else problems.append(f"{label} failed: {problem}")
    if lost := find_lost_tests(project):
        problems.append(f"Tests are gone: {', '.join(lost[:5])}. They were there when everything worked. Bring them back (git checkout {get(project, 'good')[:12]} -- <file>) and repair the product, or put as many new tests in their place")

    leaks = find_leaks(project)
    problems += leaks
    if not leaks:
        passed.append("no known secrets in the files")
    signals = make_own_card(project)["signals"]
    if not signals["install steps"]:
        problems.append("Missing install steps: the README needs the commands to start it, such as git clone, npm install or pip install")
    if not signals["license"]:
        problems.append("Missing license: add a file called LICENSE")

    rows = read_rows(project)
    board = {key: row["value"] for key, row in rows.items() if row["value"] is not None}
    problems += check_sponsor_use(project, board)
    found, left_out, person = check_demo(project, board)
    problems, skipped = problems + found, skipped + left_out
    was_shown = "demo" in {key for key, row in rows.items() if row["value"]} and (Path(project) / ".allnighter" / "check" / "desktop.png").is_file()
    demo_works = was_shown and not found and not any(item.startswith("the demo") for item in left_out)
    if demo_works:
        passed.append("the demo, on a computer and on a phone")
    version = get_code_version(project)
    result = {
        "time": time.time(), "code_version": version, "passed": passed, "problems": problems, "skipped": skipped, "person": person,
        "tries": count_tries(rows, problems), "pictures": was_shown,
        "tested": bool(commands) or demo_works,  # otherwise "no problems" says little about the project
    }
    if result["tested"] and not any(is_broken(problem) for problem in problems) and not run_git(project, "status", "--porcelain", "--untracked-files=no"):
        put(project, "good", (run_git(project, "rev-parse", "HEAD") or "").strip())  # whoever breaks something later can compare with it
    person = get_person(project)
    if person != "me":
        share_key_names(project, person)
        before = read_rows(project).get("check") or {}
        theirs = before.get("value") or {}
        if problems and person in find_missing_keys(read_board(project)) and before["person"] != "me" and theirs.get("code_version") == version and not any(map(is_broken, theirs["problems"])):
            print("  This laptop lacks a key that a teammate has, so their good result for the same code stays.", flush=True)
            return result
    put(project, "check", result)
    return result


def describe_checks(result):
    lines = [f"OK       {name}" for name in result["passed"]]
    lines += [f"PROBLEM  {problem}" for problem in result["problems"]]
    lines += [f"SKIPPED  {name}" for name in result["skipped"]]
    lines += [f"FOR YOU  {item}" for item in result.get("person", [])]
    if result["pictures"]:
        lines.append("Pictures of the demo: .allnighter/check/desktop.png and phone.png. Look at them.")
    return "\n".join(lines)
