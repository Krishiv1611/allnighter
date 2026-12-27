"""`lobby open`: a small page that shows what Lobby has recorded.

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

from lobby.agents import AGENTS
from lobby.handoff import CONTINUE_PROMPT, preview_handoff
from lobby.room_client import call_room, settings_path, share_handoff, sync_room
from lobby.room_state import read_room

STATIC_FOLDER = Path(__file__).parent / "static"
THIS_COMPUTER = "127.0.0.1"
MAX_TIMELINE = 200
SYNC_EVERY = 4  # seconds


def make_timeline(events):
    timeline = []
    for event in reversed(events[-MAX_TIMELINE:]):  # newest first
        is_handoff = event["kind"] == "prompt" and event["text"].startswith(CONTINUE_PROMPT)
        timeline.append({
            "id": event["id"],
            "time": event["time"],
            "agent": AGENTS[event["agent"]]["name"],
            "kind": "handoff" if is_handoff else event["kind"],
            "text": event["text"],
            "output": event["output"],
            "passed": event["passed"],
        })
    return timeline


def describe_room(project):
    room = read_room(project)
    if room is None:
        return None
    for member in room["members"]:
        member["active"] = time.time() - member.pop("last_seen") < 30
    room.pop("time")  # it changes every time, which would redraw the page for nothing
    return room


def describe_project(project):
    try:
        state = preview_handoff(project)
    except ValueError:  # nothing has been recorded yet
        state = {"requests": [], "tests": [], "events": [], "text": ""}

    return {
        "name": Path(project).name,
        "agents": [{"id": agent, "name": details["name"]} for agent, details in AGENTS.items()],
        "requests": state["requests"],
        "tests": state["tests"],
        "timeline": make_timeline(state["events"]),
        "handoff": state["text"],
        "room": describe_room(project),
    }


def check_our_page(x_lobby: str = Header(default="")):
    """Browsers don't let other websites add this header, so they can't press our buttons."""
    if x_lobby != "1":
        raise HTTPException(403, "This request didn't come from the Lobby page.")


def create_app(project):
    app = FastAPI(title="Lobby")
    # Refuse requests that reach us through another website's address.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[THIS_COMPUTER, "localhost"])
    app.mount("/static", StaticFiles(directory=STATIC_FOLDER), name="static")

    @app.get("/")
    def show_page():
        return FileResponse(STATIC_FOLDER / "index.html")

    @app.get("/api/project")
    def show_project():
        return describe_project(project)

    def do_in_room(action):
        try:
            answer = action()
            sync_room(project)  # show the change straight away
            return answer
        except ValueError as error:
            raise HTTPException(400, str(error))

    @app.post("/api/room/approve", dependencies=[Depends(check_our_page)])
    def approve(data: dict = Body()):
        return do_in_room(lambda: call_room(project, "POST", "/approve", data))

    @app.post("/api/room/remove", dependencies=[Depends(check_our_page)])
    def remove(data: dict = Body()):
        return do_in_room(lambda: call_room(project, "POST", "/remove", data))

    @app.post("/api/room/share", dependencies=[Depends(check_our_page)])
    def share():
        return do_in_room(lambda: {"id": share_handoff(project)})

    return app


def keep_in_sync(project):
    """Runs in the background while the page is open."""
    while True:
        if settings_path(project).exists():
            try:
                sync_room(project)
            except Exception as error:
                print(f"Couldn't sync with the room: {error}")
        time.sleep(SYNC_EVERY)


def port_is_used(port):
    with socket.socket() as connection:
        return connection.connect_ex((THIS_COMPUTER, port)) == 0


def open_page(project, port, no_browser):
    if port_is_used(port):
        print(f"Port {port} is already in use. Try: lobby open --port {port + 1}")
        return 1

    address = f"http://{THIS_COMPUTER}:{port}"
    print(f"Lobby is open at {address}. Press Ctrl+C to stop.")
    if not no_browser:
        # Give the server a second to start before the browser asks for the page.
        threading.Timer(1, webbrowser.open, [address]).start()
    threading.Thread(target=keep_in_sync, args=[project], daemon=True).start()
    uvicorn.run(create_app(project), host=THIS_COMPUTER, port=port, log_level="warning")
    return 0
