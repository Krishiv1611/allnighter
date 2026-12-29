"""The agent's real terminal inside the page.

A web page can't start a program, so our server does, and xterm.js draws what the program writes. A terminal can do
everything that the person can. So only a button of our own page starts one (agent_window.py), the page then connects
to it by its ID, and any other website is refused.
"""
import asyncio
import os
import secrets
import threading
import time

from fastapi import WebSocket, WebSocketDisconnect

from allnighter.git_tools import stop

KEEP = 10 * 60  # seconds that a quiet agent goes on after nobody looks at it any more
LAST = 200_000  # characters that a page gets when it is loaded again
MOST = 6  # terminals at the same time
COLOURS = {"TERM": "xterm-256color", "COLORTERM": "truecolor"}
ENDED, REFUSED = 4000, 4003  # why we close a connection


def can_show():
    """shortcut: only on Windows, use Python's own pty on macOS and Linux as soon as somebody can test it there."""
    try:
        import winpty  # noqa: F401
    except ImportError:
        return False
    return os.name == "nt"


class Terminal:
    """One program. It goes on while the page is loaded again."""

    def __init__(self, command, folder, agent, when_ended):
        import winpty

        self.id, self.agent, self.folder, self.when_ended = secrets.token_hex(8), agent, str(folder), when_ended
        self.started = self.last_used = time.time()
        self.text, self.pages, self.was_shown, self.is_over = "", [], False, False
        self.lock = threading.Lock()
        self.process = winpty.PtyProcess.spawn(command, cwd=str(folder), env={**os.environ, **COLOURS}, dimensions=(30, 100))
        for work in (self.read, self.end_if_forgotten):
            threading.Thread(target=work, daemon=True).start()

    def read(self):
        while True:
            try:
                text = self.process.read(65536)
            except (EOFError, OSError):
                break
            with self.lock:
                self.text, self.last_used = (self.text + text)[-LAST:], time.time()
                for tell in self.pages:
                    tell(text)
        with self.lock:
            self.is_over = True
            for tell in self.pages:
                tell(None)
        self.when_ended(self)

    def end_if_forgotten(self):
        """The person closed the tab. An agent that still works writes something all the time, and one that waits for an answer doesn't."""
        while not self.is_over:
            time.sleep(min(5, KEEP / 5))
            if not self.pages and time.time() - self.last_used > KEEP:
                self.end()

    def connect(self, tell):
        """tell: gets each new text, and None at the end. Returns what was written so far, and whether a page has shown it before."""
        with self.lock:
            self.pages.append(tell)
            was_shown, self.was_shown = self.was_shown, True
            if self.is_over:
                tell(None)
            return self.text, was_shown

    def disconnect(self, tell):
        with self.lock:
            self.pages.remove(tell)
            self.last_used = time.time()

    def do(self, message):
        """What the person typed, or the new size of the page's terminal."""
        if isinstance(message.get("type"), str):
            self.process.write(message["type"])
        else:
            self.process.setwinsize(*(min(500, max(2, int(message[name]))) for name in ("rows", "cols")))

    def end(self):
        if self.process.isalive():
            stop(self.process)  # with everything that it started


class Terminals:
    """All that this page has opened."""

    def __init__(self):
        self.open = {}

    def start(self, command, folder, agent, when_ended=lambda terminal: None):
        if len(self.open) >= MOST:
            raise ValueError(f"{MOST} terminals are open already. End one of them first.")

        def forget(terminal):
            self.open.pop(terminal.id, None)
            when_ended(terminal)

        terminal = Terminal(command, folder, agent, forget)
        self.open[terminal.id] = terminal
        return terminal

    def end(self, name):
        if name in self.open:
            self.open[name].end()

    def end_all(self):
        for terminal in [*self.open.values()]:
            terminal.end()

    def describe(self):
        return [{"id": terminal.id, "agent": terminal.agent, "folder": terminal.folder, "started": terminal.started} for terminal in self.open.values()]


def is_our_page(headers):
    """Browsers always say which page asks, and no website can change that. The server knows its own name, see TrustedHostMiddleware."""
    return headers.get("origin") == f"http://{headers.get('host')}"


def add_terminals(app, terminals):
    @app.websocket("/terminal/{name}")
    async def connect(socket: WebSocket, name: str):
        terminal = terminals.open.get(name)
        if not is_our_page(socket.headers) or terminal is None:
            return await socket.close(REFUSED)
        await socket.accept()
        loop, news = asyncio.get_running_loop(), asyncio.Queue()

        def tell(text):
            loop.call_soon_threadsafe(news.put_nowait, text)

        async def show():
            text, again = terminal.connect(tell)
            await socket.send_json({"text": text, "again": again})
            while (text := await news.get()) is not None:
                await socket.send_json({"text": text, "again": False})
            await socket.close(ENDED)

        showing = asyncio.create_task(show())
        try:
            while True:
                message = await socket.receive_json()
                await loop.run_in_executor(None, terminal.do, message)  # a long text can take a moment
        except (WebSocketDisconnect, RuntimeError, EOFError, OSError, ValueError, KeyError, TypeError, AttributeError):
            pass  # the page was closed, the program has ended, or this message makes no sense
        finally:
            showing.cancel()
            terminal.disconnect(tell)
