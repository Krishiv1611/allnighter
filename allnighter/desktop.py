"""The Windows app: a window of its own, with a first page to choose a project.

The installer's shortcut runs `pythonw -m allnighter.desktop`. The first page also shows
which tools are missing on this laptop, because whoever installs an app expects no terminal.
Each project then gets the same pages as with `allnighter open`.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from importlib.metadata import version
from pathlib import Path

HOME = Path.home() / ".allnighter"
START_PORT, PROJECT_PORT = 8764, 8765
SECONDS_TO_START = 30
SECONDS_TO_STOP = 90  # after its window was closed
# {id: (name, what for, its name in winget, the program, what to type to sign in, whether nothing works without it)}
TOOLS = {
    "git": ("Git", "Saves every step of your project.", "Git.Git", "git", "", True),
    "gh": ("GitHub's tool", "Shares the plan with your team, and finds rivals.", "GitHub.cli", "gh", "gh auth login --web --git-protocol https", False),
    "claude": ("Claude Code", "An agent. You need this one or Antigravity.", "Anthropic.ClaudeCode", "claude", "claude", False),
    "codex": ("Codex", "An agent. It gets no steps for now, so you don't need it.", "OpenAI.Codex", "codex", "codex", False),
    "antigravity": ("Antigravity", "An agent.", "Google.AntigravityCLI", "agy", "agy", False),
    "ffmpeg": ("ffmpeg", "Builds the demo video.", "Gyan.FFmpeg", "ffmpeg", "", False),
}
# tkinter runs in a program of its own, because it breaks when several threads use it.
PICK_FOLDER = """
import sys, tkinter
from tkinter import filedialog
sys.stdout.reconfigure(encoding="utf-8")
window = tkinter.Tk()
window.withdraw()
window.attributes("-topmost", True)
print(filedialog.askdirectory(parent=window, title=sys.argv[1], mustexist=True))
"""

servers = {}  # {a project's folder: (its server, its address)}
opening = threading.Lock()


# ---------- What this laptop has ----------

def refresh_path():
    """A tool that was installed a moment ago is only in Windows' settings, not yet in the ones that we started with."""
    import winreg

    from allnighter.git_tools import get_options

    folders = os.environ["PATH"].split(os.pathsep)
    before = len(folders)
    for root, name in (
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"), (winreg.HKEY_CURRENT_USER, "Environment"),
    ):
        try:
            with winreg.OpenKey(root, name) as key:
                text = os.path.expandvars(winreg.QueryValueEx(key, "Path")[0])
        except OSError:
            continue
        folders += [folder for folder in text.split(os.pathsep) if folder and folder not in folders]
    if len(folders) > before:
        os.environ["PATH"] = os.pathsep.join(folders)
        get_options.cache_clear()  # Git signs in through gh, which may be new


def describe_tools():
    refresh_path()
    tools = []
    for tool, (name, why, _, program, sign_in, needed) in TOOLS.items():
        path = shutil.which(program)
        state = "ready" if path else "missing"
        if tool == "gh" and path and subprocess.run([path, "auth", "token"], capture_output=True).returncode != 0:
            state = "signed out"
        tools.append({"id": tool, "name": name, "why": why, "state": state, "needed": needed, "can_open": bool(path and sign_in)})
    return tools


def open_terminal(command):
    """A window that the person can see and type in."""
    subprocess.Popen(["cmd", "/k", command], cwd=Path.home(), creationflags=subprocess.CREATE_NEW_CONSOLE)


def install_tool(tool):
    if tool not in TOOLS:
        raise ValueError("Allnighter doesn't know this tool.")
    if shutil.which("winget") is None:
        raise ValueError(f"Windows' own installer (winget) is missing here. Install {TOOLS[tool][0]} from its website.")
    open_terminal(f"winget install --exact --id {TOOLS[tool][2]} --source winget")


def open_tool(tool):
    if tool not in TOOLS or not TOOLS[tool][4]:
        raise ValueError("Allnighter can't open this tool.")
    open_terminal(TOOLS[tool][4])


# ---------- Projects ----------

def describe_known_project(folder):
    from allnighter.board import read_board

    known = {"folder": folder, "name": Path(folder).name, "exists": Path(folder).is_dir(), "is_open": folder in servers}
    try:
        board = read_board(folder) if known["exists"] else {}
    except Exception:  # its database is busy, for example. The other projects must still be there
        board = {}
    brief = board.get("brief") or {}
    return {**known, "hackathon": brief.get("name", ""), "deadline": brief.get("deadline_time"), "idea": (board.get("idea") or {}).get("name", ""), "autopilot": is_on_autopilot(folder)}


def is_on_autopilot(folder):
    from allnighter.settings import read_settings

    try:
        return Path(folder).is_dir() and bool(read_settings(folder)["autopilot"].get("on"))
    except (OSError, ValueError):
        return False


def go_on_by_itself(start_port):
    """Whoever left Autopilot on only has to open Allnighter. The agents go on before anybody chooses a project."""
    from allnighter.setup_project import read_projects

    for folder in filter(is_on_autopilot, read_projects()):
        try:
            open_project(folder, False, start_port)
        except Exception as error:  # the person can still open it, and then they see why it doesn't work
            print(f"Autopilot couldn't open {folder}: {error}", flush=True)


def pick_folder(title):
    result = subprocess.run([sys.executable, "-P", "-c", PICK_FOLDER, title], capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        raise ValueError("Windows couldn't show the folders. Go to the project's folder in a terminal instead, and run: allnighter open")
    return result.stdout.strip()


def find_top(folder):
    """The main folder of the project, also if the person chose one inside it."""
    from allnighter.code_version import run_git
    from allnighter.settings import find_project

    if not folder or not Path(folder).is_dir():
        raise ValueError("This folder doesn't exist.")
    top = find_project(folder) or (run_git(folder, "rev-parse", "--show-toplevel") or folder).strip()
    project = Path(top).resolve()
    if project == Path.home() or project == Path(project.anchor):
        raise ValueError("This folder holds much more than one project. Choose the folder of your project.")
    return project


def open_project(folder, start_git, start_port):
    """The same for two quick clicks: the second one waits, and gets the address of the first one."""
    with opening:
        return open_now(folder, start_git, start_port)


def open_now(folder, start_git, start_port):
    """Connect the agents, and serve the project's pages. Returns their address."""
    from allnighter.cli import connect_agents
    from allnighter.code_version import run_git
    from allnighter.git_tools import git
    from allnighter.repository import introduce_to_git
    from allnighter.web import find_free_port, make_server, run_server

    if shutil.which("git") is None:
        raise ValueError("Install Git first. You find it below, under This laptop.")
    project = find_top(folder)
    if run_git(project, "rev-parse", "--git-dir") is None:
        if not start_git:
            return {"needs_git": project.name}
        git(project, "init", "-b", "main")
    introduce_to_git(project)
    connect_agents(project)
    if str(project) not in servers or not servers[str(project)][0].thread.is_alive():
        port = find_free_port(PROJECT_PORT)
        server = make_server(project, port)
        thread = threading.Thread(target=run_server, args=[project, server])
        thread.start()
        server.thread = thread
        wait_until(lambda: server.started or not thread.is_alive())
        if not server.started:
            raise ValueError(f"The project didn't open. The reason is in {HOME / 'app.log'}")
        servers[str(project)] = (server, f"http://127.0.0.1:{port}/?start={start_port}")
    return {"address": servers[str(project)][1]}


def start_hackathon(name, repository, on_github, friends, start_port):
    """A new folder for each hackathon, so that its rules, rivals and ideas never mix with those of another one.

    repository: what its folder and its repository are called. Nobody has an idea yet, so it can be any name.
    friends: the GitHub names of the usual team. This hackathon and every later one includes them.
    """
    from allnighter import github
    from allnighter.code_version import run_git
    from allnighter.people import save_usual_team
    from allnighter.repository import create, need_free_name, read_name
    from allnighter.settings import find_project

    if not re.search(r"\w", name):
        raise ValueError("Write the hackathon's name first.")
    if re.match(r"https?:|www\.|\S+\.\w{2,}/", name.strip(), re.IGNORECASE):
        raise ValueError("This is a link. Write the hackathon's name here, and paste the link on the next page.")
    folder = read_name(repository) if repository.strip() else read_name(name.lower())
    if on_github:  # problems must show up before anything is made
        need_free_name(Path.home(), github.sign_in(Path.home()), folder)
        save_usual_team(friends)
    parent = pick_folder("Where should the folder of this hackathon go?")
    if not parent:
        return {}
    if find_project(parent) or run_git(parent, "rev-parse", "--git-dir") is not None:
        raise ValueError("This place is inside another project. Choose one outside of it, so that the two stay apart.")
    project = Path(parent).resolve() / folder
    if project.exists():
        raise ValueError(f"{project} exists already. Open it instead.")
    project.mkdir()
    answer = open_project(str(project), True, start_port)
    if on_github:
        try:
            create(project, folder)
        except ValueError as error:
            raise ValueError(f"The project is ready in {project}, but GitHub didn't do everything. {error} Open it below, and go on with that on its page Team.")
    return answer


def copy_project(link):
    """Get a project from GitHub, into a folder that the person chooses. Returns the new folder, or "" if they chose none."""
    from allnighter import github
    from allnighter.git_tools import git

    link = link.strip().removesuffix("/")
    if not re.fullmatch(r"https://[\w.-]+(/[\w.-]+){2}", link):
        raise ValueError("Paste the project's address, such as https://github.com/owner/project")
    if shutil.which("git") is None:
        raise ValueError("Install Git first. You find it below, under This laptop.")
    parent = pick_folder("Where should the project's folder go?")
    if not parent:
        return ""
    project = Path(parent).resolve() / link.rpartition("/")[2].removesuffix(".git")
    if project.exists():
        raise ValueError(f"{project} exists already. Open it instead.")
    if link.startswith("https://github.com/"):
        try:
            github.accept_invitation(parent, link.removeprefix("https://github.com/").removesuffix(".git"))
        except ValueError:
            pass  # without GitHub's tool, a public project can still be copied
    git(parent, "clone", "--", link, str(project), timeout=900)
    return str(project)


# ---------- The first page ----------

def create_start_app():
    from fastapi import Body, Depends, FastAPI, HTTPException
    from fastapi.responses import FileResponse
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    from allnighter.people import read_usual_team
    from allnighter.setup_project import read_projects, remember_project
    from allnighter.web import ASK_FIRST, STATIC_FOLDER, FreshFiles, check_our_page

    app = FastAPI(title="Allnighter")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    app.mount("/static", FreshFiles(directory=STATIC_FOLDER), name="static")
    actions = {
        "new": lambda data: start_hackathon(str(data["name"]), str(data.get("repository", "")), data.get("on_github") is True, str(data.get("friends", "")), app.state.port),
        "pick": lambda data: {"folder": pick_folder("Choose your project's folder")},
        "open": lambda data: open_project(data["folder"], data.get("start_git") is True, app.state.port),
        "copy": lambda data: {"folder": copy_project(data["link"])},
        "forget": lambda data: remember_project(data["folder"], forget=True),
        "install": lambda data: install_tool(data["tool"]),
        "open-tool": lambda data: open_tool(data["tool"]),
    }

    @app.get("/")
    def show_page():
        return FileResponse(STATIC_FOLDER / "start.html", headers=ASK_FIRST)

    @app.get("/api/start")
    def show_start():
        return {"app": "Allnighter", "version": version("allnighter"), "projects": [describe_known_project(folder) for folder in read_projects()], "tools": describe_tools(), "friends": read_usual_team()}

    @app.post("/api/start/{action}", dependencies=[Depends(check_our_page)])
    def do_action(action: str, data: dict = Body()):
        if action not in actions:
            raise HTTPException(404, "The page can't do that.")
        try:
            return actions[action](data) or {}
        except (ValueError, KeyError, OSError) as error:
            raise HTTPException(400, str(error))

    return app


# ---------- The window ----------

def wait_until(is_ready):
    give_up = time.time() + SECONDS_TO_START
    while not is_ready() and time.time() < give_up:
        time.sleep(0.1)


def find_browser():
    """Edge is part of Windows, and Chrome can do the same."""
    folders = [os.environ.get(name, "") for name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for program in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for folder in folders:
            if folder and (Path(folder) / program).is_file():
                return Path(folder) / program
    raise ValueError("Allnighter needs Microsoft Edge or Google Chrome for its window.")


def open_window(address):
    """A browser window without tabs. Its own profile keeps it apart from the person's browser, so this program ends when it closes."""
    return subprocess.Popen([
        find_browser(), f"--app={address}", f"--user-data-dir={HOME / 'window'}", "--window-size=1360,900",
        f"--disk-cache-dir={HOME / 'window' / 'pages'}",  # not where 0.10.1 and older saved their pages, because Edge would go on showing those
        "--no-first-run", "--no-default-browser-check", "--disable-background-mode", "--disable-sync",
    ])


def show_problem(text):
    import ctypes

    ctypes.windll.user32.MessageBoxW(None, text, "Allnighter", 0x10)


def run_app():
    import ctypes

    import uvicorn

    from allnighter.web import find_free_port

    ctypes.windll.kernel32.CreateMutexW(None, False, "Allnighter")  # setup looks for this name, and asks people to close the app first
    app = create_start_app()
    app.state.port = find_free_port(START_PORT)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=app.state.port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    wait_until(lambda: server.started)
    address = f"http://127.0.0.1:{app.state.port}"
    (HOME / "app.address").write_text(address, encoding="utf-8")
    threading.Thread(target=go_on_by_itself, args=[app.state.port], daemon=True).start()
    try:
        open_window(address).wait()
    finally:
        (HOME / "app.address").unlink(missing_ok=True)
        for project_server, _ in servers.values():
            project_server.should_exit = True
        for project_server, _ in servers.values():
            project_server.thread.join(20)  # it stops its agents, and tells the team that we left


def open_app():
    """Returns False if Allnighter runs, but has no window yet or any more: it starts right now, or its agents still stop."""
    from allnighter.git_tools import hold_lock

    address = HOME / "app.address"
    try:
        with hold_lock(HOME / "app.lock", "open"):
            run_app()
            return True
    except ValueError as error:
        if str(error) != "open":
            raise
    if address.exists():
        open_window(address.read_text(encoding="utf-8"))
        return True
    return False


def main():
    HOME.mkdir(exist_ok=True)
    if "--remove" in sys.argv:  # the uninstaller asks for this, because agents would call a program that is gone
        from allnighter.setup_project import read_projects, turn_off

        for folder in read_projects():
            if Path(folder).is_dir():
                turn_off(folder)
        shutil.rmtree(HOME / "window", ignore_errors=True)
        return
    if sys.stdout is None:
        # We were started without a console. Then each Git command would flash a black window, so go on with a hidden one.
        with open(HOME / "app.log", "w", encoding="utf-8") as log:
            subprocess.Popen(
                [Path(sys.executable).with_name("python.exe"), "-P", "-m", "allnighter.desktop"], cwd=HOME,
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        return

    try:
        give_up = time.time() + SECONDS_TO_STOP
        while not open_app():
            if time.time() > give_up:
                raise ValueError("Allnighter is still stopping its agents. Please open it again in a minute.")
            time.sleep(0.5)
    except ValueError as error:
        show_problem(str(error))
    except Exception:
        show_problem(f"Allnighter couldn't start. The reason is in {HOME / 'app.log'}")
        raise


if __name__ == "__main__":
    main()
