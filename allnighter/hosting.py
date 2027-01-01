"""`allnighter host`: put the project online, so that judges can open it.

GitHub Pages shows plain web pages of a public repository, and needs no other account. Everything that needs a build or a
server goes to Vercel, whose free plan is enough for a hackathon. A person says yes the first time, because then everybody
can open it, and because it copies keys to their account. After that, each newer version that passed our tests follows by itself.
"""
import os
import re
import secrets
import shutil
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from allnighter.board import get, put, read_board
from allnighter.code_version import list_project_files, run_git
from allnighter.competitors import get_own_name
from allnighter.dates import is_early
from allnighter.git_tools import git, run_program
from allnighter.github import ask, find_repository
from allnighter.hackathon import add_tasks, get_phase, list_open_tasks, one_line
from allnighter.push import get_head
from allnighter.safe_files import MAX_SIZE
from allnighter.secrets_filter import hide_secrets
from allnighter.settings import find_parts, read_package
from allnighter.shared_keys import read_env

HOSTS = {"pages": "GitHub Pages", "vercel": "Vercel"}
SETTINGS = (".env", ".env.production", ".env.local", ".env.production.local")  # the last one counts most, as in Next.js and Vite
SET_BY_HOST = re.compile(r"^(?:VERCEL|NODE_ENV$|PORT$)")
WEB_PYTHON = re.compile(r"\b(?:fastapi|flask|django)\b", re.IGNORECASE)
FROM_THE_TOP = re.compile(r"(?:src|href)=[\"']/(?!/)")  # GitHub Pages puts a project into a folder of the address, so these links would break
ADDRESS = re.compile(r"[\w-]+(?:\.[\w-]+)*\.vercel\.app")
SLOW = 900  # seconds, for one upload with its build
SIGN_IN_TIME = 300  # seconds
PAGES_TIME = 300  # seconds
LOOK_EVERY = 5  # seconds
FIX = "Make the live project do what it does on the laptop"


# ---------- Where, and with what ----------

def read_texts(project):
    for name in list_project_files(project):
        path = Path(project) / name
        if name.suffix.lower() != ".md" and path.is_file() and path.stat().st_size <= MAX_SIZE:
            yield path.read_text(encoding="utf-8", errors="replace")


def choose_host(project):
    """Returns (the host, the part of the project that goes online)."""
    project = Path(project)
    for folder in find_parts(project):
        package = read_package(folder)
        if "build" in package.get("scripts", {}) or "next" in package.get("dependencies", {}):
            return "vercel", folder
    needs = "\n".join((project / name).read_text(encoding="utf-8", errors="replace") for name in ("requirements.txt", "pyproject.toml") if (project / name).is_file())
    if WEB_PYTHON.search(needs):
        return "vercel", project
    page = project / "index.html"
    if not page.is_file():
        raise ValueError("GitHub Pages and Vercel show web pages and web apps, and I found neither here. Put it online where it fits, such as Hugging Face Spaces or Streamlit Cloud, then paste its link.")
    is_plain = not (project / "api").is_dir() and not FROM_THE_TOP.search(page.read_text(encoding="utf-8", errors="replace"))
    name = get_own_name(project)
    if is_plain and name and (find_repository(project, name) or {}).get("private") is False:
        return "pages", project
    return "vercel", project


def read_values(project, folder):
    """{name: value} of the settings in .env that the code really uses. One that points to this laptop is useless online."""
    values = {}
    for place in dict.fromkeys((Path(project), folder)):
        for name in SETTINGS:
            if (place / name).is_file():
                values.update({key: re.sub(r"^([\"'])(.*)\1$", r"\2", value) for key, value in read_env(place / name).items()})
    values = {name: value for name, value in values.items() if value and not SET_BY_HOST.match(name) and not re.search(r"localhost|127\.0\.0\.1", value)}
    used = set()
    for text in read_texts(project) if values else []:
        used |= {name for name in values if name not in used and re.search(rf"\b{name}\b", text)}
    return {name: value for name, value in values.items() if name in used}


def describe_hosting(project):
    """What a person must know before they say yes."""
    host, folder = choose_host(project)
    return {"host": host, "name": HOSTS[host], "keys": sorted(read_values(project, folder)) if host == "vercel" else []}


# ---------- Vercel ----------

def run_vercel(folder, *arguments, text=""):
    """Returns what it prints. Vercel's own tool runs, so we never see a password."""
    program = shutil.which("vercel")
    command = [program] if program else [shutil.which("npx"), "--yes", "vercel@latest"]
    if command[0] is None:
        raise ValueError("Vercel's tool needs Node.js. Install it from https://nodejs.org, then try again.")
    result = run_program([*command, *arguments], text, folder, SLOW)
    if result.returncode != 0:
        raise ValueError(f"Vercel said: {hide_secrets((result.stderr + result.stdout).strip()[-600:])}")
    return result.stdout + result.stderr


def is_signed_in(project):
    try:
        return bool(run_vercel(project, "whoami", "--non-interactive"))
    except ValueError as error:
        if "Node.js" in str(error):
            raise
        return False


def open_sign_in(project):
    from allnighter.agent_window import open_window

    program = shutil.which("vercel")
    open_window([program, "login"] if program else [shutil.which("npx"), "--yes", "vercel@latest", "login"], project)


def sign_in(project, can_ask):
    if is_signed_in(project):
        return
    if not can_ask:
        raise ValueError("Nobody is signed in to Vercel on this laptop any more. Press \"Put it online\" on the page Tests.")
    print("Sign in to Vercel in the window that opens now. A free account is enough, and it needs no credit card.", flush=True)
    open_sign_in(project)
    late = time.time() + SIGN_IN_TIME
    while time.time() < late:
        time.sleep(LOOK_EVERY)
        if is_signed_in(project):
            return
    raise ValueError("Nobody signed in to Vercel. Try again when you have a minute.")


def make_project(project, name):
    """A project of its own. One with the same name in this account can be something else, and we must never replace that."""
    for wish in (name, f"{name}-{secrets.token_hex(2)}"):
        try:
            run_vercel(project, "project", "create", wish, "--non-interactive")
            return wish
        except ValueError as error:
            if wish != name or not re.search(r"exist|conflict|taken|in use", str(error), re.IGNORECASE):
                raise


def host_on_vercel(project, person, folder, keys, commit="HEAD"):
    """Returns the address. Only what is committed goes there, so no .env and nothing half done."""
    from allnighter.final_check import open_link

    project, before = Path(project), get(project, "hosting") or {}
    if before.get("host") == "vercel":
        name = before["project"]
    else:
        name = re.sub(r"[^a-z0-9]+", "-", (get_own_name(project).partition("/")[2] or project.name).lower()).strip("-")[:50] or "project"
        name = make_project(project, name)
        put(project, "hosting", {"host": "vercel", "project": name, "by": person, "keys": []})  # a second try must not make another one
    values = {name: value for name, value in read_values(project, folder).items() if name in keys}
    with TemporaryDirectory(ignore_cleanup_errors=True) as place:
        archive = Path(place) / "code.zip"
        git(project, "archive", "--format=zip", "-o", str(archive), commit)
        shutil.unpack_archive(archive, Path(place) / "code")
        code = Path(place) / "code" / folder.relative_to(project)
        if not code.is_dir():
            raise ValueError(f"The version that passed our tests has no folder {code.name} yet, so the next one goes online.")
        run_vercel(code, "link", "--yes", "--non-interactive", "--project", name)
        for key, value in values.items():  # not in the command, because other programs can read that
            run_vercel(code, "env", "add", key, "--environment", "production", "--force", "--yes", "--non-interactive", text=value)
        print("  Vercel builds it...", flush=True)
        said = run_vercel(code, "deploy", "--prod", "--yes", "--non-interactive")
        first = ADDRESS.search(said)
        if first:
            said += run_vercel(code, "inspect", first[0], "--json", "--non-interactive")
    addresses = [f"https://{address}" for address in sorted(dict.fromkeys(ADDRESS.findall(said)), key=len)]
    for address in addresses:  # those of single versions are closed to strangers
        if not open_link(address):
            return address
    raise ValueError(f"It is on Vercel, but strangers can't open {addresses[0] if addresses else 'it'}. In the project's settings on vercel.com, under Deployment Protection, turn off Vercel Authentication. Then try again.")


# ---------- GitHub Pages ----------

def host_on_pages(project):
    """GitHub shows the branch itself, so each later push goes online without us."""
    from allnighter.final_check import open_link

    name, branch = get_own_name(project), (run_git(project, "branch", "--show-current") or "").strip()
    if (run_git(project, "ls-remote", "origin", f"refs/heads/{branch}") or "").split("\t")[0] != get_head(project):
        raise ValueError("GitHub Pages shows what is on GitHub, and your newest commit isn't there yet. First run: allnighter push")
    try:
        ask(project, f"repos/{name}/pages", "-X", "POST", "-f", f"source[branch]={branch}", "-f", "source[path]=/")
    except ValueError as error:
        if "409" not in str(error) and "already" not in str(error).lower():
            raise
    print("  GitHub builds it...", flush=True)
    late = time.time() + PAGES_TIME
    while time.time() < late:
        page = ask(project, f"repos/{name}/pages")
        if page.get("status") == "errored":
            raise ValueError(f"GitHub couldn't build the page. See why: https://github.com/{name}/actions")
        if page.get("html_url") and not open_link(page["html_url"]):
            return page["html_url"]
        time.sleep(LOOK_EVERY)
    raise ValueError("GitHub's page doesn't answer yet. That can take some minutes, so try again later.")


# ---------- Putting it online ----------

def add_fix(project, problem):
    """An agent can repair code, but no missing account."""
    if any(task["title"] == FIX for task in list_open_tasks(read_board(project))):
        return
    add_tasks(project, [{
        "title": FIX, "done_when": "allnighter check --final finds no problem with the live project", "kind": "fix", "added": True,
        "notes": f"{one_line(problem, 500)} If only an account, a database or a key is missing there, change no code for it. Say exactly what is missing and where a person gets it for free: allnighter note \"...\"",
    }])


def put_online(project, person, keys=(), can_ask=False, commit=""):
    """keys: the names that a person allowed to copy to the host. commit: an older version than our newest. Returns what to tell them."""
    from allnighter.checks import find_leaks
    from allnighter.final_check import save_online, try_online

    board, head = read_board(project), commit or get_head(project)
    before = board.get("hosting") or {}
    if not head:
        raise ValueError("Nothing is committed yet, so there is nothing to put online.")
    if before.get("by", person) not in (person, "me"):  # "me" from before there was a team
        raise ValueError(f"{before['by']} put it online with their account, so newer versions go there from their laptop.")
    if "brief" in board and get_phase(board["brief"]) == "over":
        raise ValueError("The deadline has passed, and many hackathons disqualify for later changes. So the live project stays as it is.")
    if is_early(board):
        raise ValueError("The hackathon hasn't begun, so nothing goes online yet.")
    if leaks := find_leaks(project):
        raise ValueError(f"First this must be repaired, because everybody can open it then: {leaks[0]}")
    host, folder = (before["host"], choose_host(project)[1]) if before.get("host") else choose_host(project)
    keys = sorted({*keys, *before.get("keys", [])})
    print(f"Putting the project on {HOSTS[host]}.", flush=True)
    if host == "vercel":
        sign_in(project, can_ask)
    address = host_on_vercel(project, person, folder, keys, head) if host == "vercel" else host_on_pages(project)
    missing = sorted({*read_values(project, folder)} - {*keys}) if host == "vercel" else []
    put(project, "hosting", {**(get(project, "hosting") or {}), "host": host, "by": person, "commit": head, "time": time.time(), "keys": keys, "missing": missing, "failed": "", "problem": ""})
    if not board.get("online") or before.get("address") == board["online"]:  # a person can have chosen a nicer address
        said = save_online(project, address)
    else:
        said = f"Saved. Judges still get {board['online']}."
    put(project, "hosting", {**get(project, "hosting"), "address": address})
    if problems := try_online(project):
        add_fix(project, problems[0])
        return f"It is online: {address}. But it doesn't work there as on the laptop yet, so an agent gets that as a task. {problems[0]}"
    return f"It is online: {address}. {said}"


def allow_online(project, person, is_allowed=True):
    """One yes of a person, and then agents put the project online and keep it new, from this person's laptop and account."""
    put(project, "may_publish", {"by": person, "time": time.time()} if is_allowed else None)
    return "Your agents put it online as soon as everything passes the tests." if is_allowed else "From now on, only a person puts it online."


def start_online(project, person):
    """The yes on the page. A person is there now, so they can sign in now, and not in the middle of the night."""
    said = allow_online(project, person)
    if before := get(project, "hosting"):
        put(project, "hosting", {**before, "failed": "", "problem": ""})  # so the same version may try again
    try:
        host = choose_host(project)[0]
    except ValueError:
        return said  # there is no web page yet
    if host == "vercel" and not is_signed_in(project):
        open_sign_in(project)
        return "One thing is missing: sign in to Vercel in the window that opens now. Being signed in in your browser isn't enough, because Vercel's own tool needs it too. Then your agents do the rest."
    return said


def is_part(project, commit, of):
    return run_git(project, "merge-base", "--is-ancestor", commit, of) is not None


def update_online(project, person):
    """Only what passed the tests replaces what judges see, on whoever's laptop it passed. Returns what to tell, or ""."""
    board = read_board(project)
    head = board.get("good")
    hosting, allowed = board.get("hosting") or {}, board.get("may_publish") or {}
    is_first = allowed.get("by") == person and not board.get("online") and not hosting.get("commit")
    is_ours = is_first or hosting.get("host") == "vercel" and hosting.get("by") in (person, "me") and hosting.get("commit")
    if not is_ours or "brief" not in board or not head or head in (hosting.get("commit"), hosting.get("failed")) or get_phase(board["brief"]) == "over":
        return ""
    if not is_part(project, head, "HEAD") or hosting.get("commit") and is_part(project, head, hosting["commit"]):
        return ""  # a teammate's version that isn't here yet, or an older one than judges see
    try:
        return put_online(project, person, commit=head)
    except ValueError as error:
        put(project, "hosting", {**(get(project, "hosting") or {}), "failed": head, "problem": one_line(str(error), 400)})
        return f"The newest version isn't online. {error}"


def is_agent():
    return bool(os.environ.get("ALLNIGHTER_AGENT") or os.environ.get("CLAUDECODE"))
