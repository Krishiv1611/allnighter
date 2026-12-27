"""The commands of the hackathon: read, scan, save, next, done, rank, check, evidence, video, run and more."""
import json
import sys
from pathlib import Path

from allnighter.agents import AGENTS
from allnighter.board import get, list_values, put, read_board
from allnighter.hackathon import (
    SAVE_KINDS, add_note, choose_idea, describe_status, describe_time, finish_task, get_phase, save, take_next,
)
from allnighter.team_notes import allnighter_command
from allnighter.team_sync import fetch_if_old, read_team, start_saving

STEPS = Path(__file__).parent / "steps"


def get_person(project):
    team = read_team(project)
    return team["me"] if team else "me"


def share(project):
    """Send the board to the team now, without waiting for it."""
    if read_team(project):
        start_saving(project, now=True)


def list_installed_agents():
    from allnighter.cli import is_installed

    return [agent for agent in AGENTS if is_installed(agent)]


# ---------- What each step needs to know ----------

def to_text(value):
    return json.dumps(value, ensure_ascii=False)


def pick(value, *names):
    return {name: value[name] for name in names if value and value.get(name)}


def describe_research(project, board):
    if "rivals" not in board:
        return "No scan yet. Don't open the rivals one by one. `allnighter scan` prints the closest ones."
    return f"{len(board['rivals'])} rivals are saved. Missing: {'winners' if 'winners' not in board else 'nothing'}."


def describe_idea(project, board):
    rivals = [f"{rival['name']}: {rival['description'][:100]}" for rival in board["rivals"][:25] if rival["description"]]
    return "\n".join([
        "The team says about itself: " + to_text(list_values(board, "about") or "nothing yet"),
        "Brief: " + to_text(pick(board["brief"], "criteria", "must", "tracks", "sponsor_tools", "frontend", "old_code")),
        "Winners taught: " + to_text(pick(board["winners"], "lessons", "crowded", "open")),
        "Closest rivals:", *rivals,
    ])


def describe_plan(project, board):
    people = {name: value["agents"] for name, value in list_values(board, "person").items()}
    return "\n".join([
        "Idea: " + to_text(board["idea"]),
        "Requirements: " + to_text(board["brief"]["must"]),
        "People and the agents they have: " + to_text(people),
    ])


def describe_problems(project, board):
    return "\n".join(f"- {problem}" for problem in board["check"]["problems"])


def describe_improve(project, board):
    from allnighter.judge import describe_ranking

    return describe_ranking(board["ranking"])


def describe_proof(project, board):
    from allnighter.evidence import describe_evidence

    planned = to_text((board.get("idea") or {}).get("evidence", []))
    return f"Planned with the idea: {planned}\n{describe_evidence(project)}"


def describe_video(project, board):
    brief, idea = board["brief"], board.get("idea") or {}
    return "\n".join([
        f"At most {brief.get('video_seconds') or 180} seconds. Criteria: " + ", ".join(item["name"] for item in brief["criteria"]),
        "Idea: " + to_text(pick(idea, "name", "one_line", "user", "main_path", "features", "different")),
        "Sponsor's tools: " + to_text(brief.get("sponsor_tools", [])),
        "Saved demo: " + to_text(board.get("demo") or "none. Save one with: allnighter save demo <file>"),
        describe_proof(project, board),
    ])


def describe_submit(project, board):
    missing = (board.get("ranking") or {}).get("missing", [])
    return "\n".join([
        "Requirements: " + to_text(board["brief"]["must"]),
        "Criteria: " + to_text([pick(item, "name", "means") for item in board["brief"]["criteria"]]),
        "Our README misses, compared with strong rivals: " + (", ".join(missing) or "nothing"),
        describe_proof(project, board),
    ])


FACTS = {
    "research": describe_research, "idea": describe_idea, "plan": describe_plan, "fix": describe_problems,
    "improve": describe_improve, "evidence": describe_proof, "video": describe_video, "submit": describe_submit,
}


def make_step_text(project, agent):
    """Everything an agent needs for its next step, and nothing more."""
    person = get_person(project)
    step, task, owner = take_next(project, person, agent)
    board = read_board(project)
    if step == "over":
        return "The deadline has passed. Nothing is left to do."
    if step == "done":
        return "Everything is ready. The user should check the submission and submit it."
    if owner:
        return f"{owner} is doing the step '{step}' right now, and nothing else can start yet. Tell the user, and try again later."

    parts = []
    if "brief" in board:
        frozen = " Feature freeze: no new features." if get_phase(board["brief"]) == "finish" else ""
        parts.append(f"{board['brief']['name']}: {describe_time(board['brief'])}.{frozen}")
    parts.append((STEPS / f"{step}.md").read_text(encoding="utf-8").strip())
    if task:
        if task["kind"] == "design" or task["kind"] == "feature" and task.get("first") and board["brief"]["frontend"]:
            parts.append((STEPS / "design.md").read_text(encoding="utf-8").strip())
        if task["kind"] == "evidence":
            parts.append((STEPS / "evidence.md").read_text(encoding="utf-8").strip())
        idea = pick(board.get("idea"), "one_line", "user", "main_path")
        details = pick(task, "id", "title", "done_when", "kind", "files", "notes")
        parts.append(f"NOW\nIdea: {to_text(idea)}\nYour task: {to_text(details)}")
    elif step in FACTS:
        parts.append("NOW\n" + FACTS[step](project, board))
    text = "\n\n".join(parts)
    command = allnighter_command()
    return text if command == "allnighter" else f"{text}\n\nIf your terminal can't find allnighter, use {command}"


# ---------- The commands ----------

def run_next(project, options):
    fetch_if_old(project)
    person, agents = get_person(project), list_installed_agents()
    if get(project, f"person/{person}") != {"agents": agents}:
        put(project, f"person/{person}", {"agents": agents})
    print(make_step_text(project, options.agent))
    share(project)


def run_read(project, options):
    from allnighter.sources import read_sources

    print("Saved as text, without the lines that repeat:")
    if not read_sources(project, options.places):
        raise ValueError("Nothing could be read.")


def run_save(project, options):
    text = sys.stdin.read() if options.file == "-" else Path(options.file).read_text(encoding="utf-8-sig")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"This isn't valid JSON: {error}")
    missing = []
    if options.kind == "brief" and isinstance(value, dict) and value.get("criteria"):
        from allnighter.sources import find_missing_quotes

        missing = [quote or "(no quote given)" for quote in find_missing_quotes(project, value)]
        value["unconfirmed"] = missing
    print(save(project, options.kind, value))
    if options.kind == "brief":
        if missing:
            print("Check these with the user, because no saved source contains them:\n- " + "\n- ".join(missing))
    share(project)


def run_choose(project, options):
    print(choose_idea(project, options.name, get_person(project)))
    share(project)


def run_scan(project, options):
    from allnighter.competitors import describe_scan, fetch_cards, scan

    rivals = scan(project, options.words)
    print(describe_scan(rivals, fetch_cards(project, rivals)))
    share(project)


def run_rank(project, options):
    from allnighter.judge import choose_judge, describe_ranking, rank

    judges = options.judge or [choose_judge(project, list_installed_agents())]
    if judges == [None]:
        raise ValueError("Install Claude Code, Codex or Antigravity first. One of them is the judge.")
    print(describe_ranking(rank(project, judges, options.rivals), rows=options.rows))
    share(project)


def run_check(project, options):
    from allnighter.checks import describe_checks, run_checks

    result = run_checks(project)
    print(describe_checks(result))
    share(project)
    return 1 if result["problems"] else 0


def run_done(project, options):
    finish_task(project, options.task, options.result)
    print(f"Task {options.task} is done.")
    share(project)


def run_note(project, options):
    add_note(project, options.text)
    print("Saved. Every agent will hear this with its next message.")
    share(project)


def run_status(project, options):
    fetch_if_old(project)
    print(describe_status(read_board(project)))


def run_evidence(project, options):
    from allnighter import evidence

    if options.action == "add":
        evidence_id, verified, how = evidence.add(project, options.claim, options.proof)
        print(f"{evidence_id}: {'VERIFIED' if verified else 'NOT VERIFIED'}, {how}")
    elif options.action == "run":
        if not options.command:
            raise ValueError("Say what to run, after two dashes: -- python agent.py")
        evidence_id, result = evidence.run_long(project, options.claim, options.command, options.hours, options.every)
        print(f"{evidence_id}: {result}")
    else:
        print(evidence.describe_evidence(project))
    share(project)


def run_look(project, options):
    from allnighter.look import start_look

    print(start_look(project, options.different))


def run_video(project, options):
    from allnighter.video import make_preview, make_video

    path = Path(options.story) if options.story else project / ".allnighter" / "video" / "story.json"
    if not path.is_file():
        raise ValueError(f"There is no story at {path}. Run: allnighter next <agent>")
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
    share(project)


def run_loop(project, options):
    from allnighter.autopilot import run

    agents = options.agents.split(",") if options.agents else list_installed_agents()
    unknown = [agent for agent in agents if agent not in AGENTS]
    if unknown or not agents:
        raise ValueError(f"Choose from: {', '.join(AGENTS)}")
    print(run(project, agents, get_person(project), options.rounds, options.hours, options.max_tokens))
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
        command.set_defaults(run=lambda options: run(get_project(), options) or 0)
        return command

    new = commands.add_parser("new", help="start a web app with login, database and deployment ready")
    new.add_argument("name")
    new.set_defaults(run=run_new)

    add("next", run_next, "print the next hackathon step, for an agent").add_argument("agent", choices=AGENTS)
    add("status", run_status, "see time, tasks, rank, evidence and token use")
    add("read", run_read, "read the hackathon's pages and files").add_argument("places", nargs="+", metavar="link-or-file")

    saving = add("save", run_save, "save a part of the plan, from a JSON file")
    saving.add_argument("kind", choices=SAVE_KINDS)
    saving.add_argument("file", help="the JSON file, or - to read it from the input")

    add("choose", run_choose, "build this one of the proposed ideas").add_argument("name")
    add("scan", run_scan, "find rival projects on GitHub").add_argument("words", nargs="*", help="searches, each in quotes")
    note = add("note", run_note, "tell every teammate's agents about a decision")
    note.add_argument("text")
    done = add("done", run_done, "finish a task")
    done.add_argument("task")
    done.add_argument("result", help="what works now, and how you checked it")
    add("check", run_check, "build, test, try the demo and look for secrets")

    ranking = add("rank", run_rank, "score our project against the rivals")
    ranking.add_argument("--judge", action="append", choices=AGENTS, help="which agent judges; repeat it for several")
    ranking.add_argument("--rivals", type=int, default=30, help="how many rivals to score; each new one costs about 700 tokens, once")
    ranking.add_argument("--rows", type=int, default=10, help="how many lines of the table to show")

    evidence = add("evidence", run_evidence, "collect proof that Python checks")
    actions = evidence.add_subparsers(dest="action", required=True, metavar="action")
    adding = actions.add_parser("add", help="a merged pull request, a page or a file")
    adding.add_argument("claim")
    adding.add_argument("proof")
    running = actions.add_parser("run", help="keep a command running for hours. Write it after two dashes: -- python agent.py")
    running.add_argument("claim")
    running.add_argument("--hours", type=float, default=6)
    running.add_argument("--every", type=float, default=0, metavar="SECONDS", help="run it again and again instead")
    actions.add_parser("list", help="see all evidence")

    look = add("look", run_look, "start a design for the video that matches the project")
    look.add_argument("--different", action="store_true", help="a completely different style instead, from random directions")
    video = add("video", run_video, "make the video from a story")
    video.add_argument("--preview", action="store_true", help="only one picture of each scene, to design quickly")
    video.add_argument("story", nargs="?")
    video.add_argument("--silent", action="store_true", help="captions only, without the voice service")

    loop = add("run", run_loop, "let the agents do the next steps by themselves")
    loop.add_argument("--rounds", type=int, default=10)
    loop.add_argument("--hours", type=float, default=3)
    loop.add_argument("--agents", help="for example claude,codex; all installed ones by default")
    loop.add_argument("--max-tokens", type=int, default=1_000_000, help="stop after this many new tokens")
