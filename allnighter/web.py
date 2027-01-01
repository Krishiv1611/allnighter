"""`allnighter open`: the app. It shows the hackathon's plan (see plan_page.py) and what the agents did.

It runs only on this computer. The page asks for /api/project every few seconds.
"""
import socket
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn
from fastapi import Body, Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from allnighter.agents import AGENTS
from allnighter.briefing import describe_task
from allnighter.roles import read_roles
from allnighter.room_client import call_room, settings_path, share_handoff, sync_room
from allnighter.room_state import read_room
from allnighter.settings import get_test_commands, read_settings, set_role
from allnighter.shared_handoff import has_unshared_code
from allnighter.storage import read_events
from allnighter.tasks import OUR_PROMPT, find_tasks, get_task
from allnighter.board import get, put, read_board, say_active
from allnighter.code_version import get_code_version
from allnighter.final_check import watch_online
from allnighter.first_place import join_goal
from allnighter.hack_commands import get_person, introduce, list_agents, share
from allnighter.hackathon import find_waiting
from allnighter.jobs import Worker
from allnighter.laptops import share_key_names
from allnighter.naming import follow_repositories, settle
from allnighter.pilot import Pilot
from allnighter.plan_page import add_plan, try_to
from allnighter.reminders import alert, list_alerts, maybe_notify
from allnighter.rules_watch import look_if_old
from allnighter.shared_keys import receive_keys
from allnighter.team_sync import fetch_everything, has_unsaved_changes, read_state, read_team, start_saving
from allnighter.trouble import find_blockers

STATIC_FOLDER = Path(__file__).parent / "static"
ASK_FIRST = {"Cache-Control": "no-cache"}  # the browser asks each time if a file has changed. Without this it kept the old pages after an update
THIS_COMPUTER = "127.0.0.1"
MAX_TIMELINE = 200
MAX_TASKS = 20
SYNC_EVERY = 4  # seconds
TEAM_EVERY = 20  # seconds
VISIT_EVERY = 60 * 60  # seconds. The live project, as judges open it
NAME_EVERY = 5 * 60  # seconds. A teammate can give the repository another name
NEWS_EVERY = 20  # seconds between two looks for something that a person should hear at once
REMIND_EVERY = 5 * 60  # seconds. How often we look; a notification comes at most every two hours


# ---------- What the page shows ----------

def make_timeline(events):
    timeline = []
    for event in reversed(events[-MAX_TIMELINE:]):  # newest first
        if event["kind"] == "role":
            continue
        is_ours = event["kind"] == "prompt" and OUR_PROMPT.match(event["text"])
        timeline.append({
            "id": event["id"],
            "time": event["time"],
            "agent": AGENTS[event["agent"]]["name"],
            "kind": "joined" if is_ours else event["kind"],
            "text": event["text"],
            "output": event["output"],
            "passed": event["passed"],
        })
    return timeline


def describe_agents(project, events):
    """Show which agents have really connected, and each agent's role."""
    roles = read_settings(project)["roles"]
    last_heard = {event["agent"]: event["time"] for event in events if event["kind"] != "received"}
    return [
        {
            "id": agent, "name": details["name"],
            "role": roles.get(agent, "builder"),
            "here": agent in list_agents(project), "left_out": details.get("left_out", False),
            "last_heard": last_heard.get(agent),
        }
        for agent, details in AGENTS.items()
    ]


def describe_room(project):
    room = read_room(project)
    if room is None:
        return None
    room.pop("time")  # it changes every time, which would redraw the page for nothing
    room["unpushed"] = has_unshared_code(project)
    return room


def describe_team(project):
    team, state = read_team(project), read_state(project)
    if team is None:
        return None
    return {"repository": team["repository"], "last_saved": state["last_saved"], "problem": state["problem"]}


def describe_project(project, task_id=None):
    events = read_events(project)
    tasks = [
        {"id": task["id"], "goal": task["goal"][:200], "is_question": not task["has_work"]}
        for task in find_tasks(events)[:MAX_TASKS]
    ]
    answer = {
        "name": Path(project).name,
        "folder": str(project),
        "agents": describe_agents(project, events),
        "tasks": tasks,
        "task": None,
        "knows_tests": bool(get_test_commands(project)),
        "roles": [{"name": name, "can_edit": role["can_edit"]} for name, role in read_roles(project).items()],
        "room": describe_room(project),
        "team": describe_team(project),
    }
    if tasks:
        task = get_task(events, task_id)
        state = describe_task(project, task)
        answer["task"] = {
            "id": task["id"],
            "requests": state["requests"],
            "tests": state["tests"],
            "timeline": make_timeline(task["events"]),
            "handoff": state["text"],
        }
    return answer


# ---------- The server ----------

class FreshFiles(StaticFiles):
    def file_response(self, *given, **more):
        response = super().file_response(*given, **more)
        response.headers.update(ASK_FIRST)
        return response


def check_our_page(x_allnighter: str = Header(default="")):
    """Browsers don't let other websites add this header, so they can't press our buttons."""
    if x_allnighter != "1":
        raise HTTPException(403, "This request didn't come from the Allnighter page.")


def create_app(project, worker=None, pilot=None):
    app = FastAPI(title="Allnighter")
    worker = worker or Worker(project)
    # Refuse requests that reach us through another website's address.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[THIS_COMPUTER, "localhost"])
    app.mount("/static", FreshFiles(directory=STATIC_FOLDER), name="static")
    our_page_only = [Depends(check_our_page)]

    @app.get("/")
    def show_page():
        return FileResponse(STATIC_FOLDER / "index.html", headers=ASK_FIRST)

    @app.get("/api/project")
    def show_project(task: int | None = None):
        try:
            return describe_project(project, task)
        except ValueError as error:
            raise HTTPException(404, str(error))

    @app.post("/api/role", dependencies=our_page_only)
    def change_role(data: dict = Body()):
        if data.get("agent") not in AGENTS or data.get("role") not in read_roles(project):
            raise HTTPException(400, "There is no such agent or role.")
        set_role(project, data["agent"], data["role"])
        return {"saved": True}

    def do_in_room(action):
        try:
            answer = action()
            sync_room(project)  # show the change straight away
            return answer
        except ValueError as error:
            raise HTTPException(400, str(error))

    @app.post("/api/room/approve", dependencies=our_page_only)
    def approve(data: dict = Body()):
        return do_in_room(lambda: call_room(project, "POST", "/approve", data))

    @app.post("/api/room/remove", dependencies=our_page_only)
    def remove(data: dict = Body()):
        return do_in_room(lambda: call_room(project, "POST", "/remove", data))

    @app.post("/api/room/share", dependencies=our_page_only)
    def share(data: dict = Body()):
        return do_in_room(lambda: {"id": share_handoff(project, data.get("task"))})

    add_plan(app, project, worker, our_page_only, pilot or Pilot(project, worker))
    return app


def look_after(server):
    """Autopilot starts its agents from here, so it also works while nobody looks at the page."""
    try:
        if server.pilot and not server.should_exit:
            server.pilot.look(server.is_talking())
    except Exception as error:  # a busy database, for example. The next look comes in a few seconds
        server.pilot.say("waiting", f"Autopilot couldn't look at the plan. It tries again by itself. {error}"[:300])
        print(f"Autopilot: {error}", flush=True)


def remind(project, address):
    """A notification about what can't wait and only this person can do. It decides itself how often."""
    board = read_board(project)
    waiting = [item for item in find_waiting(board, get_code_version(project)) if "question" not in item]  # alert() has told about those already
    maybe_notify(project, waiting, get_person(project), deadline=(board.get("brief") or {}).get("deadline_time", 0), address=address)


def tell_news(project, server, since):
    """An agent asks something, or the work has stopped: that can't wait for the next reminder."""
    board, pilot = read_board(project), server.pilot and server.pilot.describe()
    alerts = list_alerts(board, get_person(project), server.worker.describe() if server.worker else None, pilot, since)
    alerts += [{"id": item["id"], "title": item["text"], "text": item["more"], "page": item["page"]} for item in find_blockers(project, {agent: AGENTS[agent]["name"] for agent in list_agents(project)})]
    alert(project, alerts, deadline=(board.get("brief") or {}).get("deadline_time", 0), address=f"http://{THIS_COMPUTER}:{server.config.port}")


def keep_in_sync(project, server):
    """Runs in the background while the page is open."""
    opened = last_news = time.time()
    last_fetch = last_look = last_visit = 0
    last_reminder = time.time()  # whoever has just opened the page sees it there
    while not server.should_exit:
        try:
            if time.time() - last_look > NAME_EVERY:
                last_look = time.time()
                follow_repositories(project)
            if time.time() - last_visit > (NAME_EVERY if get(project, "online_trouble") else VISIT_EVERY):
                last_visit = time.time()
                if watch_online(project):
                    share(project)
            if time.time() - last_fetch > TEAM_EVERY:
                last_fetch = time.time()
                if say_active(project, get_person(project), "app"):
                    share(project)
                fetch_everything(project)
                if read_team(project):
                    if receive_keys(project, get_person(project)):
                        share(project)
                    share_key_names(project, get_person(project))
                if read_team(project) and has_unsaved_changes(project):  # the hook hears only what agents do. This also sees what a person types
                    start_saving(project)
                if said := settle(project, get_person(project)):
                    print(said, flush=True)
                    share(project)
                join_goal(project, server.worker)
                if look_if_old(project):
                    share(project)
            if time.time() - last_news > NEWS_EVERY:
                last_news = time.time()
                tell_news(project, server, opened)
            if time.time() - last_reminder > REMIND_EVERY:
                last_reminder = time.time()
                remind(project, f"http://{THIS_COMPUTER}:{server.config.port}")
        except Exception as error:  # without this, one bad moment, such as a busy database, would end the exchange with the team for good
            print(f"Couldn't sync with the team: {error}", flush=True)
        look_after(server)
        if settings_path(project).exists():
            try:
                sync_room(project)
            except Exception as error:
                print(f"Couldn't sync with the room: {error}")
        time.sleep(SYNC_EVERY)


def find_free_port(port):
    """Use this port, or the next one that no other program is using."""
    for possible_port in range(port, port + 50):
        with socket.socket() as connection:
            if connection.connect_ex((THIS_COMPUTER, possible_port)) != 0:
                return possible_port
    raise ValueError(f"Every port from {port} to {port + 49} is busy.")


def open_page(project, port, no_browser, advice="Press Ctrl+C to stop."):
    port = find_free_port(port)
    address = f"http://{THIS_COMPUTER}:{port}"
    print(f"Allnighter is open at {address}. {advice}", flush=True)
    if not no_browser:
        # Give the server a second to start before the browser asks for the page.
        threading.Timer(1, webbrowser.open, [address]).start()
    try:
        run_server(project, make_server(project, port))
    except KeyboardInterrupt:
        pass
    return 0


def make_server(project, port):
    worker = Worker(project)
    pilot = Pilot(project, worker)
    app = create_app(project, worker, pilot)
    server = uvicorn.Server(uvicorn.Config(app, host=THIS_COMPUTER, port=port, log_level="warning"))
    server.worker, server.pilot, server.is_talking = worker, pilot, app.state.is_talking
    server.stop_others = app.state.stop_others
    return server


def run_server(project, server):
    """Serve one project's app until Ctrl+C, or until somebody sets server.should_exit."""
    introduce(project)  # teammates see that we are here
    share(project)
    threading.Thread(target=keep_in_sync, args=[project, server], daemon=True).start()
    try:
        server.run()
    finally:
        try_to(server.worker.stop)  # nobody could see or stop it any more
        server.stop_others()  # the agents in the chat, and those that look something up
        try_to(put, project, f"active/{get_person(project)}/app", False)
        try_to(share, project)
