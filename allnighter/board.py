"""The board: facts that every agent of every teammate shares during a hackathon.

It holds the brief, the idea, tasks, decisions, evidence and the ranking, as
{key: value}. The newest value of a key wins. In team mode each person sends only
the values they wrote, so two people can never overwrite each other's file.

The hook reads the board, so this file needs only Python's standard library.
"""
import hashlib
import json
import time
from contextlib import closing
from pathlib import Path

from allnighter.code_version import get_code_version
from allnighter.git_tools import EMPTY_FOLDER, check_name, git
from allnighter.secrets_filter import hide_secrets
from allnighter.storage import connect, database_path
from allnighter.team_save import fetch_team, make_commit

ME = "me"  # who we are before there is a team
ACTIVE_EVERY = 3 * 60  # seconds between two signs of life
ACTIVE_LASTS = 12 * 60  # after this long without one, a laptop was closed or lost its internet
OF_ONE_CODE = ("check", "ranking", "final")  # results that only fit the code they were made with

CREATE_BOARD = "CREATE TABLE IF NOT EXISTS board (key TEXT PRIMARY KEY, value TEXT, person TEXT, time REAL)"
# shortcut: laptops' clocks decide what is newest, use a shared counter if clocks ever differ by minutes
SAVE_IF_NEWER = """
INSERT INTO board VALUES (?, ?, ?, ?) ON CONFLICT(key) DO UPDATE
SET value = excluded.value, person = excluded.person, time = excluded.time WHERE excluded.time > board.time
"""
# Each value of a teammate counts once. Otherwise one from a clock that runs ahead would win again with every fetch.
CREATE_RECEIVED = "CREATE TABLE IF NOT EXISTS received (place TEXT, key TEXT, time REAL, PRIMARY KEY (place, key))"


def clean(value):
    """Hide secrets in every text, however deep it is."""
    if isinstance(value, str):
        return hide_secrets(value)
    if isinstance(value, list):
        return [clean(item) for item in value]
    if isinstance(value, dict):
        return {clean(key): clean(item) for key, item in value.items()}
    return value


def open_board(project):
    connection = connect(project)
    connection.execute(CREATE_BOARD)
    connection.execute(CREATE_RECEIVED)
    return connection


def put(project, key, value):
    with closing(open_board(project)) as connection:
        connection.execute(SAVE_IF_NEWER, (key, json.dumps(clean(value)), ME, time.time()))
        connection.commit()


def read_rows(project):
    """Return {key: {"value", "person", "time"}}."""
    if not database_path(project).exists():
        return {}
    with closing(open_board(project)) as connection:
        rows = connection.execute("SELECT * FROM board ORDER BY key").fetchall()
    return {row["key"]: {**dict(row), "value": json.loads(row["value"])} for row in rows}


def read_board(project):
    """What counts now. A key whose newest value is None was removed."""
    return {key: row["value"] for key, row in read_rows(project).items() if row["value"] is not None}


def get(project, key, default=None):
    return read_board(project).get(key, default)


def list_values(board, kind):
    """Every value of one kind. list_values(board, "task") returns {"1": ..., "2": ...}."""
    return {key.removeprefix(kind + "/"): value for key, value in board.items() if key.startswith(kind + "/")}


def claim(project, key, holder, lasts):
    """Say "I'm doing this". Returns who has it. A claim ends by itself, so a crashed agent blocks nobody for long.

    shortcut: two laptops that claim in the same few seconds both get it, use claim_work's Git claims if that hurts
    """
    now = time.time()
    with closing(open_board(project)) as connection:
        connection.execute("BEGIN IMMEDIATE")  # two agents on this laptop can't both get it
        row = connection.execute("SELECT value, time FROM board WHERE key = ?", (key,)).fetchone()
        if row and now - row["time"] < lasts and json.loads(row["value"]) not in (holder, ""):
            return json.loads(row["value"])
        connection.execute(SAVE_IF_NEWER, (key, json.dumps(holder), ME, now))
        connection.commit()
    return holder


def release(project, holder, since=0):
    """Give back what this holder claimed after `since`. "krish/" means any of krish's agents. Returns the names."""
    names = [
        key.removeprefix("claim/") for key, row in read_rows(project).items()
        if key.startswith("claim/") and row["value"] and row["value"].startswith(holder) and row["time"] >= since
    ]
    for name in names:
        put(project, f"claim/{name}", "")
    return names


def renew(project, holder, after, lasts):
    """Say "I'm still doing this". The hook calls it often, so it writes only when the claim is older than `after`."""
    for key, row in read_rows(project).items():
        if key.startswith("claim/") and row["value"] == holder and after < time.time() - row["time"] < lasts:
            put(project, key, holder)


def say_active(project, person, what):
    """Tell the team that this person's app or agent is at work. Called often, so it writes only every few minutes.

    Returns True if it wrote something.
    """
    row = read_rows(project).get(f"active/{person}/{what}")
    is_due = not row or not row["value"] or time.time() - row["time"] > ACTIVE_EVERY
    if is_due:
        put(project, f"active/{person}/{what}", True)
    return is_due


# ---------- Sharing it with the team ----------

def my_place(project, me):
    """One place for each folder, because one person can have the project in several folders."""
    return f"{me}/{hashlib.sha256(str(Path(project).resolve()).encode()).hexdigest()[:8]}"


def has_new_values(project, sent):
    return any(row["person"] == ME and row["time"] > sent for row in read_rows(project).values())


def has_own_values(project, me):
    """False if this database is new or was lost. GitHub may then know more about our own work than we do."""
    with closing(open_board(project)) as connection:
        return connection.execute("SELECT 1 FROM received WHERE place = ? AND key = ''", (my_place(project, me),)).fetchone() is not None


def send_board(project, team_url, me, sent):
    """Send what we wrote, if anything is newer than `sent`. Returns the time of our newest value."""
    check_name(me)
    if not has_own_values(project, me):  # otherwise an empty database would replace the team's copy of our work
        fetch_team(project, team_url)
        receive_board(project, me)
    mine = [row for row in read_rows(project).values() if row["person"] == ME]
    newest = max((row["time"] for row in mine), default=0)
    if newest > sent:
        place = f"refs/allnighter-board/{my_place(project, me)}"
        commit = make_commit(project, me, EMPTY_FOLDER, f"Allnighter board\n\n{json.dumps(mine)}")
        git(project, "push", "--no-verify", "--force", team_url, f"{commit}:{place}")
    return max(newest, sent)


def receive_board(project, me):
    """Add what teammates wrote, after a fetch. If our own database was lost, also what we wrote ourselves."""
    is_new, version, ours = not has_own_values(project, me), "", read_board(project)
    names = git(project, "for-each-ref", "--format=%(refname)", "refs/allnighter-team-board").splitlines()
    rows, seen = [], []
    with closing(open_board(project)) as connection:
        known = {(row["place"], row["key"]): row["time"] for row in connection.execute("SELECT * FROM received")}
    for name in names:
        place = name.removeprefix("refs/allnighter-team-board/")
        is_mine = place == my_place(project, me)
        if is_mine and not is_new:
            continue
        person = ME if is_mine else place.partition("/")[0]
        try:
            values = json.loads(git(project, "log", "-1", "--format=%b", name))
            new = [row for row in values if row["time"] > known.get((place, row["key"]), 0)]
            for row in new:
                if row["key"] in OF_ONE_CODE and row["key"] in ours:  # two laptops with different code would replace each other's results for ever
                    version = version or get_code_version(project)
                    if row["value"] and ours[row["key"]]["code_version"] == version != row["value"]["code_version"]:
                        continue
                # A clock that runs ahead must not make a value impossible to replace.
                rows.append((row["key"], json.dumps(clean(row["value"])), person, min(row["time"], time.time())))
            seen += [(place, row["key"], row["time"]) for row in new]
        except (ValueError, TypeError, KeyError):
            continue  # not something Allnighter wrote
    if is_new:
        seen.append((my_place(project, me), "", time.time()))
    if seen:
        with closing(open_board(project)) as connection:
            connection.executemany(SAVE_IF_NEWER, rows)
            connection.executemany("INSERT OR REPLACE INTO received VALUES (?, ?, ?)", seen)
            connection.commit()
