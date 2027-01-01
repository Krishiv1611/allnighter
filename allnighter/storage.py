"""Save what the agents do in a small SQLite database inside the project."""
import random
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from allnighter.secrets_filter import hide_secrets
from allnighter.tasks import TALK_PROMPT

MAX_OUTPUT = 2000  # errors are usually at the end, so we keep the end

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    time REAL,
    agent TEXT,
    session_id TEXT,
    kind TEXT,          -- prompt, command, edit, claim, received, joined, role, plan or stopped
    text TEXT,          -- the request, command, file name or final message
    output TEXT,
    passed INTEGER,     -- 1 = passed, 0 = failed, NULL = we don't know
    code_version TEXT   -- fingerprint of the code when a test ran
)
"""


def database_path(project):
    return Path(project) / ".allnighter" / "allnighter.db"


def connect(project):
    path = database_path(project)
    path.parent.mkdir(exist_ok=True)
    # Wait up to 5 seconds if another agent is writing at the same moment.
    connection = sqlite3.connect(path, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("SELECT 1 FROM sqlite_master").fetchone()
    except sqlite3.OperationalError:  # only busy
        connection.close()
        raise
    except sqlite3.DatabaseError:  # damaged, for example because the disk was full. In a team, the board comes back from GitHub
        connection.close()
        path.replace(path.with_name(f"damaged-{time.time():.0f}.db"))
        return connect(project)
    if connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'events'").fetchone() is None:
        connection.execute("BEGIN IMMEDIATE")  # two agents could start at the same moment: one waits
        connection.execute(CREATE_TABLE)
        # One person can have several records, for example in two folders. Starting each one at
        # its own number keeps their tasks apart when they are saved for the team.
        connection.execute(
            "INSERT INTO sqlite_sequence SELECT 'events', ?"
            " WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name = 'events')",
            (random.randint(1, 9999) * 1000,),
        )
        connection.commit()
    return connection


def save_event(project, event):
    output = hide_secrets(event["output"])
    if event["kind"] != "received":  # keep a friend's handoff whole
        output = output[-MAX_OUTPUT:]

    with closing(connect(project)) as connection:
        cursor = connection.execute(
            "INSERT INTO events (time, agent, session_id, kind, text, output, passed, code_version)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                time.time(),
                event["agent"],
                event["session_id"],
                event["kind"],
                hide_secrets(event["text"]),
                output,
                event["passed"],
                event["code_version"],
            ),
        )
        connection.commit()
        return cursor.lastrowid


def read_first_prompt(project, session_id):
    """What this session began with, without reading everything."""
    if not database_path(project).exists():
        return ""
    with closing(connect(project)) as connection:
        row = connection.execute("SELECT text FROM events WHERE session_id = ? AND kind = 'prompt' ORDER BY id LIMIT 1", (session_id,)).fetchone()
    return row["text"] if row else ""


def read_last_event(project, session_id):
    """The newest thing that this session did, or None."""
    with closing(connect(project)) as connection:
        row = connection.execute("SELECT * FROM events WHERE session_id = ? ORDER BY id DESC LIMIT 1", (session_id,)).fetchone()
    return dict(row) if row else None


def read_actions(project, agent, after=None):
    """(what this agent did since the event with the id `after`, without the chat, and the newest id). With after=None only the id, for the start."""
    if not database_path(project).exists():
        return [], 0
    with closing(connect(project)) as connection:
        last = connection.execute("SELECT max(id) FROM events").fetchone()[0] or 0
        if after is None or after >= last:
            return [], last
        rows = connection.execute("SELECT kind, text, session_id FROM events WHERE agent = ? AND id > ? AND kind IN ('command', 'edit') ORDER BY id", (agent, after)).fetchall()
    return [{"kind": row["kind"], "text": row["text"]} for row in rows if not read_first_prompt(project, row["session_id"]).startswith(TALK_PROMPT)], last


def read_last_actions(project, agents, most=3):
    """The newest commands and edits of these agents, the newest last."""
    if not database_path(project).exists():
        return []
    with closing(connect(project)) as connection:
        marks = ", ".join("?" * len(agents))
        rows = connection.execute(f"SELECT time, kind, text FROM events WHERE agent IN ({marks}) AND kind IN ('command', 'edit') ORDER BY id DESC LIMIT ?", (*agents, most)).fetchall()
    return [dict(row) for row in reversed(rows)]


def read_events(project):
    """Return every saved event, oldest first."""
    if not database_path(project).exists():
        return []

    with closing(connect(project)) as connection:
        rows = connection.execute("SELECT * FROM events ORDER BY id").fetchall()

    events = [dict(row) for row in rows]
    for event in events:
        if event["passed"] is not None:
            event["passed"] = bool(event["passed"])  # SQLite stores True as 1
    return events
