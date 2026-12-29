"""One member at a time, in the whole team: for the video, the search for rivals, the ranking, and for each task.

A teammate's board arrives only after a while, so two people could both think that a step is free. That's why a lock is
a place on GitHub, refs/allnighter-locks/<name>. GitHub changes it only for someone who knows what is there right now.
So if two ask in the same second, one gets it, and the other hears who was faster.

The board says who does what as well, because every page shows it. What our own board says about our claims reaches the
locks with the next push, together with the results. So nobody sees a free step without its result.

This file belongs to the hook too, so it needs only Python's standard library.
"""
import json
import threading
import time
from contextlib import closing, contextmanager
from functools import wraps

from allnighter.board import ME, claim, my_place, open_board, pack_board, put, read_rows, receive_board
from allnighter.git_tools import EMPTY_FOLDER, git
from allnighter.team_save import fetch_team, make_commit

WORK_LASTS = 45 * 60  # after this long without a sign of life, another agent may take over a step or a task
RENEW_AFTER = 10 * 60
CLOCKS_DIFFER = 15 * 60  # seconds. A lock that is older than this and WORK_LASTS together is old on every laptop
ONE_AT_A_TIME = ("hunt", "rank", "video")  # two of these at once would waste hours, or replace each other's result
ENDS_WITH_TURN = ("hunt", "rank")  # Python takes these locks again when the agent goes on, so one that waits for its person must not block the team
FREE = ""

# What we know about each lock: when this laptop saw this commit first, and our own holder's name if we have it.
CREATE_LOCKS = "CREATE TABLE IF NOT EXISTS locks (name TEXT PRIMARY KEY, commit_id TEXT, seen REAL, mine TEXT)"


# ---------- What is on GitHub ----------

def read_locks(project):
    """{name: {"commit", "holder", "place", "time"}} of the last fetch."""
    locks, places = {}, "refs/allnighter-team-locks/"
    for line in git(project, "for-each-ref", "--format=%(objectname) %(refname)", places).splitlines():
        commit, _, name = line.partition(" ")
        try:
            locks[name.removeprefix(places)] = {**json.loads(git(project, "log", "-1", "--format=%b", commit)), "commit": commit}
        except (ValueError, TypeError):
            continue  # not something Allnighter wrote
    return locks


def open_locks(project):
    connection = open_board(project)
    connection.execute(CREATE_LOCKS)
    return connection


def notice_locks(project):
    """Remember when we saw each lock first. Laptops' clocks differ, so its age counts from then. Returns the locks with "seen"."""
    locks, now = read_locks(project), time.time()
    with closing(open_locks(project)) as connection:
        for name, lock in locks.items():
            connection.execute(
                "INSERT INTO locks VALUES (?, ?, ?, '') ON CONFLICT(name) DO UPDATE SET commit_id = excluded.commit_id, seen = excluded.seen"
                " WHERE commit_id != excluded.commit_id", (name, lock["commit"], now))
        connection.commit()
        seen = {row["name"]: row["seen"] for row in connection.execute("SELECT name, seen FROM locks")}
    return {name: {**lock, "seen": seen[name]} for name, lock in locks.items()}


def is_held(lock):
    """False if its holder gave no sign of life for too long, for example because a laptop was closed."""
    now = time.time()
    return bool(lock and lock["holder"]) and now - lock["seen"] < WORK_LASTS and now - lock["time"] < WORK_LASTS + CLOCKS_DIFFER


def make_lock(project, me, holder):
    return make_commit(project, me, EMPTY_FOLDER, f"Allnighter lock\n\n{json.dumps({'holder': holder, 'place': my_place(project, me), 'time': time.time()})}")


def remember(project, name, commit, mine):
    with closing(open_locks(project)) as connection:
        connection.execute("INSERT OR REPLACE INTO locks VALUES (?, ?, ?, ?)", (name, commit, time.time(), mine))
        connection.commit()


def push_lock(project, url, name, old, new):
    """Works only if the lock on GitHub is still the one that we know. Empty means: only if there is none."""
    place = f"refs/allnighter-locks/{name}"
    git(project, "push", "--no-verify", f"--force-with-lease={place}:{old}", url, f"{new}:{place}")


# ---------- Taking and giving back ----------

def find_holder(rows, name):
    """Who is doing this right now, such as "krish/claude", or ""."""
    row = rows.get(f"claim/{name}")
    return row["value"] if row and row["value"] and time.time() - row["time"] < WORK_LASTS else ""


def take(project, team, name, holder, anyway=False):
    """Say "I'm doing this". Returns who has it, which is `holder` if it worked. anyway: also if somebody else has it."""
    lasts = 0 if anyway else WORK_LASTS
    if team is None:
        return claim(project, f"claim/{name}", holder, lasts)
    rows = read_rows(project)
    if find_holder(rows, name) == holder and rows[f"claim/{name}"]["person"] == ME:
        put(project, f"claim/{name}", holder)  # it's ours already, and we still do it
        return holder
    for _ in range(3):
        try:
            fetch_team(project, team["url"])
            receive_board(project, team["me"])
        except ValueError as error:
            if name in ONE_AT_A_TIME and not anyway:
                raise ValueError(f"Only one member at a time does this, and I can't see what the others do, because GitHub can't be reached. Try again in a minute. {error}")
            break  # offline. Two people may now do the same task, but nobody has to stop
        owner = find_holder(read_rows(project), name)  # somebody on this laptop, or a teammate whose Allnighter knows no locks yet
        if owner and not anyway:
            return owner
        lock = notice_locks(project).get(name)
        if not anyway and is_held(lock) and lock["place"] != my_place(project, team["me"]):
            return lock["holder"]
        new = make_lock(project, team["me"], holder)
        try:
            push_lock(project, team["url"], name, lock["commit"] if lock else "", new)
        except ValueError:
            continue  # somebody was faster, so look who it is
        remember(project, name, new, holder)
        break
    else:
        return "a teammate"
    return claim(project, f"claim/{name}", holder, lasts)


@contextmanager
def hold(project, name):
    """For what Python does itself, such as the ranking. Nothing happens if an agent of this laptop took the step already."""
    from allnighter.team_sync import read_team, start_saving  # it needs this file

    team, rows = read_team(project), read_rows(project)
    person = team["me"] if team else "me"
    is_ours = find_holder(rows, name).startswith(f"{person}/") and rows[f"claim/{name}"]["person"] == ME
    if not is_ours:
        owner = take(project, team, name, f"{person}/allnighter")
        if owner != f"{person}/allnighter":
            raise ValueError(f"{owner.partition('/')[0]} is doing this right now, and only one member at a time can. You see the result here as soon as it's ready.")
        if team:
            start_saving(project, now=True)  # so that the others see it at once, and not in a few minutes
    is_over, holder = threading.Event(), find_holder(read_rows(project), name)

    def stay():  # judges with the highest effort can need longer than a lock lasts, and no hook speaks for Python
        while not is_over.wait(RENEW_AFTER):
            put(project, f"claim/{name}", holder)
            if team:
                start_saving(project)

    threading.Thread(target=stay, daemon=True).start()
    try:
        yield
    finally:
        is_over.set()
        if not is_ours and find_holder(read_rows(project), name) == f"{person}/allnighter":
            put(project, f"claim/{name}", FREE)


def only_one_member(name):
    """For a function that belongs to one member at a time, whoever calls it: a step, a button or a command. It begins with the project."""
    def wrap(function):
        @wraps(function)
        def run(project, *arguments, **options):
            with hold(project, name):
                return function(project, *arguments, **options)
        return run
    return wrap


def list_own(project, agent):
    """What this agent of ours is doing, as names of locks."""
    return [
        key.removeprefix("claim/") for key, row in read_rows(project).items()
        if key.startswith("claim/") and row["value"] and row["person"] == ME and row["value"].endswith(f"/{agent}")
    ]


def end_turn(project, agent):
    """This agent did a step and stopped, finished or not. It may wait for an answer for hours."""
    for name in list_own(project, agent):
        if name in ENDS_WITH_TURN:
            put(project, f"claim/{name}", FREE)


def set_free(project, team, person, name):
    """A person says that whoever does this has stopped. A teammate's lock on GitHub has to go too, or nobody could take it for a long time."""
    if team and read_rows(project)[f"claim/{name}"]["person"] != ME:
        fetch_team(project, team["url"])  # without GitHub the lock would stay, so this must fail
        take(project, team, name, f"{person}/app", anyway=True)
    put(project, f"claim/{name}", FREE)


def is_lost(project, name):
    """True if a teammate took over what we were doing, for example while this laptop slept."""
    row = read_rows(project).get(f"claim/{name}")
    return bool(row and row["value"]) and row["person"] != ME


# ---------- Telling the team ----------

def list_changes(project, me):
    """What we gave back, or still do, since the last push: [(name, the commit on GitHub, the new one, our holder)]."""
    rows, changes, there = read_rows(project), [], read_locks(project)
    with closing(open_locks(project)) as connection:
        ours = connection.execute("SELECT * FROM locks WHERE mine != ''").fetchall()
    for lock in ours:
        now = there.get(lock["name"])
        if now and now["commit"] == lock["commit_id"] and now["place"] != my_place(project, me):
            remember(project, lock["name"], lock["commit_id"], "")  # a teammate took it while this laptop slept, so it isn't ours to free
            continue
        row = rows.get(f"claim/{lock['name']}") or {"value": FREE, "time": 0, "person": ME}
        holder = (row["value"] or FREE) if row["person"] == ME else FREE
        if not holder or holder != lock["mine"] or row["time"] > lock["seen"] + RENEW_AFTER:
            changes.append((lock["name"], lock["commit_id"], make_lock(project, me, holder), holder))
    return changes


def send_board(project, team_url, me, sent):
    """Send what we wrote since `sent`, and our locks. Returns the time of our newest value."""
    commit, place, newest = pack_board(project, team_url, me, sent)
    changes = list_changes(project, me)
    board = [f"+{commit}:{place}"] if commit else []
    try:
        if board or changes:
            leases = [f"--force-with-lease=refs/allnighter-locks/{name}:{old}" for name, old, _, _ in changes]
            git(project, "push", "--no-verify", "--atomic", *leases, team_url, *board, *(f"{new}:refs/allnighter-locks/{name}" for name, _, new, _ in changes))
    except ValueError:
        if not changes:
            raise
        if board:
            git(project, "push", "--no-verify", team_url, *board)
        for name, old, new, _ in changes:  # one of them belongs to somebody else by now. The others still have to arrive
            try:
                push_lock(project, team_url, name, old, new)
            except ValueError as error:
                if "rejected]" not in str(error):  # GitHub is away, so the lock is still there and we try again
                    raise
    for name, _, new, holder in changes:
        remember(project, name, new, holder)
    return newest
