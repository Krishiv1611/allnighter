"""Give the current code a fingerprint, so we can tell when it changes."""
import hashlib
import subprocess
from pathlib import Path

# Folders that change without the project's code changing.
IGNORED_FOLDERS = {
    ".git", ".lobby", ".claude", ".codex", ".agents",
    "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv",
}


def list_project_files(project):
    """List the project's files, leaving out anything Git ignores."""
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=project,
        capture_output=True,
    )
    if result.returncode == 0:
        names = result.stdout.decode("utf-8", errors="replace").split("\0")
        paths = [Path(name) for name in names if name]
    else:  # the project doesn't use Git
        paths = [path.relative_to(project) for path in Path(project).rglob("*")]

    return sorted(path for path in set(paths) if not IGNORED_FOLDERS.intersection(path.parts))


def get_code_version(project):
    """The same code always gives the same version. Any edit gives a new one."""
    fingerprint = hashlib.sha256()
    for path in list_project_files(project):
        full_path = Path(project) / path
        if full_path.is_file():
            fingerprint.update(path.as_posix().encode())
            fingerprint.update(hashlib.sha256(full_path.read_bytes()).digest())
    return fingerprint.hexdigest()[:16]
