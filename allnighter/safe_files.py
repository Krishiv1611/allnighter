"""Decide which files may leave this computer by themselves.

Git's ignore list isn't enough, because beginners often forget to ignore .env.
This can't recognise every secret, so the person is told that before they agree.
"""
import os
import re
from pathlib import Path

from allnighter.git_tools import git
from allnighter.secrets_filter import KNOWN_KEYS, PASSWORD_IN_ADDRESS, PRIVATE_KEY

MAX_SIZE = 5 * 1024 * 1024
EXAMPLE_ENDINGS = (".example", ".sample", ".template", ".pub")  # these are meant to be shared
SECRET_NAME = re.compile(
    r"\.env.*|.+\.env"                              # .env, .env.local, .envrc, prod.env
    r"|.+\.(pem|key|p12|pfx|jks|keystore)"
    r"|id_(rsa|dsa|ecdsa|ed25519).*"
    r"|\.pypirc|\.netrc"
    r"|credentials\.json|service-account.*\.json|secrets\.(toml|ya?ml|json)",
    re.IGNORECASE,
)
NPM_LOGIN = re.compile(r"_authToken=[^\s$]+")  # in .npmrc; ${NPM_TOKEN} is fine
# Addresses that everyone uses while developing aren't secrets: this computer, or postgres:postgres.
PRACTICE_ADDRESS = re.compile(
    r"\w+://(?:[^\s/@]+@(?:localhost|127\.0\.0\.1)\b|(\w+):(?:\1|postgres|password|root|admin|example)@)"
)


def has_secret_name(name):
    file_name = Path(name).name
    return bool(SECRET_NAME.fullmatch(file_name)) and not file_name.endswith(EXAMPLE_ENDINGS)


def find_secret(text):
    """Return the line of the first secret, or 0. Only clear ones count: password = form["password"] is normal code."""
    text = text.replace("\0", "")  # some Windows programs put an invisible character between letters
    text = PRACTICE_ADDRESS.sub("", text)
    found = [pattern.search(text) for pattern in (KNOWN_KEYS, PRIVATE_KEY, PASSWORD_IN_ADDRESS, NPM_LOGIN)]
    return min((text.count("\n", 0, match.start()) + 1 for match in found if match), default=0)


def contains_secret(text):
    return find_secret(text) > 0


def find_secret_in_commits(project, commits):
    """Return the first file with a secret that these commits added, or None."""
    # -m also looks inside merges, and --text also looks inside files that Git calls binary.
    changes = git(project, "log", "-p", "-m", "--text", "--no-ext-diff", "--no-textconv", "--format=", *commits)
    for change in re.split(r"^diff --git ", changes, flags=re.MULTILINE)[1:]:
        lines = change.split("\n")  # splitlines() would also cut at old Mac line endings
        name = lines[0].split(" b/")[-1]
        added = "\n".join(line[1:] for line in lines if line.startswith("+"))
        is_deleted = "\ndeleted file mode" in change
        if not is_deleted and has_secret_name(name) or contains_secret(added):
            return name
    return None


def list_changed_files(project):
    changed = git(project, "diff", "--name-only", "-z", "HEAD")
    new = git(project, "ls-files", "-z", "--others", "--exclude-standard")
    return sorted({name for name in (changed + "\0" + new).split("\0") if name})


DEVICES = {"nul", "con", "aux", "prn"}  # `command > nul` in Git Bash makes such a file, and Git then stops with an error


def find_unsafe_files(project):
    """Return the changed files that must stay here, and why."""
    unsafe = []
    for name in list_changed_files(project):
        path = Path(project) / name
        if os.name == "nt" and Path(name).stem.lower() in DEVICES:
            unsafe.append({"name": name, "why": "Windows can't read a file with this name"})
            continue
        if not path.is_file():
            continue  # a deleted file can't leak anything
        if has_secret_name(name):
            unsafe.append({"name": name, "why": "secret file"})
        elif path.stat().st_size > MAX_SIZE:
            unsafe.append({"name": name, "why": "larger than 5 MB"})
        elif contains_secret(path.read_text(encoding="utf-8", errors="replace")):
            unsafe.append({"name": name, "why": "contains a key or password"})
    return unsafe
