"""The switch "Autopilot": agents work through the plan by themselves, for days if they must, and nobody has to press anything.

autopilot.py does the steps. This file decides when it runs. The app looks every few seconds: is the switch on, is there
something to do, and is the day's limit not used up? Then it starts `allnighter run --auto`, which ends as soon as nothing is
left to do. So waiting costs no tokens, and the chat can change the project meanwhile.

It never goes round in circles: after each run it waits until something has changed, or for a pause that doubles each time.
The switch is kept in the project's settings on this laptop. So it is still on after the app or the laptop was closed.
"""
import json
import time
from collections import Counter
from pathlib import Path

from allnighter.activity import list_doings
from allnighter.autopilot import NO_PROGRESS, go_on_with_own_idea, needs_a_person
from allnighter.board import list_values, make_board, read_rows
from allnighter.code_version import get_code_version
from allnighter.dates import format_date, get_begin
from allnighter.hack_commands import get_person, list_agents
from allnighter.hackathon import add_note, choose_free_step, choose_idea, choose_own_step, get_phase
from allnighter.people import find_old_versions
from allnighter.sessions import count_today, find_midnight
from allnighter.settings import read_file, read_settings, write_file, write_settings

SCOPES = {"mine": "My tasks", "plan": "The whole plan", "win": "The whole plan, then keep improving"}
TOKENS = 3_000_000  # new ones each day, if the person doesn't choose
FEWEST_TOKENS, MOST_TOKENS = 100_000, 20_000_000
ONE_STEP = 30_000  # tokens. With less than that left, nothing starts any more today
DECIDES_AFTER = 30 * 60  # seconds in which a person can choose the idea, before Autopilot does
AFTER_A_CRASH, AFTER_NOTHING = 60, 30 * 60  # seconds of the first pause. Each one after it is twice as long
LONGEST_PAUSE = 4 * 60 * 60
WEAK = 40  # of 100. An idea that a judge would forget, so a person must look at it
OLD = "0.7"  # versions before it don't know who does what


# ---------- The switch ----------

def read_pilot(project):
    return {"on": False, "scope": "plan", "tokens": TOKENS, "decides": True, "since": 0, "gives_way": False, **read_settings(project)["autopilot"]}


def change_pilot(project, **changes):
    write_settings(project, {**read_settings(project), "autopilot": {**read_pilot(project), **changes}})


def turn_on(project, scope="plan", tokens=TOKENS, decides=True):
    if scope not in SCOPES:
        raise ValueError(f"Autopilot can do one of these: {', '.join(SCOPES)}")
    if not FEWEST_TOKENS <= tokens <= MOST_TOKENS:
        raise ValueError(f"Choose between {FEWEST_TOKENS:,} and {MOST_TOKENS:,} new tokens a day.")
    if not list_agents(project):
        raise ValueError("Install Claude Code or Antigravity first. Autopilot needs an agent on this laptop.")
    change_pilot(project, on=True, scope=scope, tokens=tokens, decides=bool(decides), since=time.time())
    return f"Autopilot is on: {SCOPES[scope]}, with at most {tokens:,} new tokens a day."


def turn_off(project):
    change_pilot(project, on=False)
    return "Autopilot is off."


def give_way(project, worker):
    """A person lined something up. Autopilot can go on for hours, so it ends after its step, and starts again when the line is empty. True if it does."""
    is_ours = bool(worker.job and not worker.job["ended"] and worker.job["name"] == "autopilot")
    if is_ours:
        change_pilot(project, gives_way=True)
    return is_ours


# ---------- What there is to do ----------

def find_favourite(board, people):
    """The idea that Autopilot may choose if nobody does, or "". A team has to vote, and nobody builds what a judge would forget."""
    council, names = board.get("council", {}), [idea["name"] for idea in board.get("ideas") or []]
    votes = Counter(name for name in list_values(board, "vote").values() if name in names).most_common(2)
    if votes and (len(votes) == 1 or votes[0][1] > votes[1][1]):
        return votes[0][0]
    if len(people) > 1 and not board.get("solo"):
        return ""
    strong = [name for name in names if council.get(name, {}).get("human", 100) >= WEAK]
    return max(strong, key=lambda name: council.get(name, {}).get("total", 0), default="")


def find_due(project, rows, board, pilot, person):
    """Returns (the step that Autopilot can do now or "", what it waits for)."""
    version = get_code_version(project)
    if pilot["scope"] == "mine":
        step, owner = choose_own_step(board, version, person), ""
    else:
        step, owner = choose_free_step(board, rows, version, person)
    if owner:
        return "", f"{owner.partition('/')[0]}'s agent does the only step that is free. Autopilot goes on after it."
    if step == "done":
        return "", "Every task with your name is done. A new one starts by itself." if pilot["scope"] == "mine" else "Everything that agents can do is done. New work starts by itself."
    if step == "over":
        return "", "The deadline has passed."
    if step == "early":
        return "", f"The plan is ready. Building begins with the hackathon, on {format_date(get_begin(board['brief']))}."
    if step == "read" and needs_a_person(project, step):
        return "", "Paste the hackathon's link on the page Rules. Autopilot does the rest."
    if step == "choose" and not board.get("ours"):
        since, name = rows["council"]["time"] if "council" in rows else time.time(), find_favourite(board, list_values(board, "person"))
        if not pilot["decides"] or not name:
            return "", "Choose what to build on the page Idea. Autopilot goes on right after."
        if time.time() < since + DECIDES_AFTER:
            return "", f"Choose what to build on the page Idea. If nobody does, Autopilot takes {name} at {time.strftime('%H:%M', time.localtime(since + DECIDES_AFTER))}."
        return "choose", ""
    return step, ""


def take_favourite(project, board, person):
    if own := board.get("ours"):  # the team decided for it before the agents came
        return go_on_with_own_idea(project, own["name"], person)
    name = find_favourite(board, list_values(board, "person"))
    choose_idea(project, name, person)
    add_note(project, f'Nobody chose for {DECIDES_AFTER // 60} minutes, so Autopilot chose the idea {name}. To change it: allnighter choose "<name>" --change')


def is_goal_free(rows, board, pilot, person):
    """May Autopilot start the way to first place for the team? Not if a teammate stopped it since, and not beside old versions."""
    stopped = rows.get("goal")
    if stopped and stopped["value"] is None and stopped["time"] > pilot["since"]:
        return False
    return "brief" in board and get_phase(board["brief"]) == "build" and (bool(board.get("goal")) or not find_old_versions(rows, board, person, OLD))


def make_stamp(project, rows, step):
    """Changes when there is something new to go by: other code, another step, or anything on the board that isn't only a sign of life."""
    return step, get_code_version(project), max((row["time"] for key, row in rows.items() if not key.startswith(NO_PROGRESS) or key.startswith("question/") and "answer" in (row["value"] or {})), default=0)


# ---------- The one that looks after it ----------

def saying_path(project):
    return Path(project) / ".allnighter" / "pilot.json"


def read_saying(project):
    """What the page says about Autopilot, for a program that isn't the app."""
    try:
        return json.loads(read_file(saying_path(project)) or "{}") | {}
    except json.JSONDecodeError:
        return {}


class Pilot:
    state = text = ""

    def __init__(self, project, worker):
        self.project, self.worker, self.since = project, worker, read_pilot(project)["since"]
        self.forget()

    def forget(self):
        """The person has just switched it on, so nothing from before counts."""
        self.judged = self.worker.job  # the last job that we have looked at
        self.pauses, self.begun, self.ended = 0, None, None  # runs without a result, and how the project was when the last run began and ended
        self.soon = self.wake = 0  # when it tries again: after something has changed, and although nothing has
        self.say("waiting", "It starts in a few seconds.")

    def say(self, state, text):
        if (state, text) != (self.state, self.text):  # other programs can't ask this one, and a person asks them why nothing happens
            write_file(saying_path(self.project), json.dumps({"state": state, "text": text}))
        self.state, self.text = state, text

    def look(self, is_talking=False):
        """Called every few seconds. Starts the agents if they can do something. is_talking: an agent changes the project for the chat."""
        pilot, job = read_pilot(self.project), self.worker.job
        if not pilot["on"]:
            return self.say("off", "")
        if pilot["since"] != self.since:  # switched on again, maybe in a terminal or by an agent. Nobody wants to wait for a pause from before
            self.forget()
            self.since = pilot["since"]
        if job and not job["ended"]:
            return self.say("working", "") if job["name"] == "autopilot" else self.say("waiting", "It goes on when what you started is done.")
        if self.worker.waiting and not self.worker.is_paused:
            return self.say("waiting", "What you lined up comes first.")
        if is_talking:
            return self.say("waiting", "Your agent first finishes what you asked for in the chat.")
        if not list_agents(self.project):
            return self.say("waiting", "No agent is installed on this laptop. The page Agents says what to do.")
        rows = read_rows(self.project)
        board, person = make_board(rows), get_person(self.project)
        step, waits_for = find_due(self.project, rows, board, pilot, person)
        stamp = make_stamp(self.project, rows, step)
        if job and job is not self.judged:
            if job["result"] == "stopped" or job["name"] == "autopilot" and not pilot["gives_way"]:
                self.judge(job, stamp)
            else:  # it only made room for what a person started, and that has ended now
                self.judged, self.wake, self.soon = job, 0, 0
        if not step:
            return self.say("waiting", waits_for)
        left = pilot["tokens"] - count_today(self.project)
        if left < ONE_STEP:
            self.wake = self.soon = 0
            return self.say("limit", f"Today's limit of {pilot['tokens']:,} new tokens is used. It goes on at midnight.")
        now = time.time()
        if now < (self.wake if stamp == self.ended else self.soon):
            return None  # judge() has said why
        if step == "choose":
            return take_favourite(self.project, board, person)
        self.begun = stamp
        first = ["--first"] if pilot["scope"] == "win" and is_goal_free(rows, board, pilot, person) else []
        mine = ["--mine"] if pilot["scope"] == "mine" else []
        change_pilot(self.project, gives_way=False)
        self.worker.start("autopilot", [["run", "--auto", "--hours", "24", "--max-tokens", str(left), *first, *mine]])
        return self.say("working", "")

    def judge(self, job, stamp):
        """A run has ended. The next one needs a reason: something new, or a pause that gets longer each time nothing came out."""
        self.judged, self.ended = job, stamp
        self.pauses = 1 if self.begun and stamp[1:] != self.begun[1:] else self.pauses + 1
        first = AFTER_A_CRASH if job["result"] == "failed" else AFTER_NOTHING
        self.wake = job["ended"] + min(LONGEST_PAUSE, first * 2 ** (self.pauses - 1))
        self.soon = job["ended"] + (0 if self.pauses == 1 and job["result"] != "failed" else min(AFTER_NOTHING, AFTER_A_CRASH * 2 ** (self.pauses - 1)))
        lines = (self.worker.describe() or {}).get("lines") or [""]
        reason = next((line.strip() for line in reversed(lines) if line.strip()), "")
        self.say("paused", f"It tries again at {time.strftime('%H:%M', time.localtime(self.wake))}, or as soon as something changes. {reason}"[:400])

    def describe(self):
        """For the page."""
        pilot, job = read_pilot(self.project), self.worker.describe()
        is_running = bool(job and not job["ended"])
        return {
            **pilot, "state": self.state if pilot["on"] else "off", "text": self.text if pilot["on"] else "", "today": count_today(self.project),
            "resets": find_midnight(days=1), "doings": list_doings(job["lines"]) if is_running else [],
            "scopes": [{"id": scope, "name": name} for scope, name in SCOPES.items()],
        }
