"""The board: facts that every agent of every teammate shares during a hackathon.

It holds the brief, the idea, tasks, decisions, evidence and the ranking, as
{key: value}. The newest value of a key wins. In team mode each person sends only
the values they wrote, so two people can never overwrite each other's file.

The hook reads the board, so this file needs only Python's standard library.
"""
import hashlib
import json
import platform
import sys
import time
from contextlib import closing
from pathlib import Path

from allnighter.code_version import get_code_version
from allnighter.git_tools import EMPTY_FOLDER, check_name, git
from allnighter.secrets_filter import hide_secrets
from allnighter.sessions import note_session
from allnighter.storage import connect, database_path
from allnighter.team_save import fetch_team, make_commit

ME = "me"  # who we are before there is a team
ACTIVE_EVERY = 3 * 60  # seconds between two signs of life
ACTIVE_LASTS = 12 * 60  # after this long without one, a laptop was closed or lost its internet
OF_ONE_CODE = ("check", "final")  # results that only fit the code they were made with

CREATE_BOARD = "CREATE TABLE IF NOT EXISTS board (key TEXT PRIMARY KEY, value TEXT, person TEXT, time REAL)"
# shortcut: laptops' clocks decide what is newest, use a shared counter if clocks ever differ by minutes. A clock that ran ahead and was
# corrected also sends nothing until it has caught up
SAVE_IF_NEWER = """
INSERT INTO board VALUES (?, ?, ?, ?) ON CONFLICT(key) DO UPDATE
SET value = excluded.value, person = excluded.person, time = excluded.time WHERE excluded.time > board.time
"""
# What this laptop writes now always counts, also if its clock stood still or was set back.
SAVE_OURS = """
INSERT INTO board VALUES (?, ?, ?, ?) ON CONFLICT(key) DO UPDATE
SET value = excluded.value, person = excluded.person, time = MAX(excluded.time, board.time + 0.001)
"""
# Each value of a teammate counts once. Otherwise one from a clock that runs ahead would win again with every fetch.
KEEP_WHEN_JOINING = ("about/", "finding/", "lessons/", "talk/", "usage/", "used/", "active/", "person/", "opener/")  # what we know and did. No plan, and no note, because every agent follows notes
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
        connection.execute(SAVE_OURS, (key, json.dumps(clean(value)), ME, time.time()))
        connection.commit()


def add_number(project, key, number):
    """Several agents count at the same moment, so nobody may read an old sum in between."""
    with closing(open_board(project)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT value FROM board WHERE key = ?", (key,)).fetchone()
        connection.execute(SAVE_OURS, (key, json.dumps((json.loads(row["value"]) or 0 if row else 0) + number), ME, time.time()))
        connection.commit()


def add_usage(project, person, agent, tokens):
    add_number(project, f"usage/{person}/{agent}", tokens)


def book_spent(project, person):
    """Count the questions that Python asked agents, whichever command did it. Emptied here, so nothing counts twice."""
    model = sys.modules.get("allnighter.agent_model")  # it's slow to load, and without it nobody asked anything
    while model and model.spent:
        agent, tokens, *step = model.spent.pop(0)
        add_usage(project, person, agent, tokens)
        note_session(project, step[0] if step else "", agent, tokens)


def read_rows(project):
    """Return {key: {"value", "person", "time"}}."""
    if not database_path(project).exists():
        return {}
    with closing(open_board(project)) as connection:
        rows = connection.execute("SELECT * FROM board ORDER BY key").fetchall()
    return {row["key"]: {**dict(row), "value": json.loads(row["value"])} for row in rows}


def read_board(project):
    """What counts now, as {key: value}."""
    return make_board(read_rows(project))


def make_board(rows):
    """The same from rows that we have read already. A key whose newest value is None was removed."""
    return join_parts({key: row["value"] for key, row in rows.items() if row["value"] is not None})


def join_parts(board):
    """Several members test at the same moment, and rank one after another. Each result has a key of its own, so none replaces another. Here they come together."""
    if looks := list_values(board, "look"):
        begun = max(look["begun"] for look in looks.values())  # the newest round
        looks = {name: look for name, look in looks.items() if look["begun"] == begun}
        newest = max(looks.values(), key=lambda look: look["time"])
        board["test"] = {
            "looks": looks, "begun": begun, "due": newest.get("due"), "round": newest["round"], "time": newest["time"], "code_version": newest["code_version"],
            "serious": sum(look["serious"] for look in looks.values()),
        }
    if ranked := list_values(board, "ranked"):
        board["history"] = [*board.get("history", []), *sorted(ranked.values(), key=lambda entry: entry["time"])][-20:]
    return board


def get(project, key, default=None):
    return read_board(project).get(key, default)


def list_values(board, kind):
    """Every value of one kind. list_values(board, "task") returns {"1": ..., "2": ...}."""
    return {key.removeprefix(kind + "/"): value for key, value in board.items() if key.startswith(kind + "/")}


def claim(project, key, holder, lasts):
    """Say "I'm doing this" on this laptop. Returns who has it. A claim ends by itself, so a crashed agent blocks nobody for long.

    In a team, take() in locks.py asks GitHub first, because another laptop's claims arrive here only after a while.
    """
    now = time.time()
    with closing(open_board(project)) as connection:
        connection.execute("BEGIN IMMEDIATE")  # two agents on this laptop can't both get it
        row = connection.execute("SELECT value, time FROM board WHERE key = ?", (key,)).fetchone()
        if row and now - row["time"] < lasts and json.loads(row["value"]) not in (holder, ""):
            return json.loads(row["value"])
        connection.execute(SAVE_OURS, (key, json.dumps(holder), ME, now))
        connection.commit()
    return holder


def release(project, holder, since=0, but=""):
    """Give back what this holder claimed after `since`, except `but`. "krish/" means any of krish's agents. Returns the names."""
    names = [
        key.removeprefix("claim/") for key, row in read_rows(project).items()
        if key.startswith("claim/") and row["value"] and row["time"] >= since and key != f"claim/{but}"
        and (row["value"] == holder or holder.endswith("/") and row["value"].startswith(holder))
    ]
    for name in names:
        put(project, f"claim/{name}", "")
    return names


def renew(project, holder, after, lasts):
    """Say "I'm still doing this". The hook calls it often, so it writes only when the claim is older than `after`."""
    for key, row in read_rows(project).items():
        if key.startswith("claim/") and row["value"] == holder and after < time.time() - row["time"] < lasts:
            put(project, key, holder)


NOT_SHOWN = "something that they don't show"


def hide_words(project, person):
    """The person doesn't share any more what they ask their agents. The name of a step stays, because it is in the plan."""
    for key, row in read_rows(project).items():
        if key.startswith(f"active/{person}/") and isinstance(row["value"], dict):
            put(project, key, {**row["value"], "what": NOT_SHOWN})


def say_active(project, person, who, what=""):
    """Tell the team that this person's app or agent is at work, and what it does. Called often, so it writes only news, or every few minutes.

    who: "app", an agent, or an agent with a second thing that it does beside its step, such as "claude+chat".
    Returns True if it wrote something.
    """
    row = read_rows(project).get(f"active/{person}/{who}")
    before = row["value"] if row and isinstance(row["value"], dict) and time.time() - row["time"] < ACTIVE_LASTS else {}
    is_news = not before or bool(what) and what != before["what"]
    if is_news or time.time() - row["time"] > ACTIVE_EVERY:
        put(project, f"active/{person}/{who}", {"what": what, "since": time.time()} if is_news else before)
        return True
    return False


def say_done(project, person, who):
    put(project, f"active/{person}/{who}", False)


def say_stopped(project, person, since, fits):
    """The same for programs that were ended from outside, since they can't say it. fits(who) chooses which ones."""
    for key, row in read_rows(project).items():
        who = key.removeprefix(f"active/{person}/")
        if who != key and who != "app" and isinstance(row["value"], dict) and row["value"]["since"] >= since and fits(who):
            say_done(project, person, who)


# ---------- Sharing it with the team ----------

def my_place(project, me):
    """One place for each folder on each computer, because one person can have the project several times."""
    return f"{me}/{hashlib.sha256(f'{platform.node()} {Path(project).resolve()}'.encode()).hexdigest()[:8]}"


def has_new_values(project, sent):
    return any(row["person"] == ME and row["time"] > sent for row in read_rows(project).values())


def has_own_values(project, me):
    """False if this database is new or was lost. GitHub may then know more about our own work than we do."""
    with closing(open_board(project)) as connection:
        return connection.execute("SELECT 1 FROM received WHERE place = ? AND key = ''", (my_place(project, me),)).fetchone() is not None


def pack_board(project, team_url, me, sent):
    """Put what we wrote into a commit, if anything is newer than `sent`. Returns (the commit or "", its place, the time of our newest value)."""
    check_name(me)
    if not has_own_values(project, me):  # otherwise an empty database would replace the team's copy of our work
        fetch_team(project, team_url)
        receive_board(project, me)
    mine = [row for row in read_rows(project).values() if row["person"] == ME]
    newest = max((row["time"] for row in mine), default=0)
    commit = make_commit(project, me, EMPTY_FOLDER, f"Allnighter board\n\n{json.dumps(mine)}") if newest > sent else ""
    return commit, f"refs/allnighter-board/{my_place(project, me)}", max(newest, sent)


def holds_plan(text):
    """Is there a plan among what a teammate wrote?"""
    try:
        return any(row["key"] in ("brief", "idea", "ours") and row["value"] for row in json.loads(text))
    except (ValueError, TypeError, KeyError):
        return False  # not something Allnighter wrote


def is_new_in_a_plan(project, me):
    """True if this laptop was never in the team, and the team has a plan. Needs a fetch before."""
    names = git(project, "for-each-ref", "--format=%(refname)", "refs/allnighter-team-board").splitlines()
    return not has_own_values(project, me) and any(holds_plan(git(project, "log", "-1", "--format=%b", name)) for name in names)


def forget_own_plan(project):
    """Also what we deleted, because "nothing" with a newer time would delete the team's. Returns what was there."""
    old = {key: value for key, value in read_board(project).items() if not key.startswith(KEEP_WHEN_JOINING)}
    with closing(open_board(project)) as connection:
        connection.executemany("DELETE FROM board WHERE key = ?", [(key,) for key in read_rows(project) if not key.startswith(KEEP_WHEN_JOINING)])
        connection.commit()
    return old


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
            for row in [row for row in values if row["time"] > known.get((place, row["key"]), 0)]:
                if row["key"] in OF_ONE_CODE and row["key"] in ours:  # two laptops with different code would replace each other's results for ever
                    version = version or get_code_version(project)
                    if row["value"] and ours[row["key"]]["code_version"] == version != row["value"]["code_version"]:
                        continue  # later, our code can be the same as theirs
                # A clock that runs ahead must not make a value impossible to replace.
                rows.append((row["key"], json.dumps(clean(row["value"])), person, min(row["time"], time.time())))
                seen.append((place, row["key"], row["time"]))
        except (ValueError, TypeError, KeyError):
            continue  # not something Allnighter wrote
    if is_new:
        seen.append((my_place(project, me), "", time.time()))
    if seen:
        with closing(open_board(project)) as connection:
            connection.executemany(SAVE_IF_NEWER, rows)
            connection.executemany("INSERT OR REPLACE INTO received VALUES (?, ?, ?)", seen)
            connection.commit()
