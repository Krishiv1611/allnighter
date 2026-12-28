"""`allnighter credits`: pay for each answer of a sponsor's API only once.

While we build, the same question is sent again and again: by each test, each check and
each recording of the demo. So the project talks to a small server on this laptop. It
passes a new question on to the API and keeps the answer. The next time, it gives back
the same words for free. It also counts, and it stops before the credits are gone that
the proof, the video and the judges still need.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qsl, urlparse

from allnighter.board import get, list_values, put, read_board
from allnighter.hackathon import get_phase
from allnighter.settings import read_settings, write_settings

PORT = 8860
TIMEOUT = 300  # seconds. Some models think for minutes
ALLOWED = {"build": 0.5, "finish": 0.8, "over": 1}  # the share of the limit that may be used by then. The last part is for the judges
SECRET_WORDS = ("key", "api_key", "api-key", "apikey", "access_token", "token")
# These belong to one connection, or say nothing about the answer.
DROPPED = {"host", "connection", "content-length", "transfer-encoding", "accept-encoding", "content-encoding", "keep-alive", "set-cookie", "date"}
TOKENS = re.compile(r'"(?:total_tokens|totalTokenCount)"\s*:\s*(\d+)')
RULES = """CREDITS. The sponsors' credits must last for our proof, the video and the judges, so spend them like your own money:
- Write and test everything around a call with a saved example first. Then make one real call.
- Start the project, its tests and your experiments only like this: allnighter credits run -- <command>
  A question that was asked before is then answered from a saved copy, word for word and for free.
- In the code: send only what the answer needs, limit its length, keep it instead of asking twice, and never call on each page load or keystroke.
- Build with the cheapest model. Choose the final one with a small test on 5 to 10 real examples. Never keep a cheaper one whose answers are worse, because the result counts more than the credits.
- Servers, databases and GPUs: the smallest size that works, and switched off when nobody needs them.
- Never raise a limit yourself. Only the user decides that."""

now_active = None  # the mode of the saver that runs in this program


# ---------- Which APIs we pay for ----------

def add_api(project, tool, url, variable, limit):
    """Pay for equal questions to this API only once.

    The address is kept on this laptop too. The one on the board alone is never used, because our
    key is sent there, and only somebody at this laptop may decide where it goes.
    """
    parts = urlparse(url)
    if not (parts.scheme == "https" or parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")) or not parts.hostname:
        raise ValueError("The API's address starts with https://")
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*(URL|URI|ENDPOINT|BASE|HOST)", variable):
        raise ValueError("The variable is the one that holds the API's address, such as OPENAI_BASE_URL.")
    if limit < 1:
        raise ValueError("The limit is the number of calls that the credits pay for.")
    api = {"url": url.rstrip("/"), "variable": variable}
    settings = read_settings(project)
    write_settings(project, {**settings, "apis": {**settings["apis"], tool: api}})
    put(project, f"api/{tool}", {**api, "limit": limit})


def list_apis(project):
    """The APIs that this laptop may use, as {tool: {"url", "variable", "limit"}}."""
    shared, ours = list_values(read_board(project), "api"), read_settings(project)["apis"]
    return {tool: api for tool, api in shared.items() if ours.get(tool) == {name: api[name] for name in ("url", "variable")}}


# ---------- What was used ----------

def log_path(project):
    return Path(project) / ".allnighter" / "credits.jsonl"


def count_ours(project):
    """{tool: {"paid", "saved", "tokens"}} of this laptop. One line for each call, so two programs can count at once."""
    counts = defaultdict(lambda: {"paid": 0, "saved": 0, "tokens": 0})
    if log_path(project).exists():
        for line in log_path(project).read_text(encoding="utf-8").splitlines():
            call = json.loads(line)
            counts[call["tool"]][call["kind"]] += 1
            counts[call["tool"]]["tokens"] += call["tokens"]
    return dict(counts)


def save_call(project, tool, kind, tokens, person):
    log_path(project).parent.mkdir(exist_ok=True)
    with open(log_path(project), "a", encoding="utf-8") as file:
        file.write(json.dumps({"tool": tool, "kind": kind, "tokens": tokens, "time": time.time()}) + "\n")
    # shortcut: one number for each person, so a second folder of the same person replaces it. Add the folder if somebody works in two
    put(project, f"used/{person}/{tool}", count_ours(project)[tool])


def describe_use(board):
    """For the page and the agents: what the whole team has used of each API."""
    totals = defaultdict(Counter)
    for name, used in list_values(board, "used").items():
        totals[name.partition("/")[2]].update(used)
    phase = get_phase(board["brief"]) if "brief" in board else "build"
    return [
        {"tool": tool, "limit": api["limit"], "allowed": int(api["limit"] * ALLOWED[phase]), "url": api["url"], "variable": api["variable"],
         **{name: totals[tool][name] for name in ("paid", "saved", "tokens")}}
        for tool, api in list_values(board, "api").items()
    ]


def describe_credits(project, board):
    """What an agent hears before it works, if there are credits or paid APIs. Otherwise nothing."""
    uses = describe_use(board)
    known, offered = [use["tool"] for use in uses], [item for item in board.get("brief", {}).get("sponsors", []) if item.get("credits")]
    if not uses and not offered:
        return ""
    ready = list_apis(project)
    lines = [RULES]
    for use in uses:
        lines.append(f"{use['tool']}: {use['paid']} of {use['limit']} paid calls used, {use['saved']} answered from saved copies. {use['allowed']} may be used at this point, and the rest is kept for later.")
        if use["tool"] not in ready:
            lines.append(f'  A teammate added it. If this address is right, run it once on this laptop: allnighter credits add "{use["tool"]}" --url {use["url"]} --variable {use["variable"]} --limit {use["limit"]}')
    missing = [item["tool"] for item in offered if item["tool"] not in known]
    if missing:
        lines.append(
            f"Not added yet: {', '.join(missing)}. If it's an API that answers and changes nothing, such as a model, a search or speech, add it before the first call: "
            'allnighter credits add "<tool>" --url <the API\'s address> --variable <the variable from which its library reads that address> --limit <calls that our credits pay for>')
    return "\n".join(lines)


# ---------- The small server ----------

def make_key(tool, path, query, kind, body):
    """The same question gets the same key. API keys aren't a part of it, and neither is the order of JSON fields."""
    boundary = re.search(r'boundary="?([^";]+)', kind)
    if boundary:
        body = body.replace(boundary[1].encode(), b"boundary")  # libraries invent a new one for each upload
    try:
        body = json.dumps(json.loads(body), sort_keys=True).encode()
    except ValueError:
        pass
    asked = sorted((name, value) for name, value in parse_qsl(query, keep_blank_values=True) if name.lower() not in SECRET_WORDS)
    return hashlib.sha256(json.dumps([tool, path, asked]).encode() + body).hexdigest()[:32]


def make_saver(project, tools, secret, fresh, person):
    import httpx
    from fastapi import Depends, FastAPI, Request, Response

    app, locks, folder = FastAPI(openapi_url=None), defaultdict(threading.Lock), Path(project) / ".allnighter" / "answers"
    app.state.counts = Counter()
    client = httpx.Client(timeout=TIMEOUT)

    async def read_body(request: Request):
        return await request.body()

    def pass_on(request, url, body):
        headers = {name: value for name, value in request.headers.items() if name.lower() not in DROPPED}
        try:
            answer = client.request(request.method, url, headers=headers, content=body)
        except httpx.HTTPError as error:
            return 502, {}, json.dumps({"error": {"message": f"The API couldn't be reached: {type(error).__name__}"}}).encode()
        return answer.status_code, {name: value for name, value in answer.headers.items() if name.lower() not in DROPPED}, answer.content

    def count(tool, kind, tokens=0):
        app.state.counts[kind] += 1
        save_call(project, tool, kind, tokens, person)

    @app.api_route(f"/{secret}/{{number}}/{{path:path}}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
    def answer(number: int, path: str, request: Request, body: bytes = Depends(read_body)):
        if number >= len(tools):
            return Response(status_code=404)
        tool, api = list(tools.items())[number]
        path, query = request.scope["raw_path"].decode().split("/", 3)[3], request.url.query
        url = f"{api['url']}/{path}{'?' + query if query else ''}"
        if request.method != "POST":  # it asks about something that exists, for example whether a job is ready
            status, headers, content = pass_on(request, url, body)
            return Response(content, status, headers)
        key = make_key(tool, path, query, request.headers.get("content-type", ""), body)
        file = folder / f"{key}.json"
        with locks[key]:  # two equal questions at the same moment are paid once
            if file.exists() and not fresh:
                saved = json.loads(file.read_text(encoding="utf-8"))
                count(tool, "saved")
                return Response(base64.b64decode(saved["body"]), saved["status"], saved["headers"])
            use = next((use for use in describe_use(read_board(project)) if use["tool"] == tool), None)
            if use and use["paid"] >= use["allowed"]:
                app.state.counts["refused"] += 1
                said = f"Allnighter stopped this call: {use['paid']} of {use['limit']} paid calls to {tool} are used, and the rest is kept for later. Only the user may raise the limit."
                return Response(json.dumps({"error": {"message": said, "code": 429}}), 429, media_type="application/json")
            status, headers, content = pass_on(request, url, body)
            if 200 <= status < 300:
                count(tool, "paid", max([0, *map(int, TOKENS.findall(content.decode("utf-8", errors="replace")))]))
                folder.mkdir(parents=True, exist_ok=True)
                file.write_text(json.dumps({"status": status, "headers": headers, "body": base64.b64encode(content).decode()}), encoding="utf-8")
            return Response(content, status, headers)

    return app


@contextmanager
def saver(project, fresh=False):
    """While this block runs, every program that we start asks the APIs through us. Yields what was counted.

    fresh: ask the API again although we know an answer. Proof needs that, because a saved answer measures nothing.
    """
    global now_active
    tools = list_apis(project)
    if not tools or now_active == (str(project), fresh):
        yield Counter()
        return
    import uvicorn

    from allnighter.hack_commands import get_person
    from allnighter.web import find_free_port

    secret, port = secrets.token_urlsafe(16), find_free_port(PORT)  # other websites can't guess the secret, so they can't spend our credits
    app = make_saver(project, tools, secret, fresh, get_person(project))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started and thread.is_alive():
        time.sleep(0.02)
    before, active_before = dict(os.environ), now_active
    os.environ.update({api["variable"]: f"http://127.0.0.1:{port}/{secret}/{number}" for number, api in enumerate(tools.values())})
    now_active = (str(project), fresh)
    try:
        yield app.state.counts
    finally:
        now_active = active_before
        for api in tools.values():
            os.environ.pop(api["variable"], None)
            if api["variable"] in before:
                os.environ[api["variable"]] = before[api["variable"]]
        server.should_exit = True
        thread.join(10)


def run_saved(project, command, fresh=False):
    """Run a command of the project. Returns (its exit code, what to tell)."""
    program = shutil.which(command[0])
    if program is None:
        raise ValueError(f"{command[0]} wasn't found.")
    with saver(project, fresh) as counts:
        try:
            code = subprocess.run([program, *command[1:]], cwd=project).returncode
        except KeyboardInterrupt:  # how people stop a server
            code = 0
    if not list_apis(project):
        return code, "Nothing was counted, because no API is added on this laptop yet. See: allnighter credits"
    if not counts:
        names = ", ".join(api["variable"] for api in list_apis(project).values())
        return code, f"No call came through Allnighter. If the project did ask the API, its code doesn't read the address from {names}, so nothing was saved or counted."
    refused = f" {counts['refused']} were stopped, because the limit for now is reached." if counts["refused"] else ""
    return code, f"{counts['paid']} calls were paid, and {counts['saved']} answered from saved copies.{refused}"
