"""An experiment: the real Claude Code and Antigravity in a web page. Each window of the page is a real terminal of Windows."""
import asyncio, os, shutil, sys, threading
from pathlib import Path
import uvicorn, winpty
from fastapi import FastAPI, WebSocket
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

FOLDER, PORT = Path(sys.argv[1]).resolve(), int(sys.argv[2])
PROGRAMS = {"claude": "claude", "antigravity": "agy"}
app = FastAPI()
app.mount("/static", StaticFiles(directory="static"))

@app.get("/")
def page(): return HTMLResponse(Path("page.html").read_text(encoding="utf-8"))

@app.websocket("/terminal/{agent}")
async def terminal(socket: WebSocket, agent: str):
    # Browsers always say which page asks. Without this check, any website could type into the terminal.
    if socket.headers.get("origin") != f"http://127.0.0.1:{PORT}" or agent not in PROGRAMS:
        return await socket.close(4003)
    await socket.accept()
    size = (int(socket.query_params["rows"]), int(socket.query_params["cols"]))
    clean = {name: value for name, value in os.environ.items() if not name.startswith(("CLAUDE", "ANTHROPIC"))}
    process = winpty.PtyProcess.spawn([shutil.which(PROGRAMS[agent])], cwd=str(FOLDER), env=clean, dimensions=size)
    loop, output = asyncio.get_running_loop(), asyncio.Queue()
    def read():
        try:
            while True: loop.call_soon_threadsafe(output.put_nowait, process.read(65536))
        except EOFError: loop.call_soon_threadsafe(output.put_nowait, None)
    threading.Thread(target=read, daemon=True).start()
    async def show():
        while (text := await output.get()) is not None: await socket.send_text(text)
    showing = asyncio.create_task(show())
    try:
        while True:
            message = await socket.receive_json()
            if "type" in message: process.write(message["type"])
            else: process.setwinsize(message["rows"], message["cols"])
    except Exception: pass
    finally:
        showing.cancel(); process.terminate(force=True); print("ended", agent, flush=True)

uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
