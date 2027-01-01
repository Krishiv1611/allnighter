"""The hackathon's plan on the page of `allnighter open`: what it shows, and what its buttons do.

Each teammate opens the page on their own laptop. Everything on it comes from the
board, so all of them see the same plan, and each one uses their own agents.
"""
import re
import secrets
import time
from contextlib import suppress
from pathlib import Path

from fastapi import Body, HTTPException
from fastapi.responses import FileResponse

from allnighter import evidence, pilot as autopilot
from allnighter.adopt import hand_over
from allnighter.activity import say_plainly
from allnighter.agent_window import find_last_step, open_from_page
from allnighter.agents import AGENTS, leave_out
from allnighter.autopilot import load_limits
from allnighter.board import ME, get, hide_words, list_values, make_board, put, read_board, read_rows
from allnighter.code_version import get_code_version
from allnighter.competitors import get_own_name
from allnighter.credits import describe_use
from allnighter.evidence_plan import compare_proof
from allnighter.dates import get_begin
from allnighter.entry import describe_answers, settle_rules
from allnighter.final_check import save_online, save_submitted
from allnighter.find_rivals import count_rivals, describe_coverage
from allnighter.first_place import BUILDS_WITH, HOURS, TOKENS, describe_goal, join_by_itself, make_command, stop_goal
from allnighter.hack_commands import get_person, list_agents, list_installed_agents, share
from allnighter.hackathon import (
    HOUR, SKIPPABLE, add_note, change_deadline, choose_free_step, choose_idea, choose_own_step, choose_step, confirm_for_me, edit_task, find_holder, find_unchecked, find_waiting, follow_team, get_freeze_time, list_doubts, get_last_call, get_phase, get_start,
    has_flat_rankings, is_early, is_stuck, is_target_reached, leave_hackathon, list_gap_points, list_open_tasks, list_own_tasks, list_skipped, needs_fresh_eyes, one_line, read_tasks, save_tasks, set_features_until, share_out_tasks, skip_step,
)
from allnighter.hosting import describe_hosting, start_online
from allnighter.jobs import Worker
from allnighter.first_look import update_field
from allnighter.judge import find_place, rate_without_video
from allnighter.lead import describe_lead
from allnighter.memory import forget
from allnighter.lessons import add_lesson, list_lessons
from allnighter.later import describe_tests, stop_test
from allnighter.live_steps import LIVE, read_steps, read_todo
from allnighter.locks import set_free
from allnighter.models import describe_models, save_choice
from allnighter.naming import vote
from allnighter.own_app import find_online
from allnighter.pace import check_pace, describe_paces
from allnighter.people import add_member, describe_people, find_old_versions, find_work, play_solo, play_together, read_usual_team, remove_member, say_doing, use_agent
from allnighter.questions import answer_question
from allnighter.reminders import is_urgent_item, set_remind_me
from allnighter.repository import set_name
from allnighter.research import add_finding, ask_for_plan, decide
from allnighter.rival_lists import CLOSED
from allnighter.roles import add_role, read_roles, remove_role
from allnighter.sessions import describe_sessions
from allnighter.settings import read_settings, write_settings
from allnighter.shared_keys import describe_settings, save_settings, share_settings, stop_sharing, use_theirs
from allnighter.sources import complete_link, has_sources
from allnighter.sponsors import COUNTS, get_share
from allnighter.talk import CUT_OFF, answer_at_once, close_cut_off, describe_steps, describe_talk, find_files, find_picture, list_messages, read_pictures, say, show_changes, stop_answer, undo_message
from allnighter.team import describe_agreement, find_planned, list_unjoined, look_at_team
from allnighter.team_sync import read_team
from allnighter.testing import LOOKS
from allnighter.trouble import find_blockers, read_troubles, say_trouble
from allnighter.terminal import Terminal, Terminals, add_terminals
from allnighter.together import describe_together
from allnighter.voices import choose_voice, get_recording, list_scenes, make_sample, save_recording
from allnighter.waiting_line import Wait, describe_line, is_busy, leave_line, start_next, start_or_wait

MAX_RIVALS = 60  # that the page lists
DECIDED = {"use": "put this into the plan", "park": "kept this for later", "reject": "left this out"}
MAX_WORDS = 8000  # characters of a text that a person writes. They still fit into one command on Windows
MOST_TALKS = 3  # messages that agents answer at the same moment, and as many questions that they look into
PART_OF = {"reread": "read", "adopt": "idea", "explore": "idea", "council": "idea", "answer": "idea", "choose": "idea", "name": "idea", "fix": "check", "test": "check", "improve": "rank", "final": "submit", "jury": "submit", "paper": "submit", "stage": "submit", "early": "build"}  # small steps inside a big one
IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
PICTURES = {
    "video": "video/final.mp4", "overview": "video/overview.png", "desktop": "check/desktop.png", "phone": "check/phone.png",
    "sample": "video/sample/voice.mp3",
}
JOBS = {
    "check": ["check"], "rank": ["rank"], "scan": ["scan"], "preview": ["video", "--preview"], "video": ["video"],
    "explore": ["explore"], "council": ["council"], "final": ["check", "--final"], "evidence": ["evidence", "plan"], "eyes": ["eyes"], "team": ["team", "on", "--yes"],
}


# ---------- What the page shows ----------

def describe_tasks(rows, board):
    tasks = [
        {**task, "id": task_id, "holder": find_holder(rows, task_id) if task["status"] == "open" else "",
         "changed": rows.get(f"result/{task_id}", rows[f"task/{task_id}"])["time"]}
        for task_id, task in read_tasks(board).items() if task["status"] != "dropped"
    ]
    return sorted(tasks, key=lambda task: task["order"])


def describe_dropped(board):
    """What a person took off the plan of this idea, the newest first, so that they can take it back. The tasks of an earlier idea stay away."""
    idea = (board.get("idea") or {}).get("name", "")
    dropped = [{"id": task_id, "title": task["title"], "result": task.get("result", ""), "time": task.get("time", 0)} for task_id, task in read_tasks(board).items() if task["status"] == "dropped" and task.get("idea", idea) == idea]
    return sorted(dropped, key=lambda task: task["time"], reverse=True)


def find_pictures(project):
    """The time of each file, so the browser loads it again when it changed. They exist only where they were made."""
    folder = Path(project) / ".allnighter"
    return {name: int((folder / path).stat().st_mtime) for name, path in PICTURES.items() if (folder / path).is_file()}


def describe_sponsors(brief):
    """The strongest first, with the words that a person reads."""
    order, sponsors = list(COUNTS), brief.get("sponsors", [])
    return [{**item, "share": get_share(brief, item)} for item in sorted(sponsors, key=lambda item: order.index(item["counts"]))]


def describe_findings(board):
    """What the team found out, the newest first, each with what became of it."""
    findings = [{**finding, "id": finding_id, "verdict": board.get(f"verdict/{finding_id}")} for finding_id, finding in list_values(board, "finding").items()]
    return sorted(findings, key=lambda finding: finding["time"], reverse=True)


def describe_searches(searches):
    """Questions that this app gave to an agent, and that have no finding yet."""
    shown = []
    for search_id, (topic, worker) in list(searches.items()):  # a copy, because a button can change it meanwhile
        job = worker.describe()
        if job["result"] != "finished":
            problem = "" if not job["ended"] else "You stopped it." if job["result"] == "stopped" else (job["lines"] or ["It ended without an answer."])[-1].strip()
            shown.append({"id": search_id, "topic": topic, "since": job["started"], "problem": problem})
    return shown


def describe_events(rows, board, me):
    """What changed for the team lately: the newest first, each with the page where it stands."""
    tasks, events = read_tasks(board), []
    for key, row in rows.items():
        kind, _, name = key.partition("/")
        value = row["value"]
        if not value:
            continue
        if kind == "finding":
            text, page = f"found out: {value['topic']}", "research"
        elif kind == "verdict" and f"finding/{name}" in board:
            text, page = f"{DECIDED[value['verdict']]}: {board[f'finding/{name}']['topic']}", "research"
        elif kind == "result" and value.get("status") == "done" and name in tasks:
            text, page = f"finished: {tasks[name]['title']}", "build"
        elif kind == "ranked":
            text, page = f"compared us: place {value['rank']}, {value['total']:.0f} of 100", "rank"
        elif key == "idea":
            text, page = f"chose the idea {value['name']}", "idea"
        elif key == "title":
            text, page = f"gave the product its name: {value}", "idea"
        elif key == "check" and value.get("problems"):
            text, page = f"ran the check, and it found: {value['problems'][0]}", "check"
        elif key == "goal":
            text, page = "started the way to first place", "tonight"
        elif kind == "did":
            step = name.rpartition("/")[2]
            text, page = f"finished: The hackathon's step '{step}'", PART_OF.get(step, step)  # the page replaces it with the step's title
        elif kind == "note":
            text, page = f"decided: {value['text']}", "team"
        elif kind == "took" and name in tasks:
            text, page = f"took over: {tasks[name]['title']} (from {value['from']})", "build"
        else:
            continue
        said = [value.get(key) for key in ("person", "by", "approved_by")] if isinstance(value, dict) and kind != "note" else []  # in a note, "by" is only the kind of writer
        who = name.partition("/")[0] if kind == "did" else next((name for name in said if name and isinstance(name, str)), "")  # in a check, "person" is a list of what people must do
        events.append({"person": who or name_writer(row, me), "text": one_line(text, 160), "page": page, "time": row["time"]})
    return sorted(events, key=lambda event: event["time"], reverse=True)[:5]


def name_writer(row, me):
    """Who wrote this. On our own laptop that is ME, also in a team."""
    return me if row["person"] == ME else row["person"]


def describe_plan(project, worker, talks={}, searches={}, pilot=None):  # noqa: B006 (only read)
    rows = read_rows(project)
    board = make_board(rows)  # from the same rows, because news can arrive at any moment
    with suppress(ValueError):  # a program still uses a file of the last hackathon, so the next look tries again
        follow_team(project, board)
    version, brief, ranking = get_code_version(project), board.get("brief"), board.get("ranking")
    bare = rate_without_video(ranking, brief["criteria"]) if ranking and brief else None
    me = get_person(project)
    people = describe_people(rows, board, me)
    step, owner = choose_free_step(board, rows, version, me)  # what is left for us while teammates are busy
    if owner and step == "done":  # all that is left is with teammates. Say what the first of them does
        step = choose_step(board, version)
    if worker.job and not worker.job["ended"]:  # what runs, and not what comes after it
        doing = [work["step"].partition("-")[0] for work in find_work(rows, board, me) if work["step"] and not work["beside"]]
        if doing:
            step = worker.job["step"] = doing[0]
            owner = ""
    if worker.job and worker.job["ended"] and "can_ask" not in worker.job:
        worker.job["can_ask"] = bool(find_last_step(project, worker.job))
    troubles, limits = read_troubles(project), load_limits(project)
    check, pictures, together = board.get("check"), find_pictures(project), describe_together(project, people)
    for mate in together["teammates"]:
        mate["planned"] = mate["task"] and find_planned(project, mate["goal"])  # the task of our plan that they left unfinished
    if "video" not in board or rows["video"]["person"] != ME:
        pictures.pop("video", None)  # an old file, from another idea or before a teammate made a newer one
    return {
        "name": Path(project).name,
        "me": me,
        "has_team": read_team(project) is not None,
        "repository": get_own_name(project), "usual_team": read_usual_team(),
        "people": people,
        "together": together,
        "old": find_old_versions(rows, board, me, BUILDS_WITH),
        "events": describe_events(rows, board, me),
        "goal": describe_goal(board),
        "join": read_settings(project)["join"],
        "findings": describe_findings(board),
        "searches": describe_searches(searches),
        "names": board.get("names", []),
        "named": {person: name for person, name in list_values(board, "named").items() if name},
        "title": board.get("title", ""),
        "solo": board.get("solo", ""),
        "settings": describe_settings(project, rows, board, me),
        "lessons": list_lessons(board),
        "eyes": board.get("eyes", {}),
        "agents": [{"id": agent, "name": details["name"], "here": agent in list_agents(project), "left_out": details.get("left_out", False), "trouble": say_trouble(troubles.get(agent, {}).get("kind"), details["name"]), "limits": limits.get(agent, {})} for agent, details in AGENTS.items()],
        "installed": leave_out(list_installed_agents()),
        "job": describe_job(worker),
        "line": describe_line(project, worker, board),
        "tests": describe_tests(project),
        "todo": read_todo(project, LIVE) if worker.job and not worker.job["ended"] else [],
        "autopilot": (pilot or autopilot.Pilot(project, worker)).describe(),
        "pace": describe_paces(board),
        "talk": describe_talk(project, talks),
        "lead": describe_lead(board, me),
        "step": step,
        "part": ("video" if needs_fresh_eyes(board) == "video" else "check") if step == "eyes" else PART_OF.get(step, step),
        "holder": owner or find_holder(rows, step),
        "can_skip": step in SKIPPABLE,
        "skipped": list_skipped(board),
        "pushes": not board.get("no_push"),
        "reminds": read_settings(project)["remind_me"],
        "waiting": [
            {"page": "agents", "folder": str(work["folder"]), "text": f"You went on with {work['person']}'s work, and it isn't in the project yet: {one_line(work['goal'])}. It's in the folder {work['folder'].name}.", "task": "", "person": me, "minutes": 0, "until": ""}
            for work in list_unjoined(project)
        ] + find_blockers(project, {agent: AGENTS[agent]["name"] for agent in list_agents(project)}) + sorted(({**item, "urgent": is_urgent_item(item, time.time())} for item in find_waiting(board, version)), key=lambda item: not item["urgent"]),
        "has_sources": has_sources(project),
        "brief": brief and {**brief, "phase": get_phase(brief), "freeze_time": get_freeze_time(brief), "last_call": get_last_call(brief), "started": get_start(brief)},
        "sponsors": describe_sponsors(brief or {}),
        "credits": describe_use(board),
        "about": list_values(board, "about"),
        "handover": board.get("handover"),
        "ours": board.get("ours"),
        "field": update_field(board),
        "found": [{"person": search["person"], "count": len(search["ideas"])} for search in list_values(board, "found").values()],
        "longlist": [{name: idea[name] for name in ("name", "one_line", "user", "total", "from")} for idea in board.get("longlist") or []],
        "ideas": board.get("ideas", []),
        "council": board.get("council", {}),
        "unchecked": find_unchecked(board),
        "doubts": list_doubts(board),
        "votes": list_values(board, "vote"),
        "idea": board.get("idea"),
        "tasks": describe_tasks(rows, board),
        "dropped": describe_dropped(board),
        "next_task": next((task["id"] for task in list_open_tasks(board, me) + list_open_tasks(board, me, beside=True) if not find_holder(rows, task["id"])), ""),
        "queue": list(dict.fromkeys(task["id"] for task in list_open_tasks(board, me) + list_open_tasks(board, me, beside=True))),
        "online": find_online(board),
        "hosting": board.get("hosting"),
        "leaders_have": board.get("leaders_have"),
        "submitted": board.get("submitted"),
        "stage": board.get("stage"),
        "begins": get_begin(brief or {}),
        "rules_changed": board.get("rules_changed"),
        "demo": (board.get("demo") or {}).get("url", ""),
        "has_readme": any(path.name.lower() in ("readme.md", "readme.rst", "readme.txt", "readme") for path in Path(project).iterdir()),
        "notes": sorted(
            ({**note, "person": rows[f"note/{note_id}"]["person"]} for note_id, note in list_values(board, "note").items()),
            key=lambda note: note["time"], reverse=True,
        ),
        "winners": board.get("winners"),
        "rivals": count_rivals(board.get("rivals", [])),
        "projects": len(board.get("rivals", [])),
        "rival_list": describe_rivals(board)[:MAX_RIVALS],
        "coverage": describe_coverage(board["rivals"], board.get("scanned", {})) if board.get("rivals") else "",
        "closed_lists": [place for place, problem in board.get("scanned", {}).get("problems", {}).items() if problem == CLOSED],
        "ranking": ranking and {**ranking, "gap_points": list_gap_points(ranking), "without_video": bare, "place": dict(zip(("rank", "of"), find_place(ranking, None if board.get("video") else bare))), "is_old": ranking["code_version"] != version, "reached": is_target_reached(board), "stuck": is_stuck(board), "flat": has_flat_rankings(board)},
        "history": board.get("history", []),
        "evidence": [{**item, "id": item_id, "running": evidence.is_running(item), "shown": describe_file(project, item["proof"])} for item_id, item in list_values(board, "evidence").items()],
        "proof_plan": board.get("proof_plan"),
        "proof_kinds": compare_proof(board),
        "check": check and {**check, "is_old": check["code_version"] != version},
        "test": describe_test(board.get("test")),
        "jury": board.get("jury"),
        "video": board.get("video") and {**board["video"], "person": name_writer(rows["video"], me)},
        "pictures": pictures,
        "voice": board.get("voice", ""),
        "scenes": list_scenes(project),
        "submission": board.get("submission"),
        "answers": describe_answers(board, version),
        "final": board.get("final") and {**board["final"], "is_old": board["final"]["code_version"] != version},
        "roles": [{"name": name, **role} for name, role in read_roles(project).items()],
    }


def describe_job(worker):
    """What runs, also in plain words, because nobody wants to read a line of Bash to know what happens."""
    job = worker.describe()
    last = next((line for line in reversed(job["lines"]) if line.strip()), "") if job else ""
    return job and {**job, "doing": say_plainly(last)}


def describe_file(project, proof):
    """How the page can show this proof to a person: "link", "picture", "file", or "" if it isn't on this laptop."""
    if re.match(r"https?://", proof):
        return "link"
    path = evidence.find_file(project, proof)
    return "" if path is None else "picture" if path.suffix.lower() in IMAGES else "file"


def describe_test(test):
    """The looks of the last round of testing, in their order."""
    return test and {**test, "looks": [{"name": LOOKS[look], **test["looks"][look]} for look in LOOKS if look in test["looks"]]}


def describe_rivals(board):
    return [{name: rival.get(name, "") for name in ("name", "title", "description", "sure", "page")} for rival in board.get("rivals", [])]


# ---------- What the buttons do ----------

def get_text(data, name, limit=MAX_WORDS):
    text = data.get(name, "")
    if not isinstance(text, str):
        raise ValueError(f'"{name}" must be a text.')
    if len(text) > limit:
        raise ValueError(f"This text has {len(text):,} characters, and at most {limit:,} fit here." + (" Save it as a file in the project, and write the file's name here." if limit >= MAX_WORDS else ""))
    return text.strip()


def show_my_work(project, is_shown):
    """If teammates see what I ask my agents, and which files I change."""
    write_settings(project, {**read_settings(project), "quiet": not is_shown})
    if not is_shown:
        hide_words(project, get_person(project))


def get_limits(data, hours, tokens):
    """How long agents may work alone, and how many new tokens they may use. hours, tokens: if the person said nothing."""
    try:
        hours, tokens = float(data.get("hours") or hours), int(float(data.get("tokens") or tokens))
    except (ValueError, OverflowError):
        raise ValueError("Write the hours and the tokens as a number.")
    if not 0 < hours <= 48 or not 0 < tokens <= 20_000_000:
        raise ValueError("Choose at most 48 hours and 20 million tokens.")
    return hours, tokens


def get_agent(project, data):
    if data.get("agent") not in list_agents(project):
        raise ValueError("Choose an agent that is installed on this laptop.")
    return data["agent"]


def start_job(project, worker, data):
    """Let agents or Python work. Only these fixed commands can be started from the page."""
    what = data.get("what")
    wish = {"hunt": "hunt", "test": "test_again", "replan": "replan"}.get(what)
    before = get(project, wish) if wish else None

    def forget():
        """It was stopped or it failed, so the plan of the whole team goes on where it was."""
        put(project, wish, None if before == "again" else before)

    if what in ("step", "build"):
        chosen = ["--task", data["task"]] if what == "build" and data.get("task") else []
        return worker.start("step", [["run", "--rounds", "1", *(["--build"] if what == "build" else []), *chosen, "--agents", get_agent(project, data)]])
    if what == "task":
        return start_task(project, worker, data)
    if what == "hunt":
        agent, holder = get_agent(project, data), find_holder(read_rows(project), "hunt")
        if holder.partition("/")[0] not in ("", get_person(project)):
            raise ValueError(f"{holder.partition('/')[0]}'s agent is searching right now, and one search at a time is enough. What it finds appears here by itself.")
        return worker.start("hunt", [["run", "--hunt", *([] if AGENTS[agent].get("without_github") else ["--agents", agent])]], forget)  # then another one does it
    if what == "test":
        return worker.start("test", [["run", "--test"]], forget)
    if what == "loop":
        hours, tokens = get_limits(data, 3, TOKENS)
        return worker.start("loop", [["run", "--hours", str(hours), "--max-tokens", str(tokens)]])
    if what == "first":
        return worker.start("first", [make_command(*get_limits(data, HOURS, TOKENS))])
    if what == "replan":
        return worker.start("replan", [["run", "--plan", "--agents", get_agent(project, data)]], forget)
    if what == "scan" and "link" in data:
        return worker.start("scan", [["scan", "--from", get_list(project, data)]])
    if what == "host":
        keys = [name for name in data.get("keys") or [] if re.fullmatch(r"\w+", str(name))]
        return worker.start("host", [["host", "--yes", f"--keys={','.join(keys)}"]])
    if what not in JOBS:
        raise ValueError("The page can't start that.")
    worker.start(what, [JOBS[what]])


def start_task(project, worker, data):
    """This very task, now, whatever step the plan is at. It gets our name, and the agent starts it with --task."""
    agent, me, board, rows = get_agent(project, data), get_person(project), read_board(project), read_rows(project)
    task_id = get_text(data, "id", 40)
    task = read_tasks(board).get(task_id)
    if task is None or task["status"] != "open" or task.get("by_hand"):
        raise ValueError("No agent can take this task any more.")
    if holder := find_holder(rows, task_id):
        raise ValueError(f"{holder} is on it already.")
    brief = board.get("brief")
    if not brief or get_phase(brief) == "over" or (is_early(board) and get_phase(brief) == "build"):
        raise ValueError("No agent can build now. The hackathon hasn't begun yet, or its deadline has passed.")
    finishing, hours_left = get_phase(brief) != "build", (brief["deadline_time"] - time.time()) / HOUR
    if finishing and not (task["kind"] == "fix" or task.get("first") or task.get("added") or task["kind"] == "evidence" and 2 * task.get("hours", 1) <= hours_left):
        raise ValueError("The deadline is near, so the agents only repair and collect proof now.")
    if begun := next((other for other_id, other in read_tasks(board).items() if other["status"] == "open" and find_holder(rows, other_id) == f"{me}/{agent}"), None):
        raise ValueError(f"{AGENTS[agent]['name']} is on another task: {one_line(begun['title'])}. An agent does one thing at a time.")
    if worker.job and not worker.job["ended"]:
        raise ValueError("Something is already running. Wait for it, or stop it first.")
    previous = task.get("person", "")
    changes = {"person": me, "agent": agent if task.get("agent") else ""}
    put(project, f"task/{task_id}", {**board[f"task/{task_id}"], **changes})
    if previous and previous != me:
        put(project, f"took/{task_id}", {"from": previous, "person": me, "time": time.time()})
    worker.start("step", [["run", "--rounds", "1", "--mine", "--task", task_id, "--agents", agent]])


def get_list(project, data):
    """A list of entries that the person knows: its link, or what they copied from a gallery that is closed to programs."""
    link, pasted = get_text(data, "link"), get_text(data, "pasted", 2_000_000)
    if not pasted:
        return complete_link(link)
    path = Path(project) / ".allnighter" / "pasted-list.html"
    path.write_text(pasted, encoding="utf-8")
    return str(path)


def start_reading(project, worker, data):
    """Read links, or text that the person pasted because the page refuses programs. Then an agent writes the brief."""
    agent = get_agent(project, data)
    places = [complete_link(place) for place in get_text(data, "links").split()]
    pasted = get_text(data, "pasted", 200_000)
    if pasted:
        path = Path(project) / ".allnighter" / "pasted.txt"
        path.write_text(pasted, encoding="utf-8")
        places.append(str(path))
    if not places:
        raise ValueError("Paste a link or the page's text first.")
    worker.start("read", [["read", *places], ["run", "--rounds", "1", "--agents", agent]])


def switch_autopilot(project, pilot, data):
    if not data.get("on"):
        return stop_autopilot(project, pilot, bool(data.get("finish")))
    _, tokens = get_limits(data, 1, autopilot.TOKENS)
    said = autopilot.turn_on(project, get_text(data, "scope", 10) or "plan", tokens, data.get("decides", True))
    pilot.forget()
    return said


def stop_autopilot(project, pilot, can_finish=False):
    """First the switch, so that nothing starts again. can_finish: the agent ends its step first, because its work would be lost.

    If this person alone went for first place, that ends too."""
    was_on = autopilot.read_pilot(project)["on"]
    autopilot.turn_off(project)
    if not can_finish and pilot.worker.job and not pilot.worker.job["ended"] and pilot.worker.job["name"] == "autopilot":
        pilot.worker.stop()
    if was_on and read_team(project) is None and get(project, "goal"):
        stop_goal(project)
    return "Autopilot is off. The agent finishes its step first." if can_finish else "Autopilot is off."


def stop_job(project, worker, pilot):
    """Whoever stops Autopilot's agent doesn't want it back in a minute."""
    if worker.job and worker.job["name"] == "autopilot":
        return stop_autopilot(project, pilot)
    return worker.stop()


def split_tasks(project, again=False):
    """Only among people who are in the team already. Whoever is only invited can't do anything yet."""
    people = [person["name"] for person in describe_people(read_rows(project), read_board(project), get_person(project)) if person["status"] != "invited"]
    given = share_out_tasks(project, people, again)
    return f"{given} {'task has' if given == 1 else 'tasks have'} a person now." if given else "Every open task has a person already."


def change_task(project, data):
    board = read_board(project)
    task, result = board.get(f"task/{data.get('id')}"), board.get(f"result/{data.get('id')}", {})
    if task is None:
        raise ValueError("This task doesn't exist any more.")
    changes = {name: get_text(data, name, 300 if name != "ready" else 2000) for name in ("person", "agent", "status", "result", "ready") if name in data}
    if changes.get("status", "open") not in ("open", "done", "dropped") or changes.get("agent", "") not in ("", *AGENTS):
        raise ValueError("A task can't have this value.")
    if "by_hand" in data:
        changes["by_hand"] = bool(data["by_hand"])
    # What became of a task has its own key, so two people who change it at the same moment don't undo each other.
    became = {name: changes.pop(name) for name in ("status", "result") if name in changes}
    if became.get("status") == "done" and task.get("proof_kind") and result.get("status") != "done":
        raise ValueError("Judges can't see this proof yet. Record it on the page Proof, good or bad. Then the task is done by itself.")
    if became:
        put(project, f"result/{data['id']}", {**result, **became, "time": time.time()})
    if changes:
        put(project, f"task/{data['id']}", {**task, **changes})


def try_to(end, *arguments):
    """The app closes. A busy database may not keep the other agents running."""
    try:
        end(*arguments)
    except Exception as error:
        print(f"While closing: {error}")


def free(project, data):
    """The person says that this agent has stopped, so others may take what it did: this task, or everything that this holder had."""
    name, holder, rows = get_text(data, "name", 40), get_text(data, "holder", 80), read_rows(project)
    locks = [key.removeprefix("claim/") for key in rows if key.startswith("claim/")]
    held = [lock for lock in locks if holder and find_holder(rows, lock) == holder]
    names = [name] if name in (held if holder else locks) else held  # somebody can do two things at once, and only one has stopped
    if not names:
        raise ValueError("Nobody is doing this.")
    for name in names:
        set_free(project, read_team(project), get_person(project), name)


def add_task(project, data):
    task = {name: get_text(data, name, 500) for name in ("title", "done_when", "kind", "person", "agent")}
    save_tasks(project, [{**task, "by_hand": bool(data.get("by_hand")), "added": True}])


def start_talk(project, worker, talks, data):
    """Each message gets an agent of its own, so the answer doesn't wait for the step that runs."""
    if sum(not talk.job["ended"] for talk in talks.values()) >= MOST_TALKS:
        raise ValueError(f"{MOST_TALKS} agents work on your messages already. Wait for one of them, or stop one.")
    working = {message_id for message_id, talk in talks.items() if not talk.job["ended"]}
    if any(asked["id"] in working and asked["text"] == get_text(data, "text", 30_000) for asked in list_messages(project)):  # three agents once prepared the same task at the same time
        raise ValueError("An agent works on exactly this already. Its answer comes on the page Ask.")
    chat = get_text(data, "chat", 20) if "chat" in data else None
    message = say(project, get_text(data, "text", 30_000), get_text(data, "page", 20), get_text(data, "agent", 20), get_text(data, "mode", 10) or "do", chat, read_pictures(data.get("pictures") or []))
    if answer_at_once(project, message):
        return
    talks[message] = Worker(project, f"talk/{message}.log", beside="chat")
    talks[message].on_end = lambda: worker.on_end()  # a step can have waited for it
    talks[message].start("talk", [["talk", "--answer", message, *(["--busy"] if is_busy(worker) else [])]])


def start_research(project, searches, data):
    """It changes no code, so it goes on beside everything else."""
    if sum(not worker.job["ended"] for _, worker in searches.values()) >= MOST_TALKS:
        raise ValueError(f"{MOST_TALKS} agents look into something already. Wait for one of them, or stop one.")
    topic = get_text(data, "topic")
    if not topic:
        raise ValueError("Write what you want to know first.")
    agent, search_id = get_agent(project, data), secrets.token_hex(3)
    worker = Worker(project, f"research-{search_id}.log", beside="research")
    worker.start("research", [["research", "--agents", agent, "--", topic]])
    searches[search_id] = (topic, worker)


def stop_research(searches, data):
    if data.get("id") in searches:
        _, worker = searches[data["id"]]
        if worker.job["ended"]:
            del searches[data["id"]]  # the person has read why it failed
        else:
            worker.stop()


def plan_again(project, worker, data, start):
    """If the agents work alone already, they do it as their next step."""
    if worker.job and not worker.job["ended"] and worker.job["name"] in ("loop", "first", "autopilot"):
        ask_for_plan(project)
        return "The agents do it as their next step."
    return start_or_wait(project, worker, {**data, "what": "replan"}, start) or "An agent is making the plan better now."


def share_ours(project, data):
    settings = data.get("ids")
    if read_team(project) is None:
        raise ValueError("There is no team yet that could get them.")
    if not isinstance(settings, list) or not settings or not all(isinstance(setting, str) for setting in settings):
        raise ValueError("Choose what to share first.")
    return share_settings(project, get_person(project), settings, bool(data.get("allowed")))


def is_talking(project, talks):
    """True while an agent does what a person asked for in the chat, and changes the project for it."""
    return any(message["id"] in talks and not talks[message["id"]].job["ended"] and message.get("alone", True) for message in list_messages(project))


def need_no_talk(project, talks):
    """An agent that does what a person asked for changes the project. A step would wait for it, and a check would see half of its work."""
    for message in list_messages(project):
        if message.get("alone") and message["id"] in talks and not talks[message["id"]].job["ended"]:
            raise Wait("An agent is doing what you asked for in the chat. Wait for its answer, or stop it there.")


def stop_talk(project, talks, data):
    message = get_text(data, "id", 20)
    if message in talks:
        talks[message].stop()
    stop_answer(project, message)


def undo_talk(project, talks, data):
    need_no_talk(project, talks)
    return undo_message(project, get_text(data, "id", 20))


def add_plan(app, project, worker, our_page_only, pilot):
    """Add the plan's addresses to the page's server."""
    close_cut_off(project)
    talks = {}  # {ID of a message: the Worker that waits for its answer}
    searches = {}  # {ID: (what somebody wants to know, the Worker that looks for it)}
    terminals = Terminals()

    def start(data):
        need_no_talk(project, talks)
        start_job(project, worker, data)

    worker.on_end = lambda: start_next(project, worker, start)

    def go_on():
        worker.is_paused = False
        autopilot.give_way(project, worker)
        worker.on_end()

    add_terminals(app, terminals)
    actions = {
        "talk": lambda data: start_talk(project, worker, talks, data),
        "talk/stop": lambda data: stop_talk(project, talks, data),
        "later/stop": lambda data: stop_test(project, get_text(data, "id", 20)),
        "talk/undo": lambda data: undo_talk(project, talks, data),
        "start": lambda data: start_or_wait(project, worker, data, start),
        "line/leave": lambda data: leave_line(worker, data.get("id"), project),
        "line/go": lambda data: go_on(),
        "remind": lambda data: set_remind_me(project, bool(data.get("on"))),
        "question/answer": lambda data: answer_question(project, get_text(data, "id", 40), get_text(data, "answer", 1000), get_person(project)),
        "stop": lambda data: stop_job(project, worker, pilot),
        "autopilot": lambda data: switch_autopilot(project, pilot, data),
        "pace": lambda data: put(project, "pace", check_pace(data.get("pace"))),
        "tasks/split": lambda data: split_tasks(project, bool(data.get("again"))),
        "task/next": lambda data: edit_task(project, get_text(data, "id", 40), is_next=True) and "",
        "first/stop": lambda data: stop_goal(project),
        "first/join": lambda data: join_by_itself(project, bool(data.get("on")), *get_limits(data, HOURS, TOKENS)),
        "research": lambda data: start_research(project, searches, data),
        "research/stop": lambda data: stop_research(searches, data),
        "finding": lambda data: add_finding(project, get_text(data, "text"), get_person(project)) and "",
        "finding/decide": lambda data: decide(project, data.get("id"), data.get("verdict"), get_text(data, "why", 300), get_person(project)),
        "replan": lambda data: plan_again(project, worker, data, start),
        "name": lambda data: vote(project, get_person(project), get_text(data, "name", 60)),
        "open": lambda data: open_from_page(project, worker, terminals, data),
        "terminal/end": lambda data: terminals.end(get_text(data, "id", 20)),
        "read": lambda data: start_reading(project, worker, data),
        "about": lambda data: put(project, f"about/{get_person(project)}", get_text(data, "text")),
        "adopt": lambda data: hand_over(project, get_text(data, "text"), get_person(project)),
        "fresh": lambda data: leave_hackathon(project),
        "vote": lambda data: put(project, f"vote/{get_person(project)}", get_text(data, "name", 200)),
        "choose": lambda data: choose_idea(project, get_text(data, "name", 200), get_person(project), bool(data.get("change"))),
        "task": lambda data: add_task(project, data),
        "task/change": lambda data: change_task(project, data),
        "memory/forget": lambda data: forget(project, get_text(data, "id", 20)),
        "task/confirm": lambda data: confirm_for_me(project, get_text(data, "id", 40), get_person(project), [p["name"] for p in describe_people(read_rows(project), read_board(project), get_person(project)) if p["status"] != "invited"]),
        "note": lambda data: add_note(project, get_text(data, "text"), "person"),  # also when an agent opened this app
        "evidence": lambda data: evidence.add(project, get_text(data, "claim", 300), get_text(data, "proof", 500), get_text(data, "task", 40)),
        "evidence/confirm": lambda data: evidence.confirm(project, get_text(data, "id", 40), get_person(project)),
        "online/allow": lambda data: start_online(project, get_person(project)),
        "online": lambda data: save_online(project, get_text(data, "link", 500)),
        "early": lambda data: put(project, "early_allowed", True if data.get("on") else None),
        "rule": lambda data: settle_rules(project, data.get("ids"), get_person(project), get_text(data, "why", 300), bool(data.get("undo"))),
        "submitted": lambda data: save_submitted(project, get_person(project), get_text(data, "link", 500), bool(data.get("undo"))),
        "evidence/stop": lambda data: evidence.stop_run(project, get_text(data, "id", 40)),
        "deadline": lambda data: change_deadline(project, get_text(data, "deadline", 40)),
        "features-until": lambda data: set_features_until(project, data.get("hours")),
        "free": lambda data: free(project, data),
        "skip": lambda data: skip_step(project, data.get("step"), bool(data.get("undo"))),
        "repository": lambda data: set_name(project, get_text(data, "name", 80)),
        "team/look": lambda data: describe_agreement(*look_at_team(Path(project))[1:]),
        "member/add": lambda data: add_member(project, get_text(data, "name", 40)),
        "member/remove": lambda data: remove_member(project, get_text(data, "name", 40)),
        "agents/use": lambda data: use_agent(project, get_text(data, "agent", 20), bool(data.get("on"))),
        "solo": lambda data: play_solo(project, get_text(data, "agent", 20)) if data.get("on") else play_together(project),
        "voice": lambda data: choose_voice(project, get_text(data, "voice", 60)),
        "voice/listen": lambda data: make_sample(project, get_text(data, "voice", 60)),
        "recording": lambda data: save_recording(project, get_text(data, "id", 16), get_text(data, "sound", 50_000_000)),
        "model": lambda data: save_choice(get_text(data, "agent", 20), get_text(data, "kind", 20), get_text(data, "model", 100), get_text(data, "effort", 20)),
        "push": lambda data: put(project, "no_push", None if data.get("on") else True),
        "quiet": lambda data: show_my_work(project, bool(data.get("on"))),
        "doing": lambda data: say_doing(project, get_person(project), get_text(data, "text", 120)),
        "learn": lambda data: add_lesson(project, get_person(project), get_text(data, "text", 300)),
        "settings": lambda data: save_settings(project, get_person(project), get_text(data, "text", 50_000), bool(data.get("share")) and read_team(project) is not None),
        "settings/share": lambda data: share_ours(project, data),
        "settings/stop": lambda data: stop_sharing(project, get_text(data, "id", 200)),
        "settings/theirs": lambda data: use_theirs(project, get_text(data, "id", 200)),
        "role": lambda data: add_role(project, get_text(data, "name"), get_text(data, "text"), bool(data.get("can_edit"))),
        "role/remove": lambda data: remove_role(project, get_text(data, "name")),
    }

    def stop_others():
        """The app closes, and then nobody could see or stop these agents any more."""
        for message, talk in talks.items():
            try_to(talk.stop)
            try_to(stop_answer, project, message, CUT_OFF)
        for _, search in searches.values():
            try_to(search.stop)
        try_to(terminals.end_all)

    app.state.stop_others = stop_others
    app.state.is_talking = lambda: is_talking(project, talks)

    @app.get("/api/plan")
    def show_plan():
        plan, shown = describe_plan(project, worker, talks, searches, pilot), terminals.describe()
        open_folders = [terminal["folder"] for terminal in shown]
        return {**plan, "waiting": [item for item in plan["waiting"] if item.get("folder") not in open_folders], "terminals": shown}

    @app.get("/api/talk/{name}/picture/{number}")
    def show_talk_picture(name: str, number: int):
        if path := find_picture(project, name, number):
            return FileResponse(path, headers={"X-Content-Type-Options": "nosniff"})
        raise HTTPException(404, "This picture isn't on this laptop.")

    @app.get("/api/talk/{name}")
    def show_steps(name: str, after: int = 0, run: float = 0):
        """The page asks every second while an agent works, so it gets only what is new since then."""
        if name == LIVE:
            return read_steps(project, LIVE, after, run)
        try:
            return describe_steps(project, talks, name, after, run)
        except ValueError as error:
            raise HTTPException(404, str(error))

    @app.get("/api/talk/{name}/changes")
    def show_talk_changes(name: str):
        try:
            return show_changes(project, name)
        except ValueError as error:
            raise HTTPException(404, str(error))

    @app.get("/api/files")
    def show_files(words: str = ""):
        return find_files(project, words[:100])

    @app.get("/api/models")
    def show_models():
        return describe_models()

    @app.get("/api/sessions")
    def show_sessions():
        return describe_sessions(project)

    @app.get("/api/rivals")
    def show_rivals():
        return describe_rivals(read_board(project))

    @app.get("/api/host")
    def show_hosting():
        try:
            return describe_hosting(project)
        except ValueError as error:
            raise HTTPException(400, str(error))

    @app.get("/api/file/{name}")
    def show_file(name: str):
        recording = re.fullmatch(r"voice-([0-9a-f]{16})", name)
        path = get_recording(project, recording[1]) if recording else Path(project) / ".allnighter" / PICTURES.get(name, "nothing")
        if not path.is_file():
            raise HTTPException(404, "This file isn't on this laptop.")
        return FileResponse(path)

    @app.get("/api/proof/{evidence_id}")
    def show_proof(evidence_id: str):
        item = get(project, f"evidence/{evidence_id}")
        path = item and evidence.find_file(project, item["proof"])
        if not path:
            raise HTTPException(404, "This file isn't on this laptop.")
        # It can be a page with a script, written by anybody. In a sandbox it can't press our buttons.
        return FileResponse(path, headers={"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff"})

    @app.post("/api/plan/{action:path}", dependencies=our_page_only)
    def do_action(action: str, data: dict = Body()):
        if action not in actions:
            raise HTTPException(404, "The page can't do that.")
        try:
            said = actions[action](data)
        except (ValueError, TypeError, OSError, RuntimeError) as error:
            raise HTTPException(400, str(error))
        share(project)
        return {"saved": True, "said": said if isinstance(said, str) else "", "terminal": said.id if isinstance(said, Terminal) else ""}
