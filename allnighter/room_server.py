"""The room that friends join. One person runs it with `allnighter room create`.

A code only lets someone ASK to join. The host then approves them, and from
that moment their own access key works. The key, not the code, opens the room.
"""
import hashlib
import json
import secrets
import sqlite3
import time
from contextlib import closing
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # without 0, 1, O, I and L
CODE_LIFETIME = 24 * 60 * 60  # one day, in seconds
MAX_WRONG_CODES = 20
ACTIVE_FOR = 30  # seconds since we last heard from someone

CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS room (code TEXT, code_created REAL, wrong_codes INTEGER);
CREATE TABLE IF NOT EXISTS project (first_commit TEXT);
CREATE TABLE IF NOT EXISTS members (
    id INTEGER PRIMARY KEY,
    name TEXT,
    key_hash TEXT,
    number TEXT,
    status TEXT,        -- waiting, approved or removed
    is_host INTEGER,
    branch TEXT DEFAULT '',
    files TEXT DEFAULT '[]',
    last_seen REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS handoffs (
    id INTEGER PRIMARY KEY,
    member_id INTEGER,
    time REAL,
    goal TEXT,
    text TEXT,
    agent TEXT,
    branch TEXT,
    code_version TEXT,
    unpushed INTEGER
);
"""


# ---------- What people can send (the limits stop very large messages) ----------

class JoinRequest(BaseModel):
    code: str = Field(max_length=20)
    name: str = Field(min_length=1, max_length=30, pattern=r"^[\w .-]+$")
    project: str = Field(default="", max_length=64)  # the ID of the project's first commit


class Approval(BaseModel):
    number: str = Field(max_length=4)


class Removal(BaseModel):
    name: str = Field(max_length=30)


class Handoff(BaseModel):
    goal: str = Field(max_length=2000)
    text: str = Field(max_length=50_000)
    agent: str = Field(max_length=20)
    branch: str = Field(max_length=200)
    code_version: str = Field(max_length=64)
    unpushed: bool = False


class Activity(BaseModel):
    branch: str = Field(max_length=200)
    files: list[Annotated[str, Field(max_length=300)]] = Field(max_length=500)


# ---------- Database ----------

def run_sql(database, sql, values=()):
    """Run one SQL command and return the rows as dictionaries."""
    with closing(sqlite3.connect(database, timeout=5)) as connection:
        connection.row_factory = sqlite3.Row
        rows = [dict(row) for row in connection.execute(sql, values).fetchall()]
        connection.commit()
        return rows


def hash_key(key):
    return hashlib.sha256(key.encode()).hexdigest()


def clean_code(code):
    return code.upper().replace("-", "").replace(" ", "")


def pick_number(database):
    """Pick a 4-digit number that nobody else in the room has."""
    used = {row["number"] for row in run_sql(database, "SELECT number FROM members")}
    while True:
        number = f"{secrets.randbelow(10_000):04}"
        if number not in used:
            return number


def add_member(database, name, status, is_host):
    key = secrets.token_urlsafe(32)
    number = pick_number(database)
    run_sql(
        database,
        "INSERT INTO members (name, key_hash, number, status, is_host) VALUES (?, ?, ?, ?, ?)",
        (name, hash_key(key), number, status, is_host),
    )
    return key, number


def new_code(database):
    """Replace the join code. People who are already in the room stay in."""
    letters = "".join(secrets.choice(CODE_LETTERS) for _ in range(8))
    run_sql(database, "DELETE FROM room")
    run_sql(database, "INSERT INTO room VALUES (?, ?, 0)", (letters, time.time()))
    return f"{letters[:4]}-{letters[4:]}"


def create_room(database, host_name, first_commit=""):
    """Make a new room for one project. Returns its code and the host's access key."""
    with closing(sqlite3.connect(database)) as connection:
        connection.executescript(CREATE_TABLES)
    run_sql(database, "INSERT INTO project VALUES (?)", (first_commit,))
    host_key, _ = add_member(database, host_name, "approved", is_host=True)
    return new_code(database), host_key


# ---------- The server ----------

def create_room_app(database):
    app = FastAPI(title="Allnighter room", docs_url=None, redoc_url=None, openapi_url=None)

    # These three functions check who is asking.

    def get_person(authorization: str = Header(default="")):
        key = authorization.removeprefix("Bearer ")
        people = run_sql(
            database,
            "SELECT * FROM members WHERE key_hash = ? AND status != 'removed'",
            (hash_key(key),),
        )
        if not people:
            raise HTTPException(401, "You are not in this room.")
        return people[0]

    def get_member(person=Depends(get_person)):
        if person["status"] != "approved":
            raise HTTPException(403, "The host hasn't approved you yet.")
        return person

    def get_host(member=Depends(get_member)):
        if not member["is_host"]:
            raise HTTPException(403, "Only the host can do this.")
        return member

    # Joining

    @app.post("/join")
    def join(request: JoinRequest):
        room = run_sql(database, "SELECT * FROM room")[0]
        if room["wrong_codes"] >= MAX_WRONG_CODES:
            raise HTTPException(429, "Too many wrong codes. Ask the host for a new code.")
        if not secrets.compare_digest(clean_code(request.code).encode(), room["code"].encode()):
            run_sql(database, "UPDATE room SET wrong_codes = wrong_codes + 1")
            raise HTTPException(403, "This code isn't right.")
        if time.time() > room["code_created"] + CODE_LIFETIME:
            raise HTTPException(403, "This code is too old. Ask the host for a new code.")

        project = run_sql(database, "SELECT first_commit FROM project")[0]["first_commit"]
        if project and request.project and project != request.project:
            raise HTTPException(403, "This room is for a different project.")

        same_name = run_sql(
            database,
            "SELECT id FROM members WHERE lower(name) = lower(?) AND status != 'removed'",
            (request.name,),
        )
        if same_name:
            raise HTTPException(409, 'Someone already uses this name. Add --name "Another name", or ask the host to remove the old one.')

        key, number = add_member(database, request.name, "waiting", is_host=False)
        return {"key": key, "number": number}

    @app.get("/me")
    def show_me(person=Depends(get_person)):
        return {"name": person["name"], "status": person["status"]}

    @app.post("/approve")
    def approve(approval: Approval, host=Depends(get_host)):
        waiting = run_sql(
            database,
            "SELECT * FROM members WHERE number = ? AND status = 'waiting'",
            (approval.number,),
        )
        if not waiting:
            raise HTTPException(404, "Nobody is waiting with this number.")
        run_sql(database, "UPDATE members SET status = 'approved' WHERE id = ?", (waiting[0]["id"],))
        return {"name": waiting[0]["name"]}

    @app.post("/remove")
    def remove(removal: Removal, host=Depends(get_host)):
        people = run_sql(
            database,
            "SELECT * FROM members WHERE lower(name) = lower(?) AND status != 'removed'",
            (removal.name,),
        )
        if not people:
            raise HTTPException(404, "Nobody has this name.")
        if people[0]["is_host"]:
            raise HTTPException(400, "The host can't be removed.")
        run_sql(database, "UPDATE members SET status = 'removed' WHERE id = ?", (people[0]["id"],))
        return {"name": people[0]["name"]}

    @app.post("/leave")
    def leave(person=Depends(get_person)):
        if person["is_host"]:
            raise HTTPException(400, "The host closes the room by stopping it.")
        run_sql(database, "UPDATE members SET status = 'removed' WHERE id = ?", (person["id"],))
        return {"name": person["name"]}

    # Working together

    @app.get("/room")
    def show_room(member=Depends(get_member)):
        members = run_sql(database, "SELECT * FROM members WHERE status = 'approved' ORDER BY id")
        waiting = run_sql(database, "SELECT name, number FROM members WHERE status = 'waiting' ORDER BY id")
        handoffs = run_sql(
            database,
            'SELECT handoffs.id, members.name AS "from", time, goal, agent, handoffs.branch'
            " FROM handoffs JOIN members ON members.id = member_id ORDER BY handoffs.id DESC LIMIT 20",
        )
        return {
            "me": member["name"],
            "is_host": bool(member["is_host"]),
            "members": [
                {
                    "name": person["name"],
                    "is_host": bool(person["is_host"]),
                    "branch": person["branch"],
                    "files": json.loads(person["files"]),
                    "active": time.time() - person["last_seen"] < ACTIVE_FOR,
                }
                for person in members
            ],
            "requests": waiting if member["is_host"] else [],
            "handoffs": handoffs,
        }

    @app.post("/activity")
    def save_activity(activity: Activity, member=Depends(get_member)):
        run_sql(
            database,
            "UPDATE members SET branch = ?, files = ?, last_seen = ? WHERE id = ?",
            (activity.branch, json.dumps(activity.files), time.time(), member["id"]),
        )
        return {"saved": True}

    @app.post("/handoffs")
    def share_handoff(handoff: Handoff, member=Depends(get_member)):
        rows = run_sql(
            database,
            "INSERT INTO handoffs (member_id, time, goal, text, agent, branch, code_version, unpushed)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (
                member["id"], time.time(), handoff.goal, handoff.text, handoff.agent,
                handoff.branch, handoff.code_version, handoff.unpushed,
            ),
        )
        return {"id": rows[0]["id"]}

    @app.get("/handoffs/{number}")
    def show_handoff(number: int, member=Depends(get_member)):
        rows = run_sql(
            database,
            'SELECT handoffs.*, members.name AS "from" FROM handoffs'
            " JOIN members ON members.id = member_id WHERE handoffs.id = ?",
            (number,),
        )
        if not rows:
            raise HTTPException(404, "There is no handoff with this number.")
        return rows[0]

    return app
