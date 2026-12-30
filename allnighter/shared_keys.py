"""Keys and settings that the team shares: typed once on the page Team, and written into .env on every laptop.

A value travels locked, so that only the laptops of today's members can open it. The team's private repository, the notes and
the agents' context never hold a readable one. Git's own openssl locks and opens them, so this needs no other package.
"""
import hashlib
import json
import os
import re
import secrets
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from allnighter.board import ME, list_values, make_board, my_place, put, read_rows
from allnighter.code_version import run_git
from allnighter.git_tools import git, run_program, wait_for_lock
from allnighter.people import list_names
from allnighter.safe_files import contains_secret
from allnighter.settings import find_parts, read_file, read_package, write_file
from allnighter.setup_project import keep_out_of_git

FILES = (".env", ".env.local")  # the last one counts more, as in Next.js and Vite
EXAMPLE = re.compile(r"\.env.*\.(?:example|sample|template)|\.env\.(?:example|sample|template).*|env\.example", re.IGNORECASE)
# The right side stays exactly as it was written, with its quotes, because "a\nb" and a\nb mean different things.
LINE = re.compile(r"^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=[ \t]*(\"[^\"\n]*\"|'[^'\n]*'|[^\n]*?)(?:[ \t]+#[^\n]*)?[ \t]*$", re.MULTILINE)
EMPTY = ("", '""', "''")
IS_KEY = re.compile(r"KEY|TOKEN|SECRET|PASS|CREDENTIAL")
IS_PERSONAL = re.compile(r"\b(?:not|never|cannot|can't|don't|no)\b[^.;]{0,40}\b(?:shar|transfer)", re.IGNORECASE)
ABOUT_KEYS = re.compile(r"credential|\bkeys?\b|token|account", re.IGNORECASE)
COMMON_WORDS = {"api", "sdk", "the", "and", "for", "with", "app", "platform", "cloud", "data", "tool", "tools", "model", "models", "service"}
ONLY_FOR = ("-keyopt", "rsa_padding_mode:oaep", "-keyopt", "rsa_oaep_md:sha256")
SLOW = 30  # seconds


# ---------- The .env files ----------

def read_env(path):
    """{name: the right side as it's written}. The last line of a name counts, as everywhere."""
    try:
        return dict(LINE.findall(path.read_text(encoding="utf-8-sig", errors="replace")))
    except FileNotFoundError:
        return {}


def name_parts(project):
    return {folder.relative_to(project).as_posix(): folder for folder in find_parts(project)}


def make_id(place, name):
    return name if place == "." else f"{place}/{name}"


def split_id(project, setting):
    """Returns (its folder, its name). A teammate's laptop sent this, so it must be a folder that we have and a real name."""
    place, _, name = str(setting).rpartition("/")
    folder = name_parts(project).get(place or ".")
    if folder is None or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError(f"This project has no place for {setting} yet.")
    return folder, name


def read_own(folder, name):
    """What counts on this laptop, or ""."""
    raw = {key: value for file in FILES for key, value in read_env(folder / file).items()}.get(name, "")
    return "" if raw in EMPTY else raw


def list_examples(folder):
    return sorted(file for file in folder.glob("*env*") if file.is_file() and EXAMPLE.fullmatch(file.name))


def choose_file(folder, name):
    """Where this name stands already, or else the file that this part of the project reads."""
    there = [folder / file for file in FILES if (folder / file).is_file()]
    if used := [file for file in there if name in read_env(file)]:
        return used[-1]
    if there:
        return there[-1]
    package = read_package(folder)
    wants_local = {"next", "vite"} & {*package.get("dependencies", {}), *package.get("devDependencies", {})} or any(".env.local" in file.read_text(encoding="utf-8", errors="replace") for file in list_examples(folder))
    return folder / FILES[bool(wants_local)]


def need_hidden(project, file):
    """Git must never see this file, or the next push would show the key."""
    name = file.relative_to(project).as_posix()
    if run_git(project, "rev-parse", "--git-dir") is None:
        return
    if run_git(project, "ls-files", "--", name):
        raise ValueError(f"Git keeps {name} already, so everybody who can see the code would see the key. Take it out first: git rm --cached {name}")
    if run_git(project, "check-ignore", "-q", "--", name) is None:
        keep_out_of_git(project, [file.name])
        if run_git(project, "check-ignore", "-q", "--", name) is None:
            raise ValueError(f"Git doesn't ignore {name}. Add {file.name} to .gitignore first.")


def write_env(project, folder, name, raw):
    """Change one line, or add it. Everything else in the file stays as it is."""
    file = choose_file(folder, name)
    need_hidden(project, file)
    with open(file, encoding="utf-8", newline="") if file.exists() else open(os.devnull) as old:
        text = old.read()
    end = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    places = [number for number, line in enumerate(lines) if (found := LINE.fullmatch(line.removeprefix("\ufeff"))) and found[1] == name]
    if places:
        lines[places[-1]] = f"{name}={raw}"
    else:
        lines = [*(lines[:-1] if lines[-1] == "" else lines), f"{name}={raw}", ""]
    new = Path(project) / ".allnighter" / f"env-{secrets.token_hex(4)}.new"  # Git ignores this folder, also if we are stopped halfway
    try:
        with open(new, "w", encoding="utf-8", newline="", opener=lambda path, flags: os.open(path, flags, 0o600)) as out:
            out.write(end.join(lines))
        new.replace(file)
    finally:
        new.unlink(missing_ok=True)


# ---------- Locking ----------

def run_openssl(folder, *arguments, text=""):
    """Git for Windows brings openssl along, beside its other programs."""
    beside_git = Path(git(folder, "--exec-path")).parents[1] / "bin"
    program = shutil.which("openssl", path=str(beside_git)) or shutil.which("openssl")
    if not program:
        raise ValueError("Sharing keys needs the program openssl. Git for Windows brings it along, so installing the newest Git helps.")
    result = run_program([program, *arguments], text, folder, SLOW)
    if result.returncode != 0:  # it can print a changed text and still say no
        raise ValueError("openssl couldn't do that. The newest Git for Windows brings a version that can.")
    return result.stdout


def key_folder(project):
    return Path(project) / ".allnighter" / "opener"


def get_opener(project):
    """What locks values for this laptop, as {"id", "cert"}. What opens them never leaves it."""
    folder = key_folder(project)
    if not (folder / "ready").exists():
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(mode=0o700)
        run_openssl(folder, "req", "-x509", "-newkey", "rsa:3072", "-nodes", "-keyout", "own.key", "-out", "own.crt", "-subj", "/CN=allnighter", "-days", "3650")
        (folder / "own.key").chmod(0o600)
        (folder / "ready").touch()
    cert = (folder / "own.crt").read_text(encoding="utf-8").strip()
    return {"id": hashlib.sha256(cert.encode()).hexdigest()[:16], "cert": cert}


def list_openers(board, me):
    """Only of people who are in the team today."""
    names = {name.lower() for name in list_names(board, me)}
    return {opener["id"]: opener["cert"] for place, opener in list_values(board, "opener").items() if place.partition("/")[0].lower() in names}


def lock(project, setting, raw, openers):
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        chosen = []
        for number, cert in enumerate(openers.values()):
            Path(folder, f"{number}.crt").write_text(cert + "\n", encoding="utf-8")
            chosen += ["-recip", f"{number}.crt", *ONLY_FOR]
        locked = run_openssl(folder, "cms", "-encrypt", "-binary", "-aes-256-gcm", "-outform", "PEM", *chosen, text=json.dumps({"id": setting, "raw": raw}))
    return {"locked": locked.replace("\r\n", "\n"), "for": sorted(openers)}


def unlock(project, setting, value):
    held = json.loads(run_openssl(key_folder(project), "cms", "-decrypt", "-binary", "-inform", "PEM", "-recip", "own.crt", "-inkey", "own.key", text=value["locked"]))
    if held["id"] != setting or not isinstance(held["raw"], str) or re.search(r"[\r\n\0]", held["raw"]):
        raise ValueError(f"What a teammate shared as {setting} isn't a setting.")
    return held["raw"]


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


# ---------- What we took over already ----------

def state_path(project):
    return Path(project) / ".allnighter" / "shared_keys.json"


def read_state(project):
    try:
        return {"known": {}, "problem": "", **json.loads(read_file(state_path(project)) or "{}")}
    except json.JSONDecodeError:
        return {"known": {}, "problem": ""}


def one_at_a_time(project):
    """The page and its background work can write the same .env at the same moment."""
    return wait_for_lock(Path(project) / ".allnighter" / "shared_keys.lock", SLOW, "Allnighter is just writing your settings. Try again in a moment.")


# ---------- What a hackathon forbids ----------

def find_rule(brief, name):
    """The rule that makes this key a personal one, or "". Then everybody in the team gets their own."""
    if not brief or not IS_KEY.search(name.upper()):
        return ""
    squashed, tools = name.lower().replace("_", ""), brief.get("sponsors", [])
    fits = [tool for tool in tools if any(word in squashed for word in re.findall(r"[a-z0-9]{3,}", tool["tool"].lower()) if word not in COMMON_WORDS)]
    for tool in fits:
        for text in (tool.get("credits"), tool.get("why")):
            if text and IS_PERSONAL.search(text):
                return next(part for part in re.split(r"(?<=[.;])\s+", text) if IS_PERSONAL.search(part))
    rules = [rule for rule in brief.get("must", []) if IS_PERSONAL.search(rule) and ABOUT_KEYS.search(rule)]
    return rules[0] if rules and (fits or not tools) else ""


# ---------- What the page does ----------

def need_line(name, raw):
    if raw[:1] in ("'", '"') and (len(raw) < 2 or raw[-1] != raw[0]):
        raise ValueError(f"{name} goes over several lines. Write it on one line, with \\n where a new line begins.")


def save_settings(project, me, text, is_shared, allowed=False):
    """What a person pasted: one line, or a whole .env. Returns what to tell them. An error never repeats a value."""
    found, lines = [], text.replace("\r", "").split("\n")
    for number, line in enumerate(lines, 1):
        if not line.strip() or line.strip().startswith("#"):
            continue
        match = LINE.fullmatch(line)
        if not match:
            raise ValueError(f"Line {number} isn't a setting. Write each one as NAME=value.")
        need_line(*match.groups())
        if match[2] not in EMPTY:
            found.append(match.groups())
    if not found:
        raise ValueError("There is no value in it. Write each one as NAME=value.")
    settings = list_settings(project)
    # shortcut: a name that two parts of the project use gets the same value in both, ask for the part if a project ever needs two.
    chosen = {name: [setting for setting, item in settings.items() if item["name"] == name] or [name] for name, _ in found}
    with one_at_a_time(project):
        for name, raw in found:
            for setting in chosen[name]:
                write_env(project, split_id(project, setting)[0], name, raw)
    here = f"{', '.join(chosen)} {'is' if len(chosen) == 1 else 'are'} saved on this laptop. A program that runs already reads new settings only after a restart."
    if not is_shared:
        return here
    return f"{here} {share_settings(project, me, [setting for places in chosen.values() for setting in places], allowed)}"


def share_settings(project, me, settings, allowed=False):
    """Lock our values for everybody in the team."""
    board = make_board(read_rows(project))
    rules = {setting: find_rule(board.get("brief"), setting.rpartition("/")[2]) for setting in settings}
    personal = [] if allowed else [setting for setting in settings if rules[setting]]
    with one_at_a_time(project):
        state, openers = read_state(project), list_openers(board, me)
        own = publish_opener(project, me, board)
        openers[own["id"]] = own["cert"]
        given = [setting for setting in settings if setting not in personal]
        for setting in given:
            folder, name = split_id(project, setting)
            raw = read_own(folder, name)
            if not raw:
                raise ValueError(f"{setting} has no value on this laptop.")
            need_line(name, raw)
            value = lock(project, setting, raw, openers)
            put(project, f"secret/{setting}", value)
            state["known"][setting] = {"locked": digest(value["locked"]), "raw": digest(raw)}
        write_file(state_path(project), json.dumps(state))
    said = [f"{', '.join(given)} {'goes' if len(given) == 1 else 'go'} to every teammate whose Allnighter is open, in about a minute."] if given else []
    if personal:
        said.append(f"{', '.join(personal)} stays on this laptop, because the rules say: {rules[personal[0]]}")
    return " ".join(said)


def stop_sharing(project, setting):
    put(project, f"secret/{setting}", None)
    return f"{setting} isn't shared any more. Laptops that have it keep it, so make a new key if somebody must lose it."


def use_theirs(project, setting):
    value = make_board(read_rows(project)).get(f"secret/{setting}")
    if not value:
        raise ValueError(f"Nobody shares {setting} any more.")
    with one_at_a_time(project):
        if get_opener(project)["id"] not in value["for"]:
            raise ValueError(f"{setting} isn't locked for this laptop yet. That happens by itself while the Allnighter of the person who shared it is open.")
        raw, state = unlock(project, setting, value), read_state(project)
        write_env(project, *split_id(project, setting), raw)
        state["known"][setting] = {"locked": digest(value["locked"]), "raw": digest(raw)}
        write_file(state_path(project), json.dumps(state))
    return f"{setting} is now the same as the team's."


# ---------- In the background ----------

def publish_opener(project, me, board):
    own, key = get_opener(project), f"opener/{my_place(project, me)}"
    if board.get(key) != own:
        put(project, key, own)
    return own


def receive_keys(project, me):
    """Write what teammates shared into .env, and lock our own for whoever is new. Returns True if the team should hear something."""
    with one_at_a_time(project):
        rows = read_rows(project)
        board, state = make_board(rows), read_state(project)
        before, problems = json.dumps(state), []
        own = publish_opener(project, me, board)
        has_news = board.get(f"opener/{my_place(project, me)}") != own
        openers = {**list_openers(board, me), own["id"]: own["cert"]}
        for setting, value in list_values(board, "secret").items():
            try:
                if own["id"] not in value["for"]:
                    continue  # who shared it locks it for us as soon as their app hears of this laptop
                known = state["known"].get(setting, {})
                if known.get("locked") != digest(value["locked"]):
                    folder, name = split_id(project, setting)
                    raw, ours = unlock(project, setting, value), read_own(folder, name)
                    if not ours or digest(ours) == known.get("raw"):  # a value that this person chose stays, and the page asks
                        if ours != raw:
                            write_env(project, folder, name, raw)
                    state["known"][setting] = {"locked": digest(value["locked"]), "raw": digest(raw)}
                if rows[f"secret/{setting}"]["person"] == ME and value["for"] != sorted(openers):  # only one laptop does it, or an old value could win
                    new = lock(project, setting, unlock(project, setting, value), openers)
                    put(project, f"secret/{setting}", new)
                    state["known"][setting]["locked"] = digest(new["locked"])
                    has_news = True
            except (ValueError, KeyError, TypeError, OSError) as error:
                problems.append(f"{setting}: {error}")
        state["known"] = {setting: known for setting, known in state["known"].items() if f"secret/{setting}" in board}
        state["problem"] = " ".join(problems)
        if json.dumps(state) != before:
            write_file(state_path(project), json.dumps(state))
    return has_news


# ---------- What the page shows: names and states, never a value ----------

def list_settings(project):
    """{id: {"name", "hint", "example", "raw"}} of what the examples name and what this laptop has."""
    settings = {}
    for place, folder in name_parts(Path(project)).items():
        for file in list_examples(folder):
            comment = []
            for line in file.read_text(encoding="utf-8-sig", errors="replace").splitlines():
                if line.strip().startswith("#"):
                    comment.append(line.strip().lstrip("# "))
                    continue
                if match := LINE.fullmatch(line):
                    example = "" if match[2] in EMPTY or contains_secret(line) else match[2]
                    settings.setdefault(make_id(place, match[1]), {"name": match[1], "hint": " ".join(comment)[:300], "example": example[:60]})
                comment = []
        for name in dict.fromkeys(name for file in FILES for name in read_env(folder / file)):
            settings.setdefault(make_id(place, name), {"name": name, "hint": "", "example": ""})
        for setting, item in settings.items():
            if "raw" not in item:
                item["raw"] = read_own(folder, item["name"])
    return settings


def describe_settings(project, rows, board, me):
    settings, state = list_settings(project), read_state(project)
    shared = list_values(board, "secret")
    have = {person: names for person, names in list_values(board, "keys").items() if person != me}
    shown = []
    for setting in dict.fromkeys([*settings, *shared]):
        item = settings.get(setting, {"name": setting.rpartition("/")[2], "hint": "", "example": "", "raw": ""})
        known = state["known"].get(setting, {})
        if setting in shared:
            what = "same" if item["raw"] and digest(item["raw"]) == known.get("raw") else "coming" if not known else "different" if item["raw"] else "removed"
        else:
            what = "here" if item["raw"] else "example" if item["example"] else "missing"
        row = rows.get(f"secret/{setting}", {})
        shown.append({
            "id": setting, "hint": item["hint"], "example": item["example"], "state": what, "rule": find_rule(board.get("brief"), item["name"]),
            "by": (me if row["person"] == ME else row["person"]) if setting in shared else "", "others": sorted(person for person, names in have.items() if item["name"] in names),
        })
    return {"list": shown, "problem": state["problem"]}
