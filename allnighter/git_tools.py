"""Run Git and other programs, quietly and safely."""
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import ExitStack, contextmanager, suppress
from functools import cache

# Nobody may be watching, so Git must fail instead of waiting for a password.
QUIET = {
    "GIT_TERMINAL_PROMPT": "0",
    "GCM_INTERACTIVE": "0",
    "GIT_SSH_COMMAND": "ssh -o BatchMode=yes",
    "GIT_OPTIONAL_LOCKS": "0",
}
# For a program that goes on when whoever started it ends.
DETACHED = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
KILL_TIMEOUT = 15  # seconds
EMPTY_FOLDER = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # Git's fixed ID for a folder without files


@cache
def get_options():
    """Options for every Git command: show names as they are, and sign in to GitHub through gh."""
    options = ["-c", "core.quotepath=false"]
    gh = shutil.which("gh")
    if gh:
        helper = "credential.https://github.com.helper"
        # The empty value first removes other sign-ins, which could belong to a different account.
        gh = gh.replace("\\", "/")
        options += ["-c", f"{helper}=", "-c", f'{helper}=!"{gh}" auth git-credential']
    return options


@contextmanager
def keep_awake():
    """Long work must not end because the laptop falls asleep. Closing the lid still ends it.

    shortcut: nothing happens on Linux, use systemd-inhibit if a teammate has it
    """
    if os.name == "nt":
        import ctypes

        keep, awake = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(keep | awake)
        try:
            yield
        finally:
            ctypes.windll.kernel32.SetThreadExecutionState(keep)
        return
    if shutil.which("caffeinate"):  # macOS. It ends together with this program
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    yield


@contextmanager
def hold_lock(path, problem):
    """Only one program at a time gets past this. The system frees the lock when the program ends, however that happens."""
    with open(path, "a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError(problem)
        yield


@contextmanager
def wait_for_lock(path, seconds, problem):
    """The same, but it waits for its turn."""
    late = time.time() + seconds
    with ExitStack() as held:
        while True:
            try:
                held.enter_context(hold_lock(path, problem))
                break
            except ValueError:
                if time.time() > late:
                    raise
                time.sleep(0.2)
        yield


def stop(process):
    """Stop a program and everything it started. Git uses helper programs that would keep us waiting."""
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, timeout=KILL_TIMEOUT)
        except subprocess.TimeoutExpired:  # it hung for 45 minutes in the sandbox of an agent
            for pid in list_started(process.pid):
                with suppress(OSError):
                    os.kill(pid, 9)
    else:
        os.killpg(process.pid, 9)
    is_running, give_up = getattr(process, "isalive", None) or (lambda: process.poll() is None), time.time() + KILL_TIMEOUT  # a terminal has isalive
    while is_running() and time.time() < give_up:  # whoever asked goes on, even if the system doesn't let us end it
        time.sleep(0.02)


def list_started(pid):
    """This program, what it started, and what that started. Windows is asked directly, and not through another program that can hang."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t), ("module", wintypes.DWORD),
            ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260),
        ]

    windows = ctypes.WinDLL("kernel32")
    windows.CreateToolhelp32Snapshot.restype = windows.OpenProcess.restype = wintypes.HANDLE

    def get_birth(number):
        """0 if Windows doesn't say it."""
        times = [wintypes.FILETIME() for _ in range(4)]
        handle = wintypes.HANDLE(windows.OpenProcess(0x1000, False, number))  # may only look
        known = windows.GetProcessTimes(handle, *map(ctypes.byref, times))
        windows.CloseHandle(handle)
        return (times[0].dwHighDateTime << 32) + times[0].dwLowDateTime if known else 0

    parents, entry = {}, Entry(size=ctypes.sizeof(Entry))
    snapshot = wintypes.HANDLE(windows.CreateToolhelp32Snapshot(2, 0))
    more = windows.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        parents[entry.pid] = entry.parent
        more = windows.Process32NextW(snapshot, ctypes.byref(entry))
    windows.CloseHandle(snapshot)
    found = [pid]
    for parent in found:  # Windows uses numbers again, so a program that is older than its "parent" belongs to somebody else
        found += [child for child, its_parent in parents.items() if its_parent == parent and child not in found and get_birth(child) >= get_birth(parent) > 0]
    return found


def run_program(command, text, folder, timeout):
    """Like subprocess.run, but the time limit also ends what the program started. An agent from npm is a .cmd file that
    starts another program, and that one would go on and keep us waiting. Returns the same, with text."""
    with tempfile.TemporaryFile() as question:  # no pipe, because a program that hangs before it reads would keep us writing
        question.write(text.encode("utf-8", errors="replace"))
        question.seek(0)
        process = subprocess.Popen(command, cwd=folder, stdin=question, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=os.name != "nt")
        try:
            output, problem = process.communicate(timeout=timeout)
        except BaseException:  # also Ctrl+C
            stop(process)
            raise
    return subprocess.CompletedProcess(command, process.returncode, output.decode("utf-8", errors="replace"), problem.decode("utf-8", errors="replace"))


def git(project, *arguments, text=None, index=None, timeout=120):
    """Run Git and return its output. A problem becomes a ValueError with Git's own words."""
    environment = {**os.environ, **QUIET}
    if index:
        environment["GIT_INDEX_FILE"] = str(index)
    process = subprocess.Popen(
        ["git", *get_options(), *arguments], cwd=project, env=environment, start_new_session=os.name != "nt",
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        output, problem = process.communicate(None if text is None else text.encode("utf-8"), timeout)
    except subprocess.TimeoutExpired:
        stop(process)
        raise ValueError("GitHub didn't answer in time.")
    if process.returncode != 0:
        raise ValueError(problem.decode("utf-8", errors="replace").strip() or "Git stopped without a reason.")
    return output.decode("utf-8", errors="replace").strip()


def check_name(person):
    """GitHub names contain only letters, numbers and dashes, so they are safe in a path."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", person):
        raise ValueError(f'"{person}" isn\'t a GitHub name.')
