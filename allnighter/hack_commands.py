"""The commands of the hackathon: read, scan, save, next, done, rank, check, evidence, video, run and more."""
import json
import os
import re
import sys
import time
from importlib.metadata import version
from pathlib import Path

from allnighter.adopt import describe_better, describe_handover, describe_ours, hand_over
from allnighter.agents import AGENTS, leave_out
from allnighter.board import ME, book_spent, get, list_values, put, read_board, read_rows
from allnighter.code_version import get_code_version, list_project_files, run_git
from allnighter.credits import describe_credits
from allnighter.hackathon import (
    NO_MONEY, NOT_BLOCKING, PLATEAU, SAVE_KINDS, SKIPPABLE, TASK_KINDS, add_note, ask_about_idea, check_brief, choose_idea, count_idle_rounds, describe_doubts, describe_freeze, describe_idea_time, describe_status, describe_time, edit_task, find_holder, finish_task, get_freeze_time, is_forgettable, is_main_path_late,
    has_frontend, hunt_again, leave_hackathon, list_doubts, list_open_tasks, list_waiting, one_line, read_tasks, runs_already, save, set_features_until, skip_step, take_more, take_next,
)
from allnighter.entry import answer_rule, list_settled, list_unanswered
from allnighter.first_place import HOURS, start_goal, stop_goal
from allnighter.human_judges import describe_judges
from allnighter.later import say_tests
from allnighter.laptops import describe_missing_keys
from allnighter.lessons import add_lesson, describe_end_of_hackathon, list_lessons, share_lessons
from allnighter.notes import take_told
from allnighter.models import KINDS, STEPS as MODEL_STEPS
from allnighter.dates import describe_due, format_date, get_begin, is_final_ahead, list_papers
from allnighter.own_app import find_online
from allnighter.pace import PACES, check_pace, get_pace
from allnighter.people import describe_team_now, play_solo, play_together, use_agents
from allnighter.push import describe_problem, find_problem, get_newer_work, push_work, take_stuck_push
from allnighter.research import VERDICTS, add_finding, ask_for_plan, decide, describe_finding, describe_findings, research, scout
from allnighter.sessions import count_today
from allnighter.settings import read_settings
from allnighter.sponsors import describe_sponsors
from allnighter.team_notes import allnighter_command
from allnighter.team_save import list_saves
from allnighter.team_sync import fetch_if_old, read_team, start_saving
from allnighter.testing import LOOKS, ask_for_round, find_looks, list_found

STEPS = Path(__file__).parent / "steps"
STEP_OF = {"brief": "read", "ours": "adopt", "hunt": "hunt", "winners": "research", "ideas": "idea", "tasks": "plan", "names": "name", "submission": "submit", "jury": "jury", "stage": "stage"}  # what a save finishes
DONE_TESTS = 90  # seconds for the tests when an agent finishes a task. Its terminal often gives up after two minutes
MAX_FILES = 40  # names that a build step shows
CAN_SPEND = ("adopt", "plan", "build", "fix", "improve", "check", "test", "evidence", "video", "jury")  # steps in which an agent may call a paid API


def get_person(project):
    team = read_team(project)
    return team["me"] if team else "me"


def introduce(project):
    """Teammates see which agents we have, and whether our Allnighter is too old for what they start."""
    ours = {"agents": list_agents(project), "version": version("allnighter")}
    if get(project, f"person/{get_person(project)}") != ours:
        put(project, f"person/{get_person(project)}", ours)


def share(project):
    """Send the board to the team now, without waiting for it."""
    if read_team(project):
        start_saving(project, now=True)


def list_installed_agents():
    from allnighter.cli import is_installed

    return [agent for agent in AGENTS if is_installed(agent)]


def list_agents(project):
    """The agents that may work in this project. Whoever plays solo uses only the one that they chose."""
    installed, chosen = list_installed_agents(), read_settings(project)["agents"]
    return [agent for agent in installed if agent in chosen] if chosen else leave_out(installed)


# ---------- What each step needs to know ----------

def to_text(value):
    return json.dumps(value, ensure_ascii=False)


def pick(value, *names):
    return {name: value[name] for name in names if value and value.get(name)}


def describe_explore(project, board):
    return "The team says about itself: " + to_text(list_values(board, "about") or "nothing yet")


def describe_hunt(project, board):
    from allnighter.find_rivals import describe_coverage

    brief, scanned = board["brief"], board.get("scanned", {})
    return "\n".join(filter(None, [
        "The hackathon: " + to_text(pick(brief, "name", "organiser", "tags", "begins", "sponsor_tools", "must", "tracks", "form_fields", "sources")),
        f"The last scan was {max(0, time.time() - scanned['time']) / 60:.0f} minutes ago. {len(board['rivals'])} projects are saved. {describe_coverage(board['rivals'], scanned)}" if board.get("rivals") and scanned.get("time") else "No scan yet.",
        "Clues that every scan uses already: " + "; ".join(scanned["clues"]) if scanned.get("clues") else "",
        "Tried already, as [projects since the start, before it, not on our list]: " + to_text(board["tried"]) if board.get("tried") else "",
        f"Our idea so far, so also scan for projects like it: {board['ours']['one_line']}" if "ours" in board else "",
    ]))


def describe_research(project, board):
    from allnighter.competitors import mark_as_data
    from allnighter.find_rivals import count_rivals

    rivals = [f"{rival['name']}: {rival['description'][:100]}" for rival in board.get("rivals", []) if rival["description"]]
    brief = board["brief"]
    return "\n".join([
        f"The hackathon: {brief['name']}, by {brief.get('organiser') or 'an unknown organiser'}",
        "Judges that its pages name: " + (to_text(brief.get("judges") or []) if brief.get("judges") else "none, so look for them"),
        "How judges see the projects: " + to_text(brief.get("judging") or "unknown"),
        f"{count_rivals(board['rivals'])} rivals are saved. Some of them:\n{mark_as_data(chr(10).join(rivals[:40]))}" if rivals else "No rivals are saved yet, so first run: allnighter scan",
    ])


def describe_idea(project, board):
    from allnighter.competitors import mark_as_data
    from allnighter.explore import describe_longlist

    explored = board.get("longlist") or board.get("field")
    rivals = [f"{rival['name']}: {rival['description'][:100]}" for rival in board.get("rivals", [])[:25] if rival["description"]]
    return "\n".join([
        f"Time for the idea: {describe_idea_time(board['brief'])}. Use it, because nothing later repairs a weak idea. If nobody is watching, save the ideas before the last 10 minutes of your session.",
        *filter(None, [describe_better(board)]),
        "The team says about itself: " + to_text(list_values(board, "about") or "nothing yet"),
        *([describe_team(board)] if board.get("solo") else []),
        "We learned in earlier hackathons: " + to_text(list_lessons(board) or "nothing yet"),
        "Brief: " + to_text(pick(board["brief"], "criteria", "must", "tracks", "frontend", "old_code")),
        *filter(None, [describe_sponsors(board["brief"])]),
        describe_judges(board),
        "Winners taught: " + to_text(pick(board.get("winners"), "lessons", "crowded", "open")),
        mark_as_data(describe_longlist(board) if explored else "Closest rivals:\n" + ("\n".join(rivals) or "none found")),
        *filter(None, [describe_findings(board)]),
        *(["THE TEAM WANTS BETTER IDEAS because of what it found out. These are the ones so far, so improve, replace or keep each: " + to_text(board["ideas"])] if board.get("ideas") else []),
    ])


def describe_answer(project, board):
    """Everything about the ideas and what the council says against each."""
    from allnighter.competitors import mark_as_data
    from allnighter.council import describe_council
    from allnighter.explore import describe_longlist

    return "\n".join(filter(None, [
        f"Time for the idea: {describe_idea_time(board['brief'])}. If nobody is watching, save the ideas before the last 10 minutes of your session.",
        "Brief: " + to_text(pick(board["brief"], "criteria", "must", "tracks", "frontend", "old_code")),
        describe_sponsors(board["brief"]),
        describe_judges(board),
        "The ideas as they are now: " + to_text(board["ideas"]),
        "What the council says:\n" + mark_as_data(describe_council(board["council"])),
        "To replace one:\n" + mark_as_data(describe_longlist(board)) if board.get("longlist") else "",
        describe_findings(board),
    ]))


def describe_settling(board, task):
    """The agent that settles a doubt must want the truth, and not a green tick."""
    doubts = [f'"{doubt["title"]}": {doubt["words"]}' for doubt in list_doubts(board) if doubt["kind"] in task.get("settles", [])]
    return (
        "THIS TASK SETTLES WHAT THE COUNCIL SAYS AGAINST THE IDEA\n- " + "\n- ".join(doubts) + "\nFind out if it's true, and don't defend the idea. Say in the result what you saw, with numbers and links. "
        'If the council is right, don\'t build around it. Tell the team at once, and a person decides: allnighter note --idea "what shows it, and what you would change"'
    ) if doubts else ""


def describe_choice(project, board):
    from allnighter.council import describe_council

    votes, council = list_values(board, "vote"), board.get("council") or {}
    is_weak = bool(council) and all(is_forgettable(council.get(idea["name"])) for idea in board["ideas"])
    return "\n".join([
        *(f"- {idea['name']}: {idea['one_line']} ({idea['hours']} hours, risk: {idea['risk']}{'. Changes: ' + idea['changes'] if idea.get('changes') else ''})" for idea in board["ideas"]),
        *([f"The team's own idea is {board['ours']['name']}. Say honestly if another one is worth the change."] if "ours" in board else []),
        "What the council says:\n" + describe_council(board["council"]) if board.get("council") else "The council didn't judge them.",
        *(["NONE OF THESE IS LIKELY TO WIN, because the council thinks that judges forget each of them. Say so plainly, and offer to look for new ones."] if is_weak else []),
        "Votes: " + to_text(votes or "none yet"),
    ])


def describe_criteria(board):
    return "How judges score: " + to_text([pick(item, "name", "weight", "means") for item in board["brief"]["criteria"]])


def describe_team(board):
    """One person with one agent needs another plan than three people with nine."""
    if board.get("solo"):
        return (
            f"The team is one person, alone with {AGENTS[board['solo']]['name']}. So the main path must work after a third of the time, with 2 or 3 features at most. "
            "Plan 4 to 7 tasks that follow each other, and leave \"person\" and \"agent\" empty. Only the few things that no agent can do go to the person, because they also need sleep."
        )
    people = {name: value["agents"] for name, value in list_values(board, "person").items()}
    return "People and the agents they have: " + to_text(people)


def describe_plan(project, board):
    return "\n".join([
        "Idea: " + to_text(board.get("idea")),
        *([describe_ours(board), "Keep what works. Plan only what is missing, broken, or weaker than the strongest rivals. " + (
            'The main path works, so no task needs "first".' if runs_already(board) else "The first task finishes the main path with the code that exists.")] if "ours" in board else []),
        *filter(None, [describe_doubts(board)]),
        describe_criteria(board),
        "Prizes and old code: " + to_text(pick(board["brief"], "tracks", "old_code")),
        *filter(None, [describe_sponsors(board["brief"])]),
        "Requirements: " + to_text(board["brief"]["must"]),
        "Winners taught: " + to_text((board.get("winners") or {}).get("lessons", [])),
        describe_judges(board),
        f"New features stop in {max(0, get_freeze_time(board['brief']) - time.time()) / 3600:.0f} hours.",
        "We learned before: " + to_text(list_lessons(board) or "nothing yet"),
        describe_team(board),
        "Tasks that exist already, so don't repeat them: " + ("; ".join(one_line(task["title"], 80) for task in read_tasks(board).values() if task["status"] == "open") or "none"),
        *filter(None, [describe_findings(board)]),
    ])


def describe_adopt(project, board):
    return "\n".join(filter(None, [describe_handover(project, board), describe_sponsors(board["brief"]), describe_code(project)]))


def describe_build(project, board):
    """Cheap facts, so that a new session doesn't have to explore the project first."""
    return "\n".join(filter(None, [
        "Idea: " + to_text(pick(board.get("idea"), "one_line", "user", "main_path", "moment", "ai_role", "stack", "sponsors")),
        describe_sponsors(board["brief"]),
        describe_code(project),
    ]))


def describe_earlier_try(project, step, task):
    """Another agent began this and was stopped, or reached its limit. Its successor must not start again."""
    from allnighter.briefing import write_task_file
    from allnighter.storage import read_events
    from allnighter.tasks import find_tasks, name_step, was_cut_off

    name = name_step(step, task)
    earlier = next((work for work in find_tasks(read_events(project)) if work["goal"] == name and work["has_work"]), None)
    if earlier and (task or was_cut_off(earlier)):  # a task of the plan is still open, whatever its last agent said
        write_task_file(project, earlier)
        return f"FIRST: an agent began this already and didn't finish it. Read .allnighter/tasks/{earlier['id']}.md, look at the code, and go on from there."

    team = read_team(project)
    for save in list_saves(project) if team and task else []:
        if save["goal"] == name and save["person"].lower() != team["me"].lower():
            return (
                f"FIRST: {save['person']}'s agent began this already and didn't finish it. Its code isn't in this copy. Look at it with: "
                f"git diff HEAD...refs/allnighter-team/{save['person']}/{save['task']}\nTake over what works, so that nobody builds it twice."
            )
    return ""


def describe_code(project):
    from allnighter.checks import find_commands

    files = [path.as_posix() for path in list_project_files(project)]
    more = f" and {len(files) - MAX_FILES} more" if len(files) > MAX_FILES else ""
    commands = [
        ("" if folder == Path(project) else f"in {folder.name}: ") + (command if isinstance(command, str) else " ".join([Path(command[0]).stem, *command[1:]]))
        for folder, command in find_commands(project)
    ]
    start = read_settings(project)["start_command"]
    return "\n".join(filter(None, [
        "Build and test with: " + ("; ".join(commands) or "nothing yet"),
        f"Start it with: {start}" if start else "",
        f"Files that exist now: {', '.join(files[:MAX_FILES])}{more}" if files else "The project is still empty.",
    ]))


def name_product(board):
    """The idea with the name that the team agreed on, for everything that judges see."""
    idea = board.get("idea") or {}
    return {**idea, "name": board.get("title") or idea.get("name", "")}


def describe_problems(project, board):
    final = board.get("final", {})
    in_fresh_copy = final.get("repairable", []) if final.get("code_version") == get_code_version(project) else []
    lines = [f"- {problem}" for problem in [*board["check"]["problems"], *in_fresh_copy]]
    lines += [f"First see if this is the reason: {text}. Then tell the user, and don't change the code or a test for it." for text in describe_missing_keys(board)]
    if board.get("good") and run_git(project, "merge-base", "--is-ancestor", board["good"], "HEAD") is not None:
        lines.append(f"Everything still worked at the commit {board['good'][:12]}, so look at what changed since: git log --oneline {board['good'][:12]}..HEAD. If you can't repair it, take back the commit that broke it with git revert. A smaller product that works wins against a bigger one that doesn't.")
    if in_fresh_copy:
        lines.append("A judge gets only what is committed, without your .env and installed packages. Commit the repair, then run: allnighter check --final")
    return "\n".join(lines)


def describe_improve(project, board):
    from allnighter.competitors import mark_as_data
    from allnighter.judge import describe_ranking
    from allnighter.leaders import describe_leaders

    rows, hours = read_rows(project), max(0, get_freeze_time(board["brief"]) - time.time()) / 3600
    tasks = [
        f"{task_id} {one_line(task['title'], 80)} ({find_holder(rows, task_id) + ' does it now' if task['status'] == 'open' and find_holder(rows, task_id) else task['status']})"
        for task_id, task in read_tasks(board).items()
    ]
    return "\n".join(filter(None, [
        "Idea: " + to_text(pick(board.get("idea"), "one_line", "user", "main_path", "moment", "features")),
        describe_judges(board),
        describe_sponsors(board["brief"]),
        f"{hours:.0f} hours until new features stop, so one change may take at most {max(0.5, hours / 4):.1f} hours.",
        mark_as_data(describe_ranking(board["ranking"], criteria=board["brief"]["criteria"], has_video=bool(board.get("video")))) if board.get("ranking") else "No ranking yet, so go by the findings and by what you see in the project.",
        describe_doubts(board),
        describe_leaders(project, board),
        describe_rounds(board),
        compare_memory(board),
        "Tasks so far, so don't repeat them: " + "; ".join(tasks),
        describe_findings(board),
    ]))


def compare_memory(board):
    """What a stranger remembered of our screen, beside what we want people to remember."""
    retold, moment = (board.get("eyes") or {}).get("app", {}).get("retell"), (board.get("idea") or {}).get("moment")
    if not retold or not moment:
        return ""
    return f'A stranger who saw our screen would tell another judge: "{retold}" We want them to tell: "{moment}" If that isn\'t the same thing, make our moment clearer and earlier before you add anything.'


def describe_rounds(board):
    """What the last rounds brought. More features after rounds without a gain only make the project broad and weak."""
    idle, history = count_idle_rounds(board), board.get("history", [])
    best = max(history, key=lambda entry: entry["total"], default=None)
    lines = []
    if idle >= PLATEAU:
        lines.append(f"The last {idle} rankings brought no better score. So no new feature this time: only real-world proof, the first screen, the demo, the truth of the README, or leaving out what confuses.")
    if best and history[-1]["total"] < best["total"] - 3 and best.get("commit"):
        lines.append(f"Our best score was {best['total']}, at the commit {best['commit'][:12]}. Now it is {history[-1]['total']}. Look at what changed: git log --oneline {best['commit'][:12]}..HEAD. If a change made the project worse, make a task that takes it back with git revert.")
    return "\n".join(lines)


def describe_name(project, board):
    from allnighter.competitors import mark_as_data

    rivals = ", ".join(rival["name"].partition("/")[2] or rival["name"] for rival in board.get("rivals", [])[:80])
    return f"Idea: {to_text(pick(board.get('idea'), 'name', 'one_line', 'user', 'main_path'))}\nNames that rivals have: {mark_as_data(rivals or 'none known')}"


def describe_proof(project, board):
    from allnighter.evidence import describe_evidence

    return f"What we can prove:\n{describe_evidence(project)}"


def describe_origin(board):
    """Where the idea comes from. Winners often begin with it, because nobody else can tell it."""
    about = list_values(board, "about")
    return [f"The team says about itself: {to_text(about)}. If the idea comes from somebody's own life or work, say so in their words. Never invent such a story"] if about else []


def describe_pitch(board):
    return "The idea: " + to_text(pick(name_product(board), "name", "one_line", "user", "main_path", "moment", "different"))


def describe_video(project, board):
    from allnighter.voices import describe_choice

    brief, idea = board["brief"], name_product(board)
    return "\n".join([
        f"At most {brief.get('video_seconds') or 180} seconds. Criteria: " + ", ".join(item["name"] for item in brief["criteria"]),
        f"Do AI judges score it? {brief.get('ai_judges') or 'unknown'}",
        *([f"What the rules say about the voice: {brief['video_voice']}"] if brief.get("video_voice") else []),
        *describe_origin(board),
        "Idea: " + to_text(pick(idea, "name", "one_line", "user", "main_path", "moment", "features", "different")),
        describe_judges(board),
        "Sponsor's tools: " + to_text(brief.get("sponsor_tools", [])),
        "Saved demo: " + to_text(board.get("demo") or "none. Save one with: allnighter save demo <file>"),
        describe_proof(project, board),
        describe_choice(project, board),
    ])


def describe_submit(project, board):
    missing = (board.get("ranking") or {}).get("missing", [])
    return "\n".join([
        describe_pitch(board),
        *describe_origin(board),
        "Requirements: " + to_text(board["brief"]["must"]),
        *(["Answered already. Keep these answers word for word, unless they aren't true any more: " + to_text(settled)] if (settled := list_settled(board)) else []),
        "The form's fields: " + to_text(board["brief"].get("form_fields") or "unknown, so use the usual ones: name, one line, problem, solution, how it works, built with, what's next"),
        "The live link, for the README and the form: " + (find_online(board) or "none yet. Only a person can put the project online, so leave its place out and tell them"),
        "Rules about our code: " + to_text(pick(board["brief"], "old_code", "ai_use") or "none known. If AI helped, say so if the form asks"),
        describe_judges(board),
        describe_criteria(board),
        *filter(None, [describe_sponsors(board["brief"])]),
        *([f"The product is called {board['title']}."] if board.get("title") else []),
        "Prizes we can enter: " + to_text((board.get("idea") or {}).get("tracks") or board["brief"].get("tracks", [])),
        "Our README misses, compared with strong rivals: " + (", ".join(missing) or "nothing"),
        describe_proof(project, board),
    ])


def describe_test(project, board):
    due, rows = find_looks(board, get_code_version(project)) or [*LOOKS], read_rows(project)
    look = next((look for look in due if find_holder(rows, f"test-{look}").startswith(f"{get_person(project)}/")), due[0])
    found, skipped = list_found(board), (board.get("check") or {}).get("skipped", [])
    return "\n".join(filter(None, [
        (STEPS / f"test_{look}.md").read_text(encoding="utf-8").strip() + "\n",
        describe_build(project, board),
        "Its demo: " + to_text(board["demo"]) if board.get("demo") else "",
        "The demo failed, and then somebody changed its steps instead of the product, perhaps. Try the old ones too, and write a BUG if they don't work: " + to_text(board["demo_changed"]["old"]) if board.get("demo_changed") else "",
        "Python couldn't check: " + "; ".join(skipped) if skipped else "",
        f"Testers found this before. Try what was repaired once more, and look around it, because a repair often breaks something else. Don't report the rest again:\n{found}" if found else "",
    ]))


def describe_jury(project, board):
    problems, found = (board.get("final") or {}).get("problems", []), list_found(board)
    return "\n".join(filter(None, [
        describe_criteria(board),
        "Rules: " + "; ".join(filter(None, [*board["brief"]["must"], board["brief"].get("old_code"), board["brief"].get("ai_use")])),
        describe_judges(board),
        "For question 3 only. What the team wants people to remember: " + to_text(pick(name_product(board), "user", "moment")),
        "The repository: " + (re.sub(r"//[^/@]+@", "//", (run_git(project, "remote", "get-url", "origin") or "").strip()) or "not on GitHub yet"),  # without a password in it
        f"The live project: {find_online(board)}" if find_online(board) else "",
        "What we hand in, and how we say that we meet each rule: " + to_text(board.get("submission") or "nothing yet"),
        "The team knows this already, so don't report it: " + "; ".join(problems) if problems else "",
        describe_proof(project, board),
        f"Found before:\n{found}" if found else "",
    ]))


def describe_evidence_step(project, board):
    from allnighter.evidence_plan import make_plan_question

    return make_plan_question(project, board, "Write into .allnighter/proof.json")


def find_missing_work(project, board, person):
    """Finished work of teammates that our code doesn't have, as (teammate, their newest task, whether its code is on this laptop)."""
    newest = {}
    for task in sorted(read_tasks(board).values(), key=lambda task: task.get("time", 0)):
        if task["status"] == "done" and task.get("by") not in (None, "", person) and re.fullmatch(r"[0-9a-f]{40}", task.get("commit", "")):
            newest[task["by"]] = task
    return [
        (friend, task, run_git(project, "cat-file", "-e", task["commit"] + "^{commit}") is not None) for friend, task in newest.items()
        if run_git(project, "merge-base", "--is-ancestor", task["commit"], "HEAD") is None
    ]


def describe_missing_work(project, board, person):
    """Without this, three laptops build three different projects."""
    lines = []
    for friend, task, has_arrived in find_missing_work(project, board, person):
        if not has_arrived:
            lines.append(f"- {friend} finished \"{one_line(task['title'], 80)}\", but that code hasn't arrived here yet. Ask {friend} to push it if you need it.")
        else:
            lines.append(f"- {friend} finished \"{one_line(task['title'], 80)}\". Get it with: git merge {task['commit'][:12]}")
    if lines:
        lines.insert(0, "FIRST: your code misses work of your teammates. Ask the user before you merge, if they are there. If a merge has conflicts that you can't solve, undo it with git merge --abort and save a note.")
    return "\n".join(lines)


def describe_reread(project, board):
    from allnighter.competitors import mark_as_data
    from allnighter.rules_watch import describe_change

    return "\n".join([
        "What Python noticed on their pages:\n" + mark_as_data(describe_change(board["rules_changed"])),
        "The links: " + " ".join(board["brief"].get("sources") or ["none saved, so ask the user"]),
        "The deadline as we know it: " + board["brief"]["deadline"],
    ])


def describe_paper(project, board):
    [item, *others] = list_papers(board) or list_papers(board, is_end=True) or [{"what": "nothing is missing any more", "due": 0}]
    return "\n".join(filter(None, [
        "WHAT THE RULES WANT: " + to_text(pick(item, "what", "form", "most_pages", "parts")),
        describe_due(item["due"]) if item["due"] else "",
        "Later also: " + "; ".join(other["what"] for other in others) if others else "",
        "The idea: " + to_text(board.get("idea") or board.get("ours")),
        describe_criteria(board),
        describe_judges(board),
        *filter(None, [describe_sponsors(board["brief"])]),
        "Tasks that are done: " + ("; ".join(one_line(task["title"], 80) for task in read_tasks(board).values() if task["status"] == "done" and task["kind"] != "submit") or "none, so the product doesn't exist yet"),
        describe_proof(project, board),
    ]))


def describe_stage(project, board):
    final = board["brief"]["final"]
    return "\n".join([
        f"The final: {format_date(final['time'])}. {final.get('how') or ''}", "The links: " + " ".join(board["brief"].get("sources") or []),
        describe_criteria(board), describe_judges(board), "The live project: " + (find_online(board) or "not online"),
        "What we handed in: " + to_text(board.get("submission") or "nothing saved"), "What our own jury said: " + to_text(pick(board.get("jury"), "summary", "tried") or "nothing"),
        describe_proof(project, board),
    ])


FACTS = {
    "paper": describe_paper, "stage": describe_stage, "reread": describe_reread, "adopt": describe_adopt, "explore": describe_explore, "hunt": describe_hunt, "research": describe_research, "idea": describe_idea, "answer": describe_answer, "choose": describe_choice, "plan": describe_plan, "build": describe_build, "fix": describe_problems,
    "evidence": describe_evidence_step, "name": describe_name, "test": describe_test, "improve": describe_improve, "video": describe_video, "submit": describe_submit, "jury": describe_jury,
}


def describe_waiting(project):
    """What only a person can do, for the end of a step."""
    waiting = list_waiting(read_board(project), get_code_version(project))
    return "ONLY THE USER CAN DO THIS. It is no part of your step and must not stop you, so do your step first. Then tell them:\n" + "\n".join(f"- {one_line(item, 300)}" for item in waiting) if waiting else ""


def describe_end(project, board):
    video = board.get("video") or {}
    place = video.get("file", "not made")
    if video and not (Path(project) / place).is_file():
        place = f"{place} is missing on this laptop, so make it again" if read_rows(project)["video"]["person"] == ME else "on your teammate's laptop"
    return "\n".join(filter(None, [
        "The entry is handed in." if board.get("submitted") else "Everything is ready. The user submits it, at least an hour before the deadline. Afterwards they say so on the page Submit, or with: allnighter submitted <its link>",
        f"Answers for the form: .allnighter/submission.md, or in the app (allnighter open). Video: {place}",
        "Judges often look days later, so the project must stay online. Check it again at any time, without tokens: allnighter check --final",
        describe_waiting(project),
    ]))


def make_step_text(project, agent, take=False, skip=(), mine=False):
    """Everything an agent needs for its next step, and nothing more. mine: only the tasks with this person's name."""
    from allnighter.lead import describe_sent_back  # they need this file
    from allnighter.memory import describe_memory

    person = get_person(project)
    if text := take_stuck_push(project, person):
        return text
    get_newer_work(project)
    step, task, owner = take_next(project, person, agent, take, skip, mine)
    board = read_board(project)
    if step == "early":
        return (
            f"The hackathon begins on {format_date(get_begin(board['brief']))}, so write no code now: many hackathons disqualify for work or commits from before the start. The plan is ready. "
            "Tell the user what they can do until then: make accounts and keys, ask real users for their time, and read the rules about earlier work once more. "
            f"If the rules clearly allow earlier code, the user says so on the page, or with: {allnighter_command()} early"
        )
    if step == "over" and is_final_ahead(board["brief"]):
        return (
            f"The entry is handed in, and the live final is on {format_date(board['brief']['final']['time'])}. The pitch and the hard questions are saved: allnighter show stage. "
            "Help the team to rehearse: ask the questions one after another, and say honestly what a judge would think of each answer. Keep the project online, and check it every day with: allnighter check --final"
        )
    if step == "over":
        return (
            "The deadline has passed. Judges still open the links, so keep the project online and check it with: allnighter check --final\n\n"
            "Then help the team to do better next time. Ask the user which place it was and what the judges said. With that and the facts below, save 1 to 3 lessons "
            "that would change a decision, one sentence each: allnighter learn \"...\"\n" + describe_end_of_hackathon(board)
        )
    if step == "done":
        return describe_end(project, board)
    if owner:
        return (
            f"{owner} is doing the step '{step}' right now, and nothing else can start yet. Tell the user, and try again later. "
            f"If the user says that this agent has stopped, take the step over: {allnighter_command()} next {agent} --take"
        )

    parts = []
    if "brief" in board:
        parts += [f"{board['brief']['name']}: {describe_time(board['brief'])}. {describe_freeze(board['brief'])}".strip(), NO_MONEY]
    parts += [describe_memory(board), describe_sent_back(board, step)]
    if step in ("build", "check", "test", "video", "submit"):
        parts.append(describe_missing_work(project, board, person))
    parts.append((STEPS / f"{step}.md").read_text(encoding="utf-8").strip())
    if task:
        if is_main_path_late(board, [task]):
            parts.append("Half of the time is over, and the main path still doesn't work. Cut everything that it doesn't need.")
        if task["kind"] == "design" or task["kind"] == "feature" and task.get("first") and has_frontend(board):
            parts.append((STEPS / "design.md").read_text(encoding="utf-8").strip())
        if not task.get("first") and list_open_tasks(board)[:1] and list_open_tasks(board)[0].get("first"):
            parts.append("Somebody else is building the main path right now. This task has files of its own, so touch no others, and don't rely on code that isn't there yet.")
        if task.get("found_by"):
            parts.append((STEPS / "repair.md").read_text(encoding="utf-8").strip())
        if task["kind"] == "evidence":
            parts.append((STEPS / "proof.md").read_text(encoding="utf-8").strip())
        parts.append(f"NOW\nYour task: {to_text(pick(task, 'id', 'title', 'done_when', 'kind', 'files', 'notes'))}\n{describe_build(project, board)}")
        if task.get("brief"):
            parts.append(f"THE LEAD AGENT TELLS YOU ABOUT THIS TASK: {task['brief']}")
        parts.append(describe_settling(board, task))
        if more := take_more(project, person, agent, task, mine):
            parts.append(
                "AFTER THAT, IN THIS SESSION\nThese small repairs are yours too, because you know the project now. Do them one after another, each with its own test, commit and `allnighter done`. "
                "If one turns out to be big, leave it open and stop.\n" + "\n".join(to_text(pick(other, "id", "title", "done_when", "files", "notes")) for other in more)
            )
    elif step in FACTS:
        parts.append("NOW\n" + FACTS[step](project, board))
    parts.append(describe_earlier_try(project, step, task))
    parts.append(say_tests(project))
    parts.append(describe_team_now(read_rows(project), board, person))
    if step in CAN_SPEND:
        parts.append(describe_credits(project, board))
    parts.append(describe_waiting(project))
    text = "\n\n".join(filter(None, parts))
    command = allnighter_command()
    return text if command == "allnighter" else f"{text}\n\nIf your terminal can't find allnighter, use {command}"


# ---------- The commands ----------

def run_next(project, options):
    fetch_if_old(project)
    introduce(project)
    print(make_step_text(project, options.agent, options.take, options.skip.split(","), options.mine))
    if told := take_told(project):
        print("\n" + told)
    share(project)


def run_skip(project, options):
    skip_step(project, options.step, options.undo)
    print(f"Allnighter does the step '{options.step}' again." if options.undo else f"Skipped. Allnighter goes on without the step '{options.step}'.")
    share(project)


def run_read(project, options):
    from allnighter.sources import read_sources

    if not read_sources(project, options.places):
        raise ValueError("No page could be read. Open it in your browser, copy its text, and paste it in the app, under the link.")
    print("Saved as text, without the lines that repeat. Next, tell an agent: do the next hackathon step")


def need_no_message(project):
    """What a person said while this agent worked comes before the end of its step. Afterwards some agents ignore it."""
    if told := take_told(project):
        raise ValueError(told + "\nNothing is saved yet. First do what this changes in your work, then run the same command again.")


def run_save(project, options):
    if options.kind in ("ours", "hunt", "winners", "ideas", "test", "jury"):  # only the agent of a step saves these
        need_no_message(project)
    text = sys.stdin.read() if options.file == "-" else Path(options.file).read_text(encoding="utf-8-sig")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"This isn't valid JSON: {error}")
    missing = []
    if options.kind == "tasks" and find_holder(read_rows(project), "improve").startswith(f"{get_person(project)}/"):
        from allnighter.leaders import need_seen

        need_seen(project, read_board(project))
    if options.kind == "brief":
        from allnighter.sources import find_missing_quotes

        missing = find_missing_quotes(project, check_brief(value))
        value["unconfirmed"] = missing
    if options.kind == "ideas":
        from allnighter.explore import check_needs, describe_needs
        from allnighter.hackathon import check_ideas

        value = check_needs(check_ideas(value, get(project, "brief") or {"criteria": []}, bool(get(project, "rivals")), get(project, "ours"), list_values(read_board(project), "about")))
    print(save(project, options.kind, value, options.same))
    if options.kind == "brief":
        share_lessons(project, get_person(project))
    if options.kind == "ideas":
        print(describe_needs(value))
        print(describe_similar(value, get(project, "rivals", [])))
    if options.kind == "submission":
        print(describe_unproven_numbers(project, (get(project, "submission") or {}).get("text", ""), make_readme(project)))
    for step in (STEP_OF.get(options.kind), *(["answer"] if options.kind == "ideas" else [])):
        claim = read_rows(project).get(f"claim/{step}")
        if claim and claim["value"] and claim["person"] == ME:  # a teammate may have taken over while this laptop slept
            put(project, f"claim/{step}", "")  # the step is finished, so nobody has to wait for it
    if missing:
        print("Check these with the user, because the saved sources don't confirm them:\n- " + "\n- ".join(missing))
    share(project)


def make_readme(project):
    path = next((Path(project) / name for name in list_project_files(project) if name.as_posix().lower() == "readme.md"), None)
    return path.read_text(encoding="utf-8", errors="replace") if path else ""


def describe_similar(ideas, rivals):
    from allnighter.competitors import find_similar, mark_as_data

    lines = []
    for idea in ideas:
        similar = find_similar(idea, rivals)
        lines += [f"{idea['name']}: {len(similar) or 'no'} rivals sound similar.", *(f"- {rival['name']}: {rival['description'][:120]}" for rival in similar[:3])]
    return mark_as_data("\n".join(lines)) + "\nRead the closest ones. If one already does this well, change the idea or say what it can't do."


def describe_unproven_numbers(project, *texts):
    from allnighter.evidence import find_unproven_numbers

    numbers = find_unproven_numbers(project, *texts)
    return "No proof on record shows these numbers. Take them out, or record proof for them: " + "; ".join(numbers) if numbers else ""


def run_explore(project, options):
    from allnighter.explore import describe_longlist, explore

    if explore(project, list_agents(project)) is not None:
        print(describe_longlist(read_board(project)))
    share(project)


def run_about(project, options):
    put(project, f"about/{get_person(project)}", options.text)
    print("Saved. The search for ideas starts with it.")
    share(project)


def run_adopt(project, options):
    print(hand_over(project, options.text, get_person(project)))
    share(project)


def run_fresh(project, options):
    print(leave_hackathon(project))
    share(project)


def run_credits(project, options):
    from allnighter.credits import add_api, run_saved

    if options.action == "add":
        add_api(project, options.tool, options.url, options.variable, options.limit)
        print(f"Saved. Now start the project like this: allnighter credits run -- <command>. Its library must read the API's address from {options.variable}.")
    elif options.action == "run":
        if not options.command:
            raise ValueError("Say what to run, after two dashes: allnighter credits run -- npm run dev")
        code, said = run_saved(project, options.command, options.fresh)
        print(said)
        share(project)
        return code
    else:
        print(describe_credits(project, read_board(project)) or 'No sponsor gives credits here, and no paid API is added. Add one with: allnighter credits add "<tool>" --url <address> --variable <name> --limit <calls>')
    share(project)


def run_council(project, options):
    from allnighter.council import ask_council, describe_council

    print(describe_council(ask_council(project, list_agents(project))))
    share(project)


def run_choose(project, options):
    print(choose_idea(project, options.name, get_person(project), options.change))
    share(project)


def run_scan(project, options):
    from allnighter.competitors import describe_scan, fetch_cards, mark_as_data
    from allnighter.evidence_plan import save_rival_proof
    from allnighter.find_rivals import describe_coverage, keep_clues, scan, show_similar, sort_out, try_clues

    if options.tries:
        print(mark_as_data(try_clues(project, options.tries)))
        print("Nothing was saved. Keep what finds entries: allnighter scan --clue \"...\"")
        return
    if options.words:
        print(mark_as_data(show_similar(project, options.words)))
        print("Nothing was saved. Read those that sound close to our ideas: gh repo view <owner/name>. Then keep what really does something similar: allnighter scan --keep <owner/name> <owner/name>")
        return
    if options.keep or options.drop:
        print(sort_out(project, options.keep or [], options.drop or []))
        share(project)
        return
    if options.clues:
        keep_clues(project, options.clues)
    rivals = scan(project, options.places or [])
    for place, problem in get(project, "scanned")["problems"].items():
        print(f"  Not read: {place} {problem}")
    cards = fetch_cards(project, rivals)
    save_rival_proof(project, cards)
    print(describe_scan(rivals, cards, describe_coverage(rivals, get(project, "scanned"))))
    if doubtful := [f"- {rival['name']}: {rival['description'][:120]}" for rival in rivals if rival["sure"] == "likely"][:30]:
        print("Python isn't sure that these take part, so read them and decide:\n" + mark_as_data("\n".join(doubtful)))
    share(project)


def run_learn(project, options):
    add_lesson(project, get_person(project), options.text)
    print("Saved for your next hackathons, and for this team.")
    share(project)


def run_models(project, options):
    from allnighter.models import describe_choices, read_choices, save_choice

    if not options.agent:
        print(describe_choices())
        return
    if not (options.default or options.model or options.effort):
        raise ValueError("Say what to use: --model <name>, --effort <level>, or --default.")
    chosen = {} if options.default else {**read_choices().get(options.agent, {}).get(options.kind, {}), **{name: value for name, value in (("model", options.model), ("effort", options.effort)) if value}}
    print(save_choice(options.agent, options.kind, **chosen))


def run_solo(project, options):
    if options.off:
        print(play_together(project))
        return
    agents = leave_out(list_installed_agents())
    if not agents:
        raise ValueError("Install Claude Code, Codex or Antigravity first.")
    print(play_solo(project, options.agent or agents[0]))


def run_eyes(project, options):
    from allnighter.fresh_eyes import describe_eyes, look_with_fresh_eyes
    from allnighter.judge import sort_judges

    agents = [options.agent] if options.agent else sort_judges(project, list_agents(project))
    if not agents:
        raise ValueError("Install Claude Code, Codex or Antigravity first. One of them looks at the pictures.")
    print(describe_eyes(*look_with_fresh_eyes(project, agents[0], options.what or "")))
    share(project)


def run_leaders(project, options):
    from allnighter.first_look import describe_strongest, look_at_all
    from allnighter.judge import sort_judges

    print(describe_strongest(project, look_at_all(project, sort_judges(project, list_agents(project)))))
    share(project)


def run_rank(project, options):
    from allnighter.hosting import is_agent
    from allnighter.judge import describe_ranking, rank, sort_judges
    from allnighter.lead import check_result

    judges = options.judge or sort_judges(project, list_agents(project))
    if not judges:
        raise ValueError("Install Claude Code, Codex or Antigravity first. They are the judges.")
    found = describe_ranking(rank(project, judges, options.rivals), rows=options.rows)
    print(found)
    if not is_agent():
        check_result(project, "rank", found)
    share(project)


def run_check(project, options):
    from allnighter.checks import describe_checks, run_checks

    if options.final:
        from allnighter.final_check import describe_final, run_final_check

        result = run_final_check(project)
        print(describe_final(result))
        share(project)
        return 1 if result["problems"] else 0
    result = run_checks(project)
    print(describe_checks(result))
    from allnighter.hosting import is_agent, update_online

    if not is_agent() and (said := update_online(project, get_person(project))):  # an agent's own step must not wait for a host
        print(said)
    share(project)
    return 1 if result["problems"] else 0


def run_browse(project, options):
    from allnighter.browse import browse

    text = sys.stdin.read() if options.file == "-" else Path(options.file).read_text(encoding="utf-8-sig")
    try:
        steps = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"This isn't valid JSON: {error}")
    print(browse(project, steps, options.url, options.phone))


def run_repo(project, options):
    from allnighter.people import save_usual_team
    from allnighter.repository import set_name

    if options.team is not None:
        save_usual_team(options.team)
    print(set_name(project, options.name))
    share(project)


def run_done(project, options):
    need_no_message(project)
    if run_git(project, "status", "--porcelain") and get(project, "asked_to_commit") != options.task:  # only once, because the changes can be somebody else's
        put(project, "asked_to_commit", options.task)
        raise ValueError("The task isn't done yet, because some changes aren't committed. Commit those that belong to it, then run the same command again. If none of them does, just run it again.")
    task = read_tasks(read_board(project)).get(options.task) or {}
    problem = find_problem(project, DONE_TESTS) if task.get("status") == "open" and task["kind"] in ("feature", "design", "fix") else ""
    if problem and get(project, "asked_to_repair") != options.task:  # only once, because what fails can be older than this task
        put(project, "asked_to_repair", options.task)
        raise ValueError(f"The task isn't done yet, because this fails: {describe_problem(problem)} Teammates get your commit, so repair it first. Then run the same command again. If it failed before your work already, just run it again.")
    finish_task(project, options.task, options.result, get_person(project), options.unsure)
    if problem:
        put(project, "repairing", time.time())  # the next step is a check, and not the next feature
    print(f"Task {options.task} is done." + (" But the tests still fail, so the next step repairs that." if problem else ""))
    if run_git(project, "status", "--porcelain"):
        print("Some changes aren't committed yet. Commit them, so that your teammates can get this work." + ("" if get(project, "no_push") else " Then run: allnighter push"))
    if said := push_work(project, get_person(project)):
        print(said)
    share(project)


def run_push(project, options):
    if options.on or options.off:
        put(project, "no_push", True if options.off else None)
        print("Finished work goes to GitHub by itself now." if options.on else "Nothing is pushed any more. Your commits stay on this laptop until you push them.")
    elif get(project, "no_push"):
        raise ValueError("Pushing by itself is off in this project, so the user pushes. Only they decide that. To turn it on: allnighter push --on")
    else:
        print(push_work(project, get_person(project), options.late) or "Everything is on GitHub already, or this branch has no repository there.")
    share(project)


def run_share_out(project, options):
    from allnighter.plan_page import split_tasks

    print(split_tasks(project, again=True))
    share(project)


def run_task(project, options):
    print(edit_task(project, options.task, options.drop, options.next, title=options.title, done_when=options.done_when, kind=options.kind, notes=options.notes, person=options.person, criterion=options.criterion, ready=options.ready, settles=[kind.strip() for kind in options.settles.split(",") if kind.strip()], by_hand=options.by_hand, brief=options.brief and one_line(options.brief, 800), after=[name.strip() for name in options.after.split(",") if name.strip()]))
    share(project)


def run_features_until(project, options):
    set_features_until(project, options.hours)
    print("Saved. New features are built up to the deadline. The video and the form still get their time." if not options.hours else f"Saved. New features stop {options.hours:g} hours before the deadline.")
    share(project)


def run_paper(project, options):
    from allnighter.paper import save_paper

    print(save_paper(project, options.what, options.file, get_person(project)))
    share(project)


def run_early(project, options):
    put(project, "early_allowed", None if options.undo else True)
    print("Nobody writes code before the start." if options.undo else "Saved. The agents build now, although the hackathon hasn't begun.")
    share(project)


def run_online(project, options):
    from allnighter.final_check import save_online

    print(save_online(project, options.link))
    share(project)


def run_host(project, options):
    from allnighter.hosting import describe_hosting, is_agent, put_online

    is_first = not (get(project, "hosting") or {}).get("commit") and (get(project, "may_publish") or {}).get("by") != get_person(project)
    if is_first and (is_agent() or not options.yes):
        plan = describe_hosting(project)
        keys = f" These settings from .env are copied to your account there: {', '.join(plan['keys'])}." if plan["keys"] else ""
        asks = "Only a person allows this, and once is enough. Tell the user: press \"Yes, always\" on the page Now." if is_agent() else "If you want that: allnighter host --yes"
        print(f"The project would go to {plan['name']}, and then everybody on the internet can open it.{keys} {asks}")
        return
    keys = [] if is_agent() else options.keys.split(",") if options.keys is not None else describe_hosting(project)["keys"]
    print(put_online(project, get_person(project), list(filter(None, keys)), can_ask=not is_agent()))
    share(project)


def run_submitted(project, options):
    from allnighter.final_check import save_submitted

    print(save_submitted(project, get_person(project), options.link, options.undo))
    share(project)


def run_show(project, options):
    board = read_board(project)
    parts = {key: value for key, value in board.items() if key == options.part or key.startswith(options.part + "/")}
    if not parts:
        raise ValueError(f"The plan has no {options.part}. It has: {', '.join(sorted({key.partition('/')[0] for key in board}))}")
    print(json.dumps(parts.get(options.part, parts), ensure_ascii=False, indent=1))


def run_how(project, options):
    """How a step is done, for an agent that answers a person. Nothing is claimed."""
    print((STEPS / f"{options.step}.md").read_text(encoding="utf-8").strip())


def run_talk(project, options):
    from allnighter.talk import answer, make_talk_text, say

    if options.show:
        print(make_talk_text(project, options.show, options.short))
        return
    print(answer(project, options.answer or say(project, options.text, "", options.agent), options.busy))
    share(project)


def run_later(project, options):
    from allnighter import later

    if options.watch:
        later.watch(project, options.watch, get_person(project))
        share(project)
    elif options.stop:
        later.stop_test(project, options.stop)
        print("It ends within a few seconds.")
    else:
        print(later.start(project, options.what, options.command, options.task))


def run_tell(project, options):
    from allnighter.talk import tell

    print(tell(project, options.text))


def run_now(project, options):
    from allnighter.now import say_now

    print(say_now(project).replace("**", ""))


def run_use(project, options):
    print(use_agents(project, leave_out(list_installed_agents()) if options.agents == ["all"] else options.agents))
    share(project)


def run_ask(project, options):
    from allnighter.questions import ask_person

    print(ask_person(project, options.text, options.meanwhile, options.options.split("|"), os.environ.get("ALLNIGHTER_AGENT", ""), get_person(project), options.task))
    share(project)


def run_note(project, options):
    add_note(project, options.text)
    if options.idea and ask_about_idea(project, options.text):
        print("The team finds it on its list too, as a question about the idea.")
    print("Saved. Every agent will hear this with its next message.")
    share(project)


def run_remember(project, options):
    from allnighter.memory import describe_memory, forget, remember

    if options.forget:
        forget(project, options.forget)
        print("Forgotten.")
    elif options.kind:
        print(remember(project, options.kind, options.text, options.replaces))
    else:
        print(describe_memory(read_board(project), with_ids=True) or "Nothing was written down yet.")
    share(project)


def run_recall(project, options):
    from allnighter.memory import recall

    print(recall(project, " ".join(options.words)))


def run_lead(project, options):
    from allnighter.lead import ask_lead

    print(ask_lead(project, options.question, os.environ.get("ALLNIGHTER_AGENT", "")))
    share(project)


def run_redo(project, options):
    from allnighter.lead import send_back

    print(send_back(project, options.step, options.why))
    share(project)


def run_answer(project, options):
    if not options.rule:
        print(list_unanswered(project))
        return
    answer_rule(project, options.rule, options.answer)
    print("Saved. A person of the team confirms it on the page Submit.")
    share(project)


def run_status(project, options):
    from allnighter.sources import has_sources

    fetch_if_old(project)
    board = read_board(project)
    if "brief" not in board and has_sources(project):
        print("The hackathon's pages are saved. Next, tell an agent: do the next hackathon step")
        return
    print(describe_status(board, get_code_version(project)))


def run_evidence(project, options):
    from allnighter import evidence

    if options.action in ("measure", "run") and not options.command:
        raise ValueError("Say what to run, after two dashes: -- python agent.py")
    if options.action == "plan":
        from allnighter.evidence_plan import describe_proof_plan, plan_proof
        from allnighter.explore import ask_any
        from allnighter.judge import sort_judges

        agents = sort_judges(project, list_agents(project))
        if not agents:
            raise ValueError("Install Claude Code, Codex or Antigravity first. One of them suggests the proof.")
        text = Path(options.file).read_text(encoding="utf-8-sig") if options.file else ""
        ask_any(agents[:1] if text else agents, lambda agent: plan_proof(project, agent, text))
        put(project, "claim/evidence", "")  # the step is finished, so nobody has to wait for it
        print(describe_proof_plan(project))
    elif options.action == "add":
        evidence_id, _, how = evidence.add(project, options.claim, options.proof, options.task)
        print(f"{evidence_id}: {evidence.describe_state(get(project, f'evidence/{evidence_id}'))}, {how}")
    elif options.action == "measure":
        evidence_id, how = evidence.measure(project, options.claim, options.command, options.task)
        print(f"{evidence_id}: MEASURED by our own program, {how}\nCommit the new report in the folder evidence, so that judges can open it.")
    elif options.action == "stop":
        evidence.stop_run(project, options.id)
        print("It ends within a few seconds, and what happened so far is saved.")
    elif options.action == "confirm" and (os.environ.get("ALLNIGHTER_AGENT") or os.environ.get("CLAUDECODE")):
        raise ValueError("Only a person confirms a proof, after they have read it, and never an agent. Tell the user: they do it on the page Proof.")
    elif options.action == "confirm":
        evidence.confirm(project, options.id, get_person(project))
        print("Confirmed.")
    elif options.action == "run":
        if options.background:
            arguments = [options.claim, "--hours", str(options.hours), "--every", str(options.every), "--task", options.task, "--", *options.command]
            print(evidence.start_in_background(project, arguments))
        else:
            evidence_id, result = evidence.run_long(project, options.claim, options.command, options.hours, options.every, options.task)
            print(f"{evidence_id}: {result}")
    else:
        print(evidence.describe_evidence(project))
    share(project)


def run_look(project, options):
    from allnighter.look import start_look

    print(start_look(project, options.different))


def run_video(project, options):
    from allnighter.video import make_preview, make_video
    from allnighter.voices import list_voices

    if options.voices:
        print(list_voices())
        return
    path = Path(options.story) if options.story else project / ".allnighter" / "video" / "story.json"
    if not path.is_file():
        raise ValueError(f"There is no story at {path} yet. An agent writes it as the step 'video': let one do the next step.")
    try:
        story = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ValueError(f"The story isn't valid JSON: {error}")
    if options.preview:
        picture, hints = make_preview(project, story)
        print("\n".join([f"{picture}  Look at this picture.", *hints]))
        return
    file, seconds = make_video(project, story, options.silent)
    print(f"{file}  {seconds:.0f} seconds\nLook at overview.png next to it, then watch the video with sound.")
    if unsaid := get(project, "video")["unsaid"]:
        print("The video never mentions: " + ", ".join(unsaid))
    share(project)


def run_autopilot(project, options):
    from allnighter import pilot
    from allnighter.hosting import is_agent

    if options.state == "on":
        before = pilot.read_pilot(project)
        limit = before["tokens"] if is_agent() or not options.tokens else options.tokens  # an agent can't raise what a person allowed
        print(pilot.turn_on(project, "mine" if options.mine else "win" if options.improve else "plan", limit, before["decides"]))
        print("It works while Allnighter's app is open with this project: in a terminal, that is allnighter open.")
    elif options.state == "off":
        print(pilot.turn_off(project))
    else:
        now = pilot.read_pilot(project)
        print(f"Autopilot is {'on: ' + pilot.SCOPES[now['scope']] if now['on'] else 'off'}. Today: {count_today(project):,} of {now['tokens']:,} new tokens.")


def run_pace(project, options):
    if options.pace:
        put(project, "pace", check_pace(options.pace))
        share(project)
    print(f"{get_pace(read_board(project))['name']}: {get_pace(read_board(project))['text']}")


def run_loop(project, options):
    from allnighter.autopilot import run, stop_running

    if options.stop:
        if options.first:
            stop_goal(project)
            share(project)
        print(stop_running(project))
        return
    agents = options.agents.split(",") if options.agents else list_agents(project)
    unknown = [agent for agent in agents if agent not in AGENTS]
    if unknown or not agents:
        raise ValueError(f"Choose from: {', '.join(AGENTS)}")
    introduce(project)
    goal = start_goal(project, get_person(project)) if options.first else 0
    if options.plan:
        ask_for_plan(project)
        options.rounds = 1
    if options.hunt:
        hunt_again(project)
        options.rounds = 1
    if options.task:
        os.environ["ALLNIGHTER_TASK"] = options.task  # also for the agent's own command "allnighter next"
    if options.test:
        ask_for_round(project)
        options.rounds = len(LOOKS)
    print(run(project, agents, get_person(project), options.rounds, options.hours or (HOURS if options.first else 3), options.max_tokens, goal, NOT_BLOCKING if options.build else (), options.auto, options.mine))
    if options.rounds > 1 and not options.auto and (waiting := list_waiting(read_board(project), get_code_version(project))):
        print("Only you can do this:\n" + "\n".join(f"- {one_line(item, 300)}" for item in waiting))
    share(project)


def run_research(project, options):
    from allnighter.judge import sort_judges

    person, agents = get_person(project), options.agents.split(",") if options.agents else sort_judges(project, list_agents(project))
    topic = options.topic or " ".join(options.command)  # the page writes it after two dashes, because a question can begin with one
    if options.add:
        add_finding(project, options.add, person)
        print("Saved. Your teammates and their agents see it now.")
    elif options.next:
        finding = scout(project, agents, read_team(project), person)
        print(describe_finding(finding) if finding else "Nothing needs research right now.")
    elif not topic:
        print(describe_findings(read_board(project)) or "Nothing new was found out. Look into something with: allnighter research \"<what you want to know>\"")
        return
    else:
        if not agents:
            raise ValueError("Install Claude Code or Antigravity first. One of them does the research.")
        print(describe_finding(research(project, agents, topic, person)))
    share(project)


def run_finding(project, options):
    print(decide(project, options.finding, options.verdict, options.why, get_person(project)))
    share(project)


def run_name(project, options):
    from allnighter.naming import vote

    print(vote(project, get_person(project), options.name))
    share(project)


def run_new(options):
    from allnighter.cli import connect_agents
    from allnighter.starter import create

    folder = create(options.name)
    connect_agents(folder)
    print(f"\nNext: cd {options.name}, copy .env.example to .env.local, and add your Supabase keys.")
    print("Check the hackathon's rules on templates first, and name this one in your submission.")
    return 0


def add_commands(commands, get_project):
    """Add every command of this file. get_project finds the project that we are in."""
    def add(name, run, text):
        command = commands.add_parser(name, help=text)

        def run_here(options):
            project = get_project()
            try:
                return run(project, options) or 0
            finally:
                book_spent(project, get_person(project))

        command.set_defaults(run=run_here)
        return command

    new = commands.add_parser("new", help="start a web app with login, database and deployment ready")
    new.add_argument("name")
    new.set_defaults(run=run_new)

    following = add("next", run_next, "print the next hackathon step, for an agent")
    following.add_argument("agent", choices=AGENTS)
    following.add_argument("--take", action="store_true", help="take the step over from an agent that has stopped")
    following.add_argument("--skip", default="", metavar="STEPS", help="steps to leave out this time, such as evidence,rank")
    following.add_argument("--mine", action="store_true", help="only tasks with your name")
    skip = add("skip", run_skip, "go on without a step, for example if this hackathon needs no video")
    skip.add_argument("step", choices=SKIPPABLE)
    skip.add_argument("--undo", action="store_true", help="do this step after all")
    add("status", run_status, "see time, tasks, rank, evidence and token use")
    add("read", run_read, "read the hackathon's pages and files").add_argument("places", nargs="+", metavar="link-or-file")

    saving = add("save", run_save, "save a part of the plan, from a JSON file")
    saving.add_argument("kind", choices=SAVE_KINDS)
    saving.add_argument("file", help="the JSON file, or - to read it from the input")
    saving.add_argument("--same", action="store_true", help="it's the same hackathon, and only its name was corrected")
    add("about", run_about, "say what you know well, and who could try the project").add_argument("text")
    add("adopt", run_adopt, "take over an idea or a project that you began without Allnighter").add_argument("text", nargs="?", default="", help="your idea, in your own words")
    add("fresh", run_fresh, "put this hackathon's plan away, so that another one starts with an empty context")
    add("explore", run_explore, "read the rivals' projects, and let every agent look for ideas")

    credits = add("credits", run_credits, "pay for each answer of a sponsor's API only once")
    actions = credits.add_subparsers(dest="action", metavar="action")
    actions.add_parser("show", help="see what was used, and the rules")
    api = actions.add_parser("add", help="answer equal questions to this API from saved copies")
    api.add_argument("tool", help="its name as in the brief, such as \"Gemini API\"")
    api.add_argument("--url", required=True, help="the API's address, such as https://api.openai.com/v1")
    api.add_argument("--variable", required=True, help="the environment variable from which its library reads that address, such as OPENAI_BASE_URL")
    api.add_argument("--limit", type=int, required=True, help="how many calls the credits pay for")
    saved = actions.add_parser("run", help="start a command whose calls are saved and counted. Write it after two dashes: -- npm run dev")
    saved.add_argument("--fresh", action="store_true", help="ask the API again, also when an answer is saved")

    researching = add("research", run_research, "let an agent look into something on the web, for the whole team")
    researching.add_argument("topic", nargs="?", default="", help="what you want to know. Without it, you see what nobody has decided about yet")
    researching.add_argument("--add", metavar="TEXT", default="", help="save something that you know or found out yourself")
    researching.add_argument("--agents", default="", help="who may do it, such as claude,antigravity")
    researching.add_argument("--next", action="store_true", help="look into what helps most right now (the way to first place uses this)")
    deciding = add("finding", run_finding, "say what becomes of something that the team found out")
    deciding.add_argument("finding", metavar="ID")
    deciding.add_argument("verdict", choices=VERDICTS)
    deciding.add_argument("why", help="in one sentence")
    add("name", run_name, "say yes to a name for the product. It counts when everybody says yes to the same one").add_argument("name")

    add("council", run_council, "let every agent on this laptop attack the proposed ideas")
    choose = add("choose", run_choose, "build this one of the proposed ideas")
    choose.add_argument("name")
    choose.add_argument("--change", action="store_true", help="give up the idea that you are building now")
    scanning = add("scan", run_scan, "find everybody who takes part in this hackathon")
    scanning.add_argument("words", nargs="*", help="show projects that sound like an idea, each search in quotes. Nothing is saved")
    scanning.add_argument("--from", dest="places", action="append", metavar="LIST", help="a gallery's link, a saved page, a file with one entry in each line, or a GitHub project such as owner/name")
    scanning.add_argument("--try", dest="tries", nargs="+", metavar="CLUE", help='see what a search would bring, such as "acme-sdk" or "acme + vercel"')
    scanning.add_argument("--clue", dest="clues", nargs="+", metavar="CLUE", help="let this and every later scan use these searches too")
    scanning.add_argument("--keep", nargs="+", metavar="OWNER/NAME", help="these do something similar to our idea. You have read them")
    scanning.add_argument("--drop", nargs="+", metavar="OWNER/NAME", help="these are no rivals. You have read them, and no later scan brings them back")
    talking = add("talk", run_talk, "say something to an agent, at any step: a question, a wish or a change")
    talking.add_argument("text", nargs="?", default="")
    talking.add_argument("--short", action="store_true", help="only what is new, for an agent that knows the rest")
    talking.add_argument("--agent", choices=AGENTS, default="")
    talking.add_argument("--show", metavar="ID", help="what the agent reads (the agent itself uses this)")
    talking.add_argument("--answer", metavar="ID", help="let an agent answer this message (the page uses this)")
    talking.add_argument("--busy", action="store_true", help="something else runs, so the agent changes only the plan")
    add("tell", run_tell, "say something to the agent that works right now").add_argument("text")
    waiting = add("later", run_later, "run a long test in the background, and go on building. Write it after two dashes: -- python test.py")
    waiting.add_argument("what", nargs="?", default="", help="what it shows when it passes")
    waiting.add_argument("--task", default="", help="the task that it belongs to")
    waiting.add_argument("--stop", metavar="ID", help="end it")
    waiting.add_argument("--watch", metavar="ID", help="wait for its end (Allnighter itself uses this)")
    changing = add("task", run_task, "add a task, or change one")
    changing.add_argument("task", metavar="ID", help='its ID, or "new"')
    changing.add_argument("--title")
    changing.add_argument("--done-when", help="what a person sees when it's done")
    changing.add_argument("--kind", choices=TASK_KINDS)
    changing.add_argument("--notes")
    changing.add_argument("--person", help="who of the team does it")
    changing.add_argument("--ready", help="what you prepared for a person: the text to copy, the link to open, or the steps")
    changing.add_argument("--criterion", help="which of the judges' criteria it brings points for")
    changing.add_argument("--settles", default="", help="which of the council's points it settles, such as pays,loses. Also for a task that is done")
    changing.add_argument("--by-hand", action="store_true", help="only a person can do it, so no agent takes it again. Say in --notes what they do")
    changing.add_argument("--brief", help="what the lead agent knows and whoever does it must know too")
    changing.add_argument("--after", default="", help="the IDs of tasks that must be finished first, with commas between them. none: it waits for nothing")
    changing.add_argument("--next", action="store_true", help="before the other tasks")
    changing.add_argument("--drop", action="store_true", help="take it off the plan")
    add("features-until", run_features_until, "choose when new features stop").add_argument("hours", type=float, help="this many hours before the deadline. 0: build them up to the end")
    paper = add("paper", run_paper, "check and keep a file that the rules want, such as slides")
    paper.add_argument("what", help="what the rules want, in their words")
    paper.add_argument("file", help="an HTML page to print, or a finished file")
    add("early", run_early, "a person says that the rules allow code from before the start").add_argument("--undo", action="store_true")
    add("online", run_online, "save the link that judges open").add_argument("link")
    hosting = add("host", run_host, "put the project online, on GitHub Pages or Vercel")
    hosting.add_argument("--yes", action="store_true", help="yes, everybody may open it")
    hosting.add_argument("--keys", help="copy only these settings from .env, with commas between them")
    handing_in = add("submitted", run_submitted, "say that you handed in the entry on the hackathon's own page")
    handing_in.add_argument("link", nargs="?", default="", help="the entry's own page, if it has one")
    handing_in.add_argument("--undo", action="store_true")
    add("show", run_show, "print a part of the plan, such as idea or brief").add_argument("part")
    add("how", run_how, "print how a step is done").add_argument("step", choices=sorted(path.stem for path in STEPS.glob("*.md")))
    asking = add("ask", run_ask, "ask a person something, and go on meanwhile")
    asking.add_argument("text", help="one question, in plain words")
    asking.add_argument("--meanwhile", default="", help="what you go on with until somebody answers")
    asking.add_argument("--options", default="", help='up to 4 answers to choose from, such as "Schools|Hospitals"')
    asking.add_argument("--task", default="", help="the task that it is about")
    remembering = add("remember", run_remember, "what every agent must know. Without words, show it all")
    remembering.add_argument("kind", nargs="?", choices=("direction", "wants", "tried", "doubt"))
    remembering.add_argument("text", nargs="?", default="")
    remembering.add_argument("--replaces", default="", metavar="ID", help="the point that this one makes outdated")
    remembering.add_argument("--forget", default="", metavar="ID")
    add("recall", run_recall, "search everything that was said, decided, found and done").add_argument("words", nargs="*")
    add("lead", run_lead, "ask the lead agent, which knows what was said, decided and tried").add_argument("question")
    redoing = add("redo", run_redo, "the lead agent sends a step back, and says why")
    redoing.add_argument("step", choices=("hunt", "rank", "test"))
    redoing.add_argument("why")
    note = add("note", run_note, "tell every teammate's agents about a decision")
    note.add_argument("text")
    note.add_argument("--idea", action="store_true", help="it says that the idea itself is wrong, so a person must decide")
    answer = add("answer", run_answer, "say how the project meets one of the organisers' rules. Without an ID, list the rules without an answer")
    answer.add_argument("rule", nargs="?", metavar="ID")
    answer.add_argument("answer", nargs="?", default="", help="a link with https://, a file, or a short true answer")
    done = add("done", run_done, "finish a task")
    done.add_argument("task")
    done.add_argument("result", help="what works now, and how you checked it")
    done.add_argument("--unsure", default="", help="what you couldn't check, or doubt. The lead agent looks at it")
    checking = add("check", run_check, "build, test, try the demo and look for secrets")
    browsing = add("browse", run_browse, "use the project in a real browser, and see what it says")
    browsing.add_argument("file", help="the steps as JSON, or - to read them from the input")
    browsing.add_argument("--url", default="", help="where the project runs, if it isn't the address of the saved demo")
    browsing.add_argument("--phone", action="store_true", help="on a small screen")
    naming = add("repo", run_repo, "put the project on GitHub under this name with your usual team in it, or give its repository another name")
    naming.add_argument("name")
    naming.add_argument("--team", metavar="NAMES", help='your usual team from now on, such as "asha, ravi". Empty means nobody')
    checking.add_argument("--final", action="store_true", help="look as a judge would: the public repository, every link and a fresh copy")

    add("leaders", run_leaders, "a first look at everybody who goes for the same prize, and the strongest of them")
    ranking = add("rank", run_rank, "score our project against the rivals")
    ranking.add_argument("--judge", action="append", choices=AGENTS, help="which agent judges; repeat it for several. All of yours by default")
    ranking.add_argument("--rivals", type=int, default=0, help="how many rivals to score that have no score yet, 30 the first time; each new one costs about 1,500 tokens for each judge, once")
    ranking.add_argument("--rows", type=int, default=10, help="how many lines of the table to show")

    evidence = add("evidence", run_evidence, "collect proof that Python checks")
    actions = evidence.add_subparsers(dest="action", required=True, metavar="action")
    planning = actions.add_parser("plan", help="choose the best proof for this project, and turn it into tasks")
    planning.add_argument("file", nargs="?", help="suggestions that an agent wrote down; without it, one agent is asked for some")
    adding = actions.add_parser("add", help="a merged pull request, a page or a file")
    adding.add_argument("claim")
    adding.add_argument("proof")
    measuring = actions.add_parser("measure", help="run a benchmark once. Write it after two dashes: -- python benchmark.py")
    measuring.add_argument("claim", help="every number in it must stand in the program's output")
    running = actions.add_parser("run", help="keep a command running for hours. Write it after two dashes: -- python agent.py")
    running.add_argument("claim")
    running.add_argument("--background", action="store_true", help="go on without this terminal")
    for action in (adding, measuring, running):
        action.add_argument("--task", default="", help="the task that this proof finishes")
    actions.add_parser("stop", help="end a run on this laptop, and save what happened").add_argument("id")
    running.add_argument("--hours", type=float, default=6)
    running.add_argument("--every", type=float, default=0, metavar="SECONDS", help="run it again and again instead")
    actions.add_parser("list", help="see all evidence")
    actions.add_parser("confirm", help="a person has read this file or page, and it shows the claim").add_argument("id")

    look = add("look", run_look, "start a design for the video that matches the project")
    look.add_argument("--different", action="store_true", help="a completely different style instead, from random directions")
    video = add("video", run_video, "make the video from a story")
    video.add_argument("--preview", action="store_true", help="only one picture of each scene, to design quickly")
    video.add_argument("story", nargs="?")
    video.add_argument("--voices", action="store_true", help="list the voices")
    video.add_argument("--silent", action="store_true", help="captions only, without the voice service")

    solo = add("solo", run_solo, "play alone, with one of your agents")
    solo.add_argument("agent", nargs="?", choices=tuple(AGENTS))
    solo.add_argument("--off", action="store_true", help="let all of your agents work again, for example with a team")
    add("share-out", run_share_out, "give everybody in the team the same number of open tasks. What somebody does right now stays with them")
    add("now", run_now, "who works on what right now, what comes next, and what you must do")
    use = add("use", run_use, "choose which of your agents work in this project")
    use.add_argument("agents", nargs="+", choices=(*AGENTS, "all"), metavar="AGENT", help=f"{', '.join(AGENTS)}, or all")
    models = add("models", run_models, "choose the model and the effort of each agent, on this laptop")
    models.add_argument("agent", nargs="?", choices=tuple(AGENTS))
    models.add_argument("kind", nargs="?", choices=(*KINDS, *MODEL_STEPS), default="work", metavar="WHAT", help=f"think: deciding and testing. work: all other steps. quick: summaries. Or one step: {', '.join(MODEL_STEPS)}")
    models.add_argument("--model", help="a name that the agent knows, such as opus")
    models.add_argument("--effort", help="low, medium, high, xhigh or max")
    models.add_argument("--default", action="store_true", help="go back to Allnighter's choice")
    push = add("push", run_push, "put your commits on GitHub, after a search for keys")
    push.add_argument("--on", action="store_true", help="push finished work by itself, which is the default")
    push.add_argument("--off", action="store_true", help="never push by itself in this project")
    push.add_argument("--late", action="store_true", help="also after the deadline. Only a person decides that, because it can disqualify a project")
    add("learn", run_learn, "remember something for your next hackathons").add_argument("text")

    eyes = add("eyes", run_eyes, "a stranger looks at the product's pictures, or at the video")
    eyes.add_argument("what", nargs="?", choices=("app", "video"))
    eyes.add_argument("--agent", choices=tuple(AGENTS))

    auto = add("autopilot", run_autopilot, "let the agents work by themselves from now on, also after a restart")
    auto.add_argument("state", nargs="?", choices=("on", "off", "status"), default="status")
    auto.add_argument("--mine", action="store_true", help="only tasks with your name")
    auto.add_argument("--improve", action="store_true", help="the whole plan, and then go on until we lead")
    auto.add_argument("--tokens", type=int, default=0, help="new tokens a day at most")
    add("pace", run_pace, "choose how careful the team's agents are with tokens").add_argument("pace", nargs="?", choices=tuple(PACES))

    loop = add("run", run_loop, "let the agents do the next steps by themselves")
    loop.add_argument("--rounds", type=int, default=500, help="stop after this many steps; the hours and tokens usually end it first")
    loop.add_argument("--stop", action="store_true", help="end the run in this folder, also one whose window is closed")
    loop.add_argument("--first", action="store_true", help="go for first place with the whole team: research, build, test and compare until we lead. With --stop, end it for everybody")
    loop.add_argument("--plan", action="store_true", help="make the plan better with what the team found out, and nothing else")
    loop.add_argument("--task", help="with --build: the ID of the task that comes first")
    loop.add_argument("--build", action="store_true", help="do the next task now, although a proof plan or a name is still missing")
    loop.add_argument("--hunt", action="store_true", help="let an agent look for more rivals now, and nothing else")
    loop.add_argument("--test", action="store_true", help="let agents try to break the project now, in three sessions")
    loop.add_argument("--auto", action="store_true", help="the switch Autopilot uses this: end as soon as there is nothing to do")
    loop.add_argument("--mine", action="store_true", help="only tasks with your name")
    loop.add_argument("--hours", type=float, help="3, or 6 with --first")
    loop.add_argument("--agents", help="for example claude,codex; all installed ones by default")
    loop.add_argument("--max-tokens", type=int, default=3_000_000, help="stop after this many new tokens")
