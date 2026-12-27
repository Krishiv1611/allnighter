"""`allnighter check`: does it build, pass its tests, work in a browser and leak nothing?

No AI is used, so agents can run this as often as they like.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from allnighter.board import get, put
from allnighter.code_version import get_code_version, list_project_files
from allnighter.competitors import make_own_card
from allnighter.safe_files import MAX_SIZE, contains_secret, has_secret_name
from allnighter.settings import find_parts, read_package, read_settings

COMMAND_TIMEOUT = 15 * 60  # seconds
SIZES = {"desktop": (1280, 800), "phone": (390, 844)}
LOCKS = {"pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn", "bun.lock": "bun", "bun.lockb": "bun"}
NO_TEST = "no test specified"  # what npm init writes


# ---------- Building and testing ----------

def find_python(project, folder):
    """Prefer the project's own Python, because it has the project's packages."""
    for place in (folder, project):
        for name in (".venv/Scripts/python.exe", ".venv/bin/python", "venv/Scripts/python.exe", "venv/bin/python"):
            if (place / name).exists():
                return str(place / name)
    return shutil.which("python") or shutil.which("python3") or "python"


def find_commands(project):
    """Return (folder, command) for every build and test of the project."""
    project = Path(project)
    chosen = read_settings(project)["test_commands"]
    commands = [(project, command) for command in chosen]
    for folder in find_parts(project):
        scripts = read_package(folder).get("scripts", {})
        manager = next((LOCKS[lock] for place in (folder, project) for lock in LOCKS if (place / lock).exists()), "npm")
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
    try:
        # CI=1 stops test tools from waiting for changes. A command that the person chose is run by their shell.
        result = subprocess.run(
            command, cwd=folder, shell=isinstance(command, str), env={**os.environ, "CI": "1"}, timeout=COMMAND_TIMEOUT,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        return "it didn't finish in 15 minutes"
    return "" if result.returncode == 0 else (result.stdout + result.stderr).strip()[-600:] or "it failed without a message"


# ---------- Secrets and README ----------

def find_leaks(project):
    """Files that Git would publish although they hold a secret."""
    leaks = []
    for name in list_project_files(project):
        path = Path(project) / name
        if not path.is_file() or path.stat().st_size > MAX_SIZE:
            continue
        if has_secret_name(name) or contains_secret(path.read_text(encoding="utf-8", errors="replace")):
            leaks.append(f"{name.as_posix()} contains a secret and isn't ignored by Git. Remove it and replace that key.")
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
            page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
            step = {"go": "/"}
            try:
                for step in [{"go": "/"}, *demo["steps"]]:
                    do_step(page, demo["url"], step)
            except Exception as error:  # Playwright has many kinds of errors, and all mean that the demo is broken
                problems.append(f"Demo on a {size}: {json.dumps(step)} didn't work. {str(error).splitlines()[0][:200]}")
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


def run_checks(project):
    """Run everything. Returns the result, which is also saved on the board."""
    passed, problems, skipped = [], [], []
    for folder, command in find_commands(project):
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
    problems += [f"Missing: {name}" for name in ("install steps", "license") if not signals[name]]

    demo = get(project, "demo")
    if demo:
        print(f"  the demo at {demo['url']}...", flush=True)
        try:
            found = try_demo(project, demo)
            problems += found
            passed += [] if found else ["the demo, on a computer and on a phone"]
        except ValueError as error:
            skipped.append(f"the demo: {error}")
    else:
        skipped.append("the demo, because nobody saved its steps. Use: allnighter save demo <file>")
    result = {"code_version": get_code_version(project), "passed": passed, "problems": problems, "skipped": skipped}
    put(project, "check", result)
    return result


def describe_checks(result):
    lines = [f"OK       {name}" for name in result["passed"]]
    lines += [f"PROBLEM  {problem}" for problem in result["problems"]]
    lines += [f"SKIPPED  {name}" for name in result["skipped"]]
    if any("demo" in name for name in result["passed"] + result["problems"]):
        lines.append("Pictures of the demo: .allnighter/check/desktop.png and phone.png. Look at them.")
    return "\n".join(lines)
