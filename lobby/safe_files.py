"""Decide which files may leave this computer by themselves.

Git's ignore list isn't enough, because beginners often forget to ignore .env.
This can't recognise every secret, so the person is told that before they agree.
"""
import re
from pathlib import Path

from lobby.git_tools import git
from lobby.secrets_filter import KNOWN_KEYS, PASSWORD_IN_ADDRESS, PRIVATE_KEY

MAX_SIZE = 5 * 1024 * 1024
EXAMPLE_FILES = {".env.example", ".env.sample", ".env.template"}
SECRET_NAME = re.compile(
    r"\.env.*|.+\.env"                              # .env, .env.local, .envrc, prod.env
    r"|.+\.(pem|key|p12|pfx|jks|keystore)"
    r"|id_(rsa|dsa|ecdsa|ed25519).*"
    r"|\.npmrc|\.pypirc|\.netrc"
    r"|credentials\.json|service-account.*\.json|secrets\.(toml|ya?ml|json)",
    re.IGNORECASE,
)
OWN_COMPUTER = re.compile(r"\w+://[^\s/@]+@(localhost|127\.0\.0\.1)\b")


def has_secret_name(name):
    file_name = Path(name).name
    is_public = file_name in EXAMPLE_FILES or file_name.endswith(".pub")
    return bool(SECRET_NAME.fullmatch(file_name)) and not is_public


def contains_secret(text):
    """Only clear secrets count. A line like password = form["password"] is normal code."""
    text = text.replace("\0", "")  # some Windows programs put an invisible character between letters
    text = OWN_COMPUTER.sub("", text)  # a password for a database on this laptop isn't a secret
    return any(pattern.search(text) for pattern in (KNOWN_KEYS, PRIVATE_KEY, PASSWORD_IN_ADDRESS))


def find_secret_in_commits(project, commits):
    """Return the first file with a secret that these commits added, or None."""
    # -m also looks inside merges, and --text also looks inside files that Git calls binary.
    changes = git(project, "log", "-p", "-m", "--text", "--no-ext-diff", "--no-textconv", "--format=", *commits)
    for change in re.split(r"^diff --git ", changes, flags=re.MULTILINE)[1:]:
        name = change.splitlines()[0].split(" b/")[-1]
        added = "\n".join(line[1:] for line in change.splitlines() if line.startswith("+"))
        is_deleted = "\ndeleted file mode" in change
        if not is_deleted and has_secret_name(name) or contains_secret(added):
            return name
    return None


def list_changed_files(project):
    changed = git(project, "diff", "--name-only", "-z", "HEAD")
    new = git(project, "ls-files", "-z", "--others", "--exclude-standard")
    return sorted({name for name in (changed + "\0" + new).split("\0") if name})


def find_unsafe_files(project):
    """Return the changed files that must stay here, and why."""
    unsafe = []
    for name in list_changed_files(project):
        path = Path(project) / name
        if not path.is_file():
            continue  # a deleted file can't leak anything
        if has_secret_name(name):
            unsafe.append({"name": name, "why": "secret file"})
        elif path.stat().st_size > MAX_SIZE:
            unsafe.append({"name": name, "why": "larger than 5 MB"})
        elif contains_secret(path.read_text(encoding="utf-8", errors="replace")):
            unsafe.append({"name": name, "why": "contains a key or password"})
    return unsafe
