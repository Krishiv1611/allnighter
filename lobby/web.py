"""`lobby open`: a small page that shows what Lobby has recorded.

It runs only on this computer. The page asks for /api/project every few seconds.
"""
import socket
import threading
import webbrowser
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from lobby.agents import AGENTS
from lobby.handoff import CONTINUE_PROMPT, preview_handoff

STATIC_FOLDER = Path(__file__).parent / "static"
THIS_COMPUTER = "127.0.0.1"
MAX_TIMELINE = 200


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
    }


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

    return app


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
    uvicorn.run(create_app(project), host=THIS_COMPUTER, port=port, log_level="warning")
    return 0
