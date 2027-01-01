"""The button "Go for first place": the whole team's agents research, build, test and compare until our own ranking puts us first.

Nobody can promise first place, and our ranking is an AI's estimate. So this has an end: a clear lead, the freeze of new
features, each person's limits, a few rankings in a row without a better score (see pace.py), or Stop. One person starts it for the team.
Each teammate's agents join only if that person says so on their own laptop, because they use that person's limits.
"""
import time

from allnighter.board import get, list_values, put, read_board, read_rows
from allnighter.judge import describe_place
from allnighter.hackathon import count_idle_rounds, get_freeze_time, get_phase, is_exhausted, is_target_reached
from allnighter.people import find_old_versions
from allnighter.settings import read_settings, write_settings

HOURS, TOKENS = 6, 3_000_000  # what one laptop may use, if the person doesn't choose
BUILDS_WITH = "0.7"  # older versions don't know the locks, so two people would do the same


def start_goal(project, person):
    """Returns when it was started, by whoever was first."""
    board = read_board(project)
    if "brief" not in board or get_phase(board["brief"]) != "build":
        raise ValueError("This works after the rules are read, and until new features stop. You can choose that moment on the page Now.")
    old = find_old_versions(read_rows(project), board, person, BUILDS_WITH)
    if old:
        raise ValueError(f"{' and '.join(old)} must install the new Allnighter first. The old one doesn't see who does what, so two agents would do the same work.")
    if not board.get("goal"):
        put(project, "goal", {"rank": 1, "by": person, "time": time.time()})
    return get(project, "goal")["time"]


def stop_goal(project):
    """For everyone. Each laptop's agents finish the step that they are doing."""
    put(project, "goal", None)


def make_command(hours, tokens):
    if not 0 < hours <= 48 or not 0 < tokens <= 20_000_000:
        raise ValueError("Choose at most 48 hours and 20 million tokens.")
    return ["run", "--first", "--hours", str(hours), "--max-tokens", str(tokens)]


def join_by_itself(project, is_on, hours=HOURS, tokens=TOKENS):
    """This person's own choice for this project, kept on their laptop. No teammate can turn it on for them."""
    make_command(hours, tokens)
    write_settings(project, {**read_settings(project), "join": {"hours": hours, "tokens": tokens, "joined": 0} if is_on else {}})


def join_goal(project, worker):
    """Start our agents if a teammate pressed the button, and we said that ours may join. Once for each time, so that a stopped
    or finished run doesn't begin again with new limits."""
    goal, join = get(project, "goal"), read_settings(project)["join"]
    if not goal or not join or join["joined"] == goal["time"] or get_phase(get(project, "brief")) != "build" or worker.job and not worker.job["ended"]:
        return
    write_settings(project, {**read_settings(project), "join": {**join, "joined": goal["time"]}})
    worker.start("first", [make_command(join["hours"], join["tokens"])])


NOT_COMPARED = "Your agents compare you with the strongest rivals as soon as the main path works, and again after every few finished tasks."


def describe_goal(board):
    """For the page: how it goes, in one sentence."""
    goal, ranking = board.get("goal"), board.get("ranking")
    if not goal or "brief" not in board:
        return None
    place = f"place {describe_place(board)}" if ranking else "not compared yet"
    if get_phase(board["brief"]) != "build":
        state, text = "over", "New features have stopped, so now it's about repairs, the video and the submission."
    elif is_target_reached(board):
        state, text = "leading", "We lead in our own estimate, and every single score says so. The agents watch the rivals now."
    elif is_exhausted(board):
        state, text = "stuck", f"{count_idle_rounds(board)} rankings in a row brought no better score. Now it needs a person: talk about the user and the main path, then start again."
    else:
        state, text = "climbing", f"Now: {place}. It's an AI's estimate, not the jury's." if ranking else NOT_COMPARED
    return {**goal, "state": state, "text": text, "place": place, "ends": get_freeze_time(board["brief"]), "idle": count_idle_rounds(board), "findings": len(list_values(board, "finding"))}
