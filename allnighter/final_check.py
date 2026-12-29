"""`allnighter check --final`: what does a judge get who has never seen our laptops?

Judges open the public repository, start a fresh copy and click on every link.
Python does the same, so it costs no tokens. It never pushes or publishes anything.
"""
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote, unquote

import httpx

from allnighter.board import get, put, read_board, read_rows
from allnighter.checks import count_tries, find_commands, find_leaks, find_python, run_command
from allnighter.code_version import get_code_version, list_changed_names, list_project_files, run_git
from allnighter.competitors import get_own_name
from allnighter.credits import list_apis
from allnighter.dates import get_last_date
from allnighter.own_app import NoAnswer, find_online, is_local, running
from allnighter.settings import find_manager, find_parts
from allnighter.sources import NO_ANSWER, complete_link

LINK = re.compile(r"https?://[^\s<>\"')\]]+")
README_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)|(?:href|src)=[\"']([^\"']+)")  # what a reader can click or sees, and no address in an example
VIDEO = re.compile(r"^https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch|shorts|live)|youtu\.be/)")
VIDEO_ANSWER = "youtube.com/oembed"
REPAIRABLE = ("A stranger can't install", "In a fresh copy", "The README", "Judges can't find")  # an agent can do these alone
MAX_LINKS = 25
JUDGING = 14 * 24 * 3600  # seconds after the last date in which judges may still open our links
SURELY_UP = "https://github.com"  # if this can't be opened either, our own internet is down
PACKAGES = ("package.json", "requirements.txt", "pyproject.toml")


def open_link(address):
    """Return "" if a stranger can open it, or what happened."""
    if VIDEO.search(address):  # YouTube shows a page with the answer 200 even if there is no such video
        address = f"https://www.youtube.com/oembed?format=json&url={quote(address, safe='')}"
    try:
        status = httpx.get(address, timeout=20, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (compatible; Allnighter)"}).status_code
    except NO_ANSWER as error:
        return f"can't be reached ({type(error).__name__})"
    if VIDEO_ANSWER in address and status in (400, 404):
        return "isn't a video on YouTube"
    return "" if status < 400 else f"answers {status} to someone who isn't signed in"


def save_online(project, link):
    """The address that judges open. The demo keeps its own on the laptop, because there the checks try the newest code. Returns what to tell the person."""
    link = complete_link(link)
    if is_local(link):
        raise ValueError("Only this laptop can open this address. Put the project online first, and paste the link that you get there.")
    if get(project, "online") != link:
        put(project, "online", link)
        put(project, "online_trouble", None)
        put(project, "final", None)  # the last look didn't know it, so the README and the answers may still miss it
    trouble = open_link(link)
    return f"Saved, but {link} {trouble}. Open it in a private browser window, as a judge would." if trouble else "Saved. A stranger can open it."


def save_submitted(project, person, link="", undo=False):
    """A person pressed Submit on the hackathon's own page. Returns what to tell them."""
    if undo:
        put(project, "submitted", None)
        return "The entry counts as not handed in again."
    link = complete_link(link) if link.strip() else ""
    put(project, "submitted", {"by": person, "link": link, "time": time.time()})
    trouble = link and open_link(link)
    return f"Saved, but {link} {trouble}. Some galleries open only after the deadline, so look at it once in a private browser window." if trouble else "Saved, and the whole team sees it. Keep the project online until the winners are named."


def watch_online(project):
    """The app calls this now and then. Free hosts fall asleep, and a key can run out after our last check, while judges still look."""
    board = read_board(project)
    link, before = find_online(board), board.get("online_trouble")
    if not link or "brief" not in board or time.time() > get_last_date(board["brief"]) + JUDGING:
        return False
    text = open_link(link)
    if text and open_link(SURELY_UP):
        return False
    now = {"link": link, "text": text, "since": (before or {}).get("since", time.time())} if text else None
    if now == before:
        return False
    put(project, "online_trouble", now)
    return True


def check_github(project):
    """Is the code that judges will read public, and is it our newest?"""
    problems = []
    changed = list_changed_names(project)
    if changed:
        problems.append(f"{len(changed)} changed files aren't committed, such as {changed[0]}. Commit them, or judges won't get them")
    name = get_own_name(project)
    if not name:
        return [*problems, "The project isn't on GitHub yet. Create a repository and push the code"]
    trouble = open_link(f"https://github.com/{name}")
    if trouble:
        problems.append(f"The repository {name} {trouble}. Make it public before you submit")
    public = (run_git(project, "ls-remote", "origin", "HEAD") or "").split("\t")[0]
    if public != (run_git(project, "rev-parse", "HEAD") or "").strip():
        problems.append(f"The main branch of {name} on GitHub isn't the code of this laptop. Commit the final code, merge it into that branch, and run: allnighter push")
    return problems


def install(project, folder):
    """Install what this part of a fresh copy needs. Returns "" or the problem."""
    if (folder / "package.json").exists():
        manager = find_manager(project, folder)
        has_lock = any((place / "package-lock.json").exists() for place in (folder, project))
        problem = run_command(folder, [manager, "ci" if manager == "npm" and has_lock else "install"])
        if problem:
            return problem
    if (folder / "requirements.txt").exists():
        needed = ["-r", "requirements.txt"]
    elif (folder / "pyproject.toml").exists():
        needed = ["-e", "."]
    else:
        return ""
    problem = run_command(folder, [sys.executable, "-m", "venv", ".venv"])
    return problem or run_command(folder, [find_python(project, folder), "-m", "pip", "install", "-q", "pytest", *needed])


def try_fresh_copy(project):
    """Install, build and test only what is committed. Finds files that exist on nobody else's laptop."""
    if run_git(project, "rev-parse", "HEAD") is None:
        return ["Nothing is committed yet, so there is nothing to submit"]
    inside = run_git(project, "rev-parse", "--show-prefix").strip()
    with TemporaryDirectory(ignore_cleanup_errors=True) as place:
        copy = Path(place) / "copy"
        run_git(project, "clone", "-q", run_git(project, "rev-parse", "--show-toplevel").strip(), str(copy))
        copy = copy / inside
        problems = []
        for folder in find_parts(copy):
            if not any((folder / name).exists() for name in PACKAGES):
                continue
            print(f"  installing a fresh copy{'' if folder == copy else f' of {folder.name}'}...", flush=True)
            problem = install(copy, folder)
            if problem:
                problems.append(f"A stranger can't install a fresh copy: {problem}")
        for folder, command in [] if problems else find_commands(copy, settings_from=project):
            name = command if isinstance(command, str) else " ".join([Path(command[0]).stem, *command[1:]])
            print(f"  {name}, in the fresh copy...", flush=True)
            problem = run_command(folder, command)
            if problem:
                problems.append(f"In a fresh copy, {name} fails: {problem}. If it only needs a key, say so in the README")
        return problems


def check_readme(project):
    """Returns (broken things in the README, its links to other places)."""
    files = {path.as_posix() for path in list_project_files(project)}
    name = next((file for file in files if file.lower() == "readme.md"), None)
    if name is None:
        return ["The README is missing"], []
    text = re.sub(r"```.*?(?:```|\Z)", "", (Path(project) / name).read_text(encoding="utf-8", errors="replace"), flags=re.DOTALL)
    links = list(dict.fromkeys(a or b for a, b in README_LINK.findall(text)))
    here = [unquote(link.split("#")[0].split("?")[0]).removeprefix("./") for link in links if not re.match(r"[a-z]+:|#|/", link, re.IGNORECASE)]
    lost = [link for link in here if link and link.rstrip("/") not in files and not any(file.startswith(link.rstrip("/") + "/") for file in files)]
    problems = [f"The README shows or links to {link}, which isn't in the project" for link in lost]
    if re.search(r"\bTODO\b|your[-_ ]?user-?name|lorem ipsum", text, re.IGNORECASE):
        problems.append("The README still has a placeholder, such as TODO or your-username")
    return problems, [link for link in links if link.startswith("http") and not is_local(link)]


def find_links(text):
    return [link.rstrip(".,;:") for link in LINK.findall(text)]


def check_links(project):
    """Returns (problems, the links that opened)."""
    problems, readme_links = check_readme(project)
    submission, online = get(project, "submission") or {}, get(project, "online")
    answers = " ".join([submission.get("text", ""), *map(str, submission.get("must", {}).values())])
    if online and submission and not (online.rstrip("/") in answers and any(online.rstrip("/") in link for link in readme_links)):
        problems.append(f"Judges can't find the live project: its link {online} must be in the README and in the answers for the form")
    text = f"{answers} {online or (get(project, 'demo') or {}).get('url', '')}"
    links = list(dict.fromkeys(find_links(text) + readme_links))[:MAX_LINKS]
    print(f"  opening {len(links)} links...", flush=True)
    problems += [f"{link} only works on this laptop. Put it online" for link in links if is_local(link)]
    with ThreadPoolExecutor(6) as workers:
        results = list(workers.map(lambda link: (link, open_link(link)), [link for link in links if not is_local(link)]))
    problems += [f"{link} {trouble}. Open it in a private browser window, as a judge would" for link, trouble in results if trouble]
    return problems, [link for link, trouble in results if not trouble]


def try_online(project):
    """Do the saved demo at the address that judges open. A page can open there and still answer every question with "no key"."""
    from allnighter.checks import try_demo

    board = read_board(project)
    online, demo = find_online(board), board.get("demo")
    if not online or not demo:
        return []
    print(f"  the demo at {online}...", flush=True)
    try:
        problems, _ = try_demo(project, {**demo, "url": online}, "online")
    except ValueError:  # there is no browser on this laptop
        return []
    old = [] if problems else find_old_version(project, demo["url"], online)
    return old or [f"The live project at {online} doesn't do what it does on the laptop, so judges see it broken. Often a key is missing there, or an old version runs. {problem}" for problem in problems if "didn't work" in problem or "error in the browser" in problem][:1]


def list_names(browser, address):
    """The visible buttons and links of the first page."""
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    try:
        page.goto(address, wait_until="load")
        page.wait_for_timeout(1500)  # until the page has drawn itself
        names = page.evaluate("[...document.querySelectorAll('button, [role=button], a[href]')].filter(e => e.offsetParent).map(e => (e.innerText || e.ariaLabel || '').trim())")
    finally:
        page.close()
    return [" ".join(name.split()) for name in names if name and not re.search(r"\d", name)]  # a number can change by itself


def find_old_version(project, here, online):
    """The saved demo also works in an old version, so it can't tell."""
    from allnighter.browser import open_browser

    if here == online:
        return []
    try:
        with running(project, here), open_browser(project) as browser:
            ours, theirs = list_names(browser, here), list_names(browser, online)
    except Exception as error:  # the check of the demo says why it doesn't start
        print(f"  Couldn't compare it with the laptop: {str(error).splitlines()[0][:200]}", flush=True)
        return []
    missing = [name for name in dict.fromkeys(ours) if name not in theirs]
    return [f"The live project at {online} looks like an older version. Its first page lacks: {', '.join(missing[:5])}. Put the newest code online. If your host is still at it, check again in some minutes"] if missing else []


def try_real_api(project):
    """The other checks get saved answers, so a key that ran out would stay hidden. If the project is online, the demo there asks the real API already."""
    from allnighter.checks import try_demo

    board = read_board(project)
    demo = board.get("demo")
    if not demo or not list_apis(project) or find_online(board):
        return []
    print("  the demo with the real API...", flush=True)
    try:
        with running(project, demo["url"], fresh=True):
            problems, _ = try_demo(project, demo, "real")
    except (NoAnswer, ValueError):  # the usual check says it already
        return []
    broken = [problem for problem in problems if "didn't work" in problem or "error in the browser" in problem]
    return [f"The demo works only with saved answers. With the real API it fails, so look at its key and credits: {broken[0]}"] if broken else []


def find_claims(project):
    """Results that we tell the judges, and nobody has proven."""
    from allnighter.evidence import find_unproven_numbers

    readme = next((path for path in Path(project).iterdir() if path.name.lower() == "readme.md"), None)
    numbers = find_unproven_numbers(project, readme.read_text(encoding="utf-8", errors="replace") if readme else "", (get(project, "submission") or {}).get("text", ""))
    return [f"The README or the form claims results without a recorded proof: {'; '.join(numbers)}. Judges check that. Take them out, or record their proof with: allnighter evidence"] if numbers else []


def run_final_check(project):
    print("Looking at the project as a judge would:")
    before = [*find_leaks(project), *check_github(project)]
    broken, opened = check_links(project)
    problems = [*before, *broken, *find_claims(project), *try_online(project), *try_real_api(project), *try_fresh_copy(project)]
    repairable = [problem for problem in problems if problem.startswith(REPAIRABLE)]
    result = {
        "time": time.time(), "code_version": get_code_version(project), "problems": problems, "repairable": repairable, "opened": opened,
        "tries": count_tries(read_rows(project), repairable, "final"),
    }
    put(project, "final", result)
    return result


def describe_final(result):
    if not result["problems"]:
        return "OK       A stranger can open, install and test everything."
    return "\n".join(f"PROBLEM  {problem}" for problem in result["problems"])
