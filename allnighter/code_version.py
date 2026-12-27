"""Give the current code a fingerprint, so we can tell when it changes."""
import hashlib
import subprocess
from pathlib import Path

# Folders that change without the project's code changing.
IGNORED_FOLDERS = {
    ".git", ".allnighter", ".claude", ".codex", ".agents",
    "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv",
}


def run_git(project, *arguments):
    """Run Git and return its output, or None if this isn't a Git project."""
    try:
        result = subprocess.run(["git", *arguments], cwd=project, capture_output=True)
    except FileNotFoundError:  # Git isn't installed
        return None
    return result.stdout.decode("utf-8", errors="replace") if result.returncode == 0 else None


def list_changed_names(project):
    """Names of files that were changed but not committed yet."""
    as_written = ["-c", "core.quotepath=false"]  # otherwise Git writes "\303\251" for é
    changed = run_git(project, *as_written, "diff", "--name-only", "--relative", "HEAD") or ""
    new = run_git(project, *as_written, "ls-files", "--others", "--exclude-standard") or ""
    return sorted(set(changed.splitlines() + new.splitlines()))[:500]


def list_project_files(project):
    """List the project's files, leaving out anything Git ignores."""
    names = run_git(project, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if names is not None:
        paths = [Path(name) for name in names.split("\0") if name]
    else:
        paths = [path.relative_to(project) for path in Path(project).rglob("*")]

    return sorted(path for path in set(paths) if not IGNORED_FOLDERS.intersection(path.parts))


def get_code_version(project):
    """The same code always gives the same version. Any edit gives a new one."""
    fingerprint = hashlib.sha256()
    for path in list_project_files(project):
        full_path = Path(project) / path
        if full_path.is_file():
            fingerprint.update(path.as_posix().encode())
            # Windows and Mac can store the same code with different line endings.
            content = full_path.read_bytes().replace(b"\r\n", b"\n")
            fingerprint.update(hashlib.sha256(content).digest())
    return fingerprint.hexdigest()[:16]
