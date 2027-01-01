"""Claude Code goes on where it was cut off, with everything it knew, instead of reading the whole project again.

- A step that ended in the middle, because of a limit, a lost connection, Stop or a restart, goes on in the same conversation.
- In the chat, the next message goes into the same conversation, because that agent leads the project (lead.py) and must know what was said. A long one ends after an hour's break, and then the memory (memory.py) takes its place.

The file is written while the agent works, so it is there too when the laptop switches off.

shortcut: only Claude Code, because the others don't say the conversation's ID before their end. Add Antigravity when it prints its steps
"""
import hashlib
import json
import time
from contextlib import suppress
from pathlib import Path

from allnighter.settings import write_file

STEP_LASTS = 24 * 60 * 60  # seconds. After a day, too much has changed
CHAT_LASTS = 50 * 60  # Claude keeps what it read for up to an hour, and then the whole conversation costs new tokens again
LARGEST = 120_000  # tokens of a conversation. A longer one costs more than it saves
SMALL = 60_000  # a new session reads about half of this before it begins, so one of this size goes on also after days
KEPT = 14 * 24 * 60 * 60  # seconds
SHORT = " --short"  # in the command that shows a message of the chat, for an agent that still knows the rest
GO_ON = (
    "You were cut off in the middle of this step, and this is the same conversation. You still know what you read and did, so don't do it again. "
    "See what changed since with git status and git log, because others may have worked here, and then go on where you stopped.\n"
)


class Conversation:
    def __init__(self, project, key, lasts, small_lasts=0):
        """lasts: for how many seconds it can go on. small_lasts: the same for one that is small."""
        self.path = Path(project) / ".allnighter" / "resume" / f"{hashlib.sha256(key.encode('utf-8')).hexdigest()[:16]}.json"
        self.id, self.size, self.goes_on = "", 0, False
        with suppress(OSError, ValueError, KeyError, TypeError):
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if 0 < saved["size"] <= LARGEST and time.time() - saved["time"] < (max(lasts, small_lasts) if saved["size"] <= SMALL else lasts):
                self.id, self.size, self.goes_on = str(saved["id"]), saved["size"], True

    def get_options(self):
        """A copy of the conversation goes on, so two messages at the same moment can't damage it."""
        return ["--resume", self.id, "--fork-session"] if self.goes_on else []

    def note(self, session_id="", size=0):
        """What the agent's output says while it works."""
        if (session_id or self.id, size or self.size) != (self.id, self.size):
            self.id, self.size = session_id or self.id, size or self.size
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_file(self.path, json.dumps({"id": self.id, "size": self.size, "time": time.time()}))

    def forget(self):
        self.goes_on, self.id, self.size = False, "", 0
        self.path.unlink(missing_ok=True)


def delete_old(project):
    for path in (Path(project) / ".allnighter" / "resume").glob("*"):
        with suppress(OSError):
            if time.time() - path.stat().st_mtime > KEPT:
                path.unlink()
