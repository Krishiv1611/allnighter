"""`allnighter check`: does it build, pass its tests, work in a browser and leak nothing?

No AI is used, so agents can run this as often as they like.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from allnighter.board import put, read_rows
from allnighter.code_version import get_code_version, list_project_files, run_git
from allnighter.competitors import make_own_card
from allnighter.git_tools import stop
from allnighter.hackathon import name_problem
from allnighter.own_app import NoAnswer, is_local, running
from allnighter.safe_files import MAX_SIZE, find_secret, has_secret_name
from allnighter.settings import find_manager, find_parts, read_package, read_settings

COMMAND_TIMEOUT = 15 * 60  # seconds
SIZES = {"desktop": (1280, 800), "phone": (390, 844)}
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


def run_command(folder, command):
    """Return "" if it worked, or the end of its output."""
    if isinstance(command, list):
        program = shutil.which(command[0])
        if program is None:
            return f"{command[0]} isn't installed"
        command = [program, *command[1:]]
    # CI=1 stops test tools from waiting for changes. A command that the person chose is run by their shell,
    # which must find the project's own Python and pytest first.
    path = os.pathsep.join([str(Path(find_python(folder, folder)).parent), os.environ.get("PATH", "")])
    process = subprocess.Popen(
        command, cwd=folder, shell=isinstance(command, str), env={**os.environ, "CI": "1", "PATH": path}, start_new_session=os.name != "nt",
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
    )
    try:
        output = process.communicate(timeout=COMMAND_TIMEOUT)[0]
    except subprocess.TimeoutExpired:
        stop(process)  # also the programs that it started, which would keep us waiting
        return f"it didn't finish in {COMMAND_TIMEOUT / 60:.0f} minutes"
    return "" if process.returncode == 0 else output.strip()[-600:] or "it failed without a message"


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

def try_demo(project, demo):
    """Do the demo on a computer and on a phone. Returns the problems, and saves pictures to look at."""
    from allnighter.browser import do_step, open_browser

    pictures = Path(project) / ".allnighter" / "check"
    pictures.mkdir(parents=True, exist_ok=True)
    problems = []
    with open_browser() as browser:
        for size, (width, height) in SIZES.items():
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            # A missing tab icon isn't worth a repair step.
            page.on("console", lambda message: errors.append(message.text) if message.type == "error" and "favicon" not in message.location.get("url", "") else None)
            step = {"go": "/"}
            try:
                for step in [{"go": "/"}, *demo["steps"]]:
                    do_step(page, demo["url"], step)
            except Exception as error:  # Playwright has many kinds of errors, and all mean that the demo is broken
                problems.append(f"Demo on a {size}: {json.dumps(step)} didn't work. {str(error).splitlines()[0][:200]}")
                if step == {"go": "/"}:  # there is no page to look at
                    page.close()
                    continue
            if page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth + 1"):
                problems.append(f"Demo on a {size}: the page is wider than the screen, so it scrolls sideways.")
            unnamed = page.evaluate(
                "[...document.querySelectorAll('img:not([alt]), button, a[href]')].filter(e => e.tagName === 'IMG' || "
                "!(e.innerText.trim() || e.ariaLabel || e.title || e.querySelector('img[alt]:not([alt=\"\"]), [aria-label], title'))).length")
            if unnamed:
                problems.append(f"Demo on a {size}: {unnamed} images, buttons or links have no name, so screen readers can't use them.")
            problems += [f"Demo on a {size}: error in the browser: {error[:200]}" for error in dict.fromkeys(errors)]
            page.screenshot(path=pictures / f"{size}.png")
            page.close()
    return problems


def check_demo(project, board):
    """Returns (problems, what was skipped, what only a person can do)."""
    demo, brief = board.get("demo"), board.get("brief") or {}
    if not demo and brief.get("frontend") and "idea" in board:
        return ["No demo is saved, so nobody checks what judges will click. When the main path works, write its steps into .allnighter/demo.json: "
                '{"url": "http://localhost:3000", "steps": [{"click": "Try it"}, {"type": "text", "into": "field"}, {"see": "result"}]} '
                "Then run: allnighter save demo .allnighter/demo.json"], [], []
    if not demo:
        return [], ["the demo, because nobody saved its steps. Use: allnighter save demo <file>"], []
    print(f"  the demo at {demo['url']}...", flush=True)
    person = [f"The demo only works on a laptop: {demo['url']}. Put the project online, then save its new address: allnighter save demo <file>"] if is_local(demo["url"]) else []
    try:
        with running(project, demo["url"]):
            return try_demo(project, demo), [], person
    except NoAnswer as error:
        return [f"Demo: {error}"], [], person
    except ValueError as error:  # there is no browser on this laptop
        return [], [f"the demo: {error}"], person


def count_tries(rows, problems):
    """1 when a problem is found, and 1 more for each repair step that didn't remove it.

    An agent may check as often as it likes while it works, so only the first check after a repair step began counts.
    """
    before, fixing = rows.get("check"), rows.get("fixing")
    known = before["value"].get("tries", {}) if before else {}
    step = 1 if before and fixing and fixing["time"] >= before["time"] else 0
    return {name: known[name] + step if name in known else 1 for name in map(name_problem, problems)}


def run_checks(project):
    """Run everything. Returns the result, which is also saved on the board."""
    passed, problems, skipped = [], [], []
    commands = find_commands(project)
    if not commands:
        skipped.append('building and testing, because I found no tests. Add one, or name your command: allnighter on --test "..."')
    for folder, command in commands:
        name = command if isinstance(command, str) else " ".join([Path(command[0]).stem, *command[1:]])
        where = folder.relative_to(project).as_posix()
        label = name if where == "." else f"{name} (in {where})"
        print(f"  {label}...", flush=True)
        problem = run_command(folder, command)
        passed.append(label) if not problem else problems.append(f"{label} failed: {problem}")

    leaks = find_leaks(project)
    problems += leaks
    if not leaks:
        passed.append("no known secrets in the files")
    signals = make_own_card(project)["signals"]
    problems += [f"Missing {name}" for name in ("install steps", "license") if not signals[name]]

    rows = read_rows(project)
    found, left_out, person = check_demo(project, {key: row["value"] for key, row in rows.items()})
    problems, skipped = problems + found, skipped + left_out
    if not found and not left_out:
        passed.append("the demo, on a computer and on a phone")
    version = get_code_version(project)
    result = {
        "code_version": version, "passed": passed, "problems": problems, "skipped": skipped, "person": person,
        "tries": count_tries(rows, problems),
    }
    put(project, "check", result)
    return result


def describe_checks(result):
    lines = [f"OK       {name}" for name in result["passed"]]
    lines += [f"PROBLEM  {problem}" for problem in result["problems"]]
    lines += [f"SKIPPED  {name}" for name in result["skipped"]]
    lines += [f"FOR YOU  {item}" for item in result.get("person", [])]
    if any("demo" in name for name in result["passed"] + result["problems"]):
        lines.append("Pictures of the demo: .allnighter/check/desktop.png and phone.png. Look at them.")
    return "\n".join(lines)
