"""A slow stand-in for claude and codex. It uses no AI and no internet.

It behaves like the real programs in the four things that matter here:
- it reads its prompt from standard input, and runs `allnighter next` as told
- it calls the project's own hooks, with the message format in tests/real_messages
- claude --output-format json prints ONE line at the end; stream-json prints a line for each action; codex exec --json always streams
- it stays silent on the terminal otherwise
The file mode.txt beside it says what happens: work, limit, crash.
"""
import difflib, json, os, re, subprocess, sys, time, uuid
from pathlib import Path

agent, args = sys.argv[1], sys.argv[2:]
here, project = Path(__file__).parent, Path.cwd()
mode = (here / "mode.txt").read_text().strip() if (here / "mode.txt").exists() else "work"
pause = float((here / "pause.txt").read_text()) if (here / "pause.txt").exists() else 6
log = open(here / "calls.log", "a", encoding="utf-8")
log.write(json.dumps({"time": time.strftime("%H:%M:%S"), "agent": agent, "cwd": str(project), "args": args}) + "\n"); log.flush()

if agent == "codex" and args[:2] == ["debug", "models"]:
    print(json.dumps({"models": [{"slug": "stand-in", "display_name": "Stand-in", "visibility": "list"}]})); sys.exit()

def option(name, default=""):
    return args[args.index(name) + 1] if name in args else default

if agent == "codex" and args[:1] != ["exec"] or agent == "claude" and "-p" not in args:  # a person's own window, not a step
    (here / "window.json").write_text(json.dumps({"agent": agent, "args": args, "cwd": str(project), "can type": sys.stdin.isatty(), "can see": sys.stdout.isatty(), "pid": os.getpid()}, indent=1))
    print("Hello from the stand-in", flush=True); time.sleep(3); sys.exit()

session = option("--session-id") or option("--resume") or str(uuid.uuid4())
form = "stream-json" if agent == "codex" else option("--output-format", "text")
prompt = sys.stdin.buffer.read().decode("utf-8")
if "Run this command" not in prompt:  # a short question, such as "Reply with only the word ready."
    print("ready"); sys.exit()

def out(data):
    if form == "stream-json":
        sys.stdout.write(json.dumps(data) + "\n"); sys.stdout.flush()

def hook(event, **data):
    path = project / (".claude/settings.local.json" if agent == "claude" else ".codex/hooks.json")
    if not path.exists(): return
    for group in json.loads(path.read_text(encoding="utf-8"))["hooks"].get(event, []):
        for one in group["hooks"]:
            message = {"session_id": session, "cwd": str(project), "hook_event_name": event, **data}
            subprocess.run(one["command"], input=json.dumps(message).encode(), cwd=project, capture_output=True, shell=False)

def say(text):
    out({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}, "session_id": session} if agent == "claude"
        else {"type": "item.completed", "item": {"type": "agent_message", "text": text}})
    time.sleep(pause)

def run(command, really=None):
    out({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Bash", "input": {"command": command}}]}, "session_id": session} if agent == "claude"
        else {"type": "item.started", "item": {"type": "command_execution", "command": command}})
    done = subprocess.run(really or command, cwd=project, capture_output=True, text=True, encoding="utf-8", errors="replace", shell=isinstance(really or command, str), stdin=subprocess.DEVNULL)
    text = (done.stdout + done.stderr).strip()
    if agent == "claude":
        if done.returncode == 0: hook("PostToolUse", tool_name="Bash", tool_input={"command": command}, tool_response={"stdout": text, "stderr": "", "interrupted": False}, tool_use_id="t")
        else: hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": command}, error=f"Exit code {done.returncode}\n{text}", is_interrupt=False, tool_use_id="t")
    else:
        hook("PostToolUse", tool_name="Bash", tool_input={"command": command}, tool_response=text, tool_use_id="t")
    out({"type": "user", "message": {"content": [{"type": "tool_result", "content": text[-400:]}]}, "session_id": session} if agent == "claude"
        else {"type": "item.completed", "item": {"type": "command_execution", "command": command, "aggregated_output": text[-400:], "exit_code": done.returncode}})
    time.sleep(pause)
    return text

def edit(name, text):
    path = project / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    out({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": str(path), "new_string": text}}]}, "session_id": session} if agent == "claude"
        else {"type": "item.completed", "item": {"type": "file_change", "changes": [{"path": name, "kind": "add"}]}})
    if agent == "claude": hook("PostToolUse", tool_name="Edit", tool_input={"file_path": str(path)}, tool_response={}, tool_use_id="t")
    else: hook("PostToolUse", tool_name="apply_patch", tool_input={"command": f"*** Begin Patch\n*** Add File: {name}\n*** End Patch"}, tool_use_id="t")
    time.sleep(pause)

def finish(text, failed=False):
    if agent == "claude":
        last = {"type": "result", "subtype": "success", "is_error": failed, "result": text, "session_id": session, "usage": {"input_tokens": 900, "cache_creation_input_tokens": 9000, "output_tokens": 1200}, "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "npm install twilio"}}] if mode == "work" else []}
        if form in ("json", "stream-json"): print(json.dumps(last), flush=True)
        else: print(text, flush=True)
    else:
        out({"type": "item.completed", "item": {"type": "agent_message", "text": text}})
        out({"type": "turn.completed", "usage": {"input_tokens": 9900, "cached_input_tokens": 0, "output_tokens": 1200}})
    sys.exit(1 if failed else 0)

out({"type": "system", "subtype": "init", "session_id": session, "cwd": str(project)} if agent == "claude" else {"type": "thread.started", "thread_id": session})
hook("UserPromptSubmit", prompt=prompt)
if mode == "crash":
    print("Error: getaddrinfo ENOTFOUND api.anthropic.com", file=sys.stderr); sys.exit(1)
if mode == "limit-at-once":
    time.sleep(2)
    hook("StopFailure", error="rate_limit")
    finish("You've hit your session limit · resets 3:40am (Asia/Kolkata)", failed=True)

if (here / "server.txt").exists():  # the agent starts a dev server that stays, and goes on writing into the same output
    subprocess.Popen([sys.executable, "-c", "import time\nfor n in range(40): print('GET / 200', n, flush=True); time.sleep(1)"], stdin=subprocess.DEVNULL)
def use(tool, data, answer="", result=None, failed=False):
    """One tool of Claude Code with its answer, in the form that its stream-json has."""
    name = f"toolu_{uuid.uuid4().hex[:12]}"
    out({"type": "assistant", "message": {"id": name, "role": "assistant", "content": [{"type": "tool_use", "id": name, "name": tool, "input": data}], "usage": {"input_tokens": 60, "cache_creation_input_tokens": 700, "output_tokens": 90}}, "session_id": session})
    time.sleep(pause)
    out({"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": name, "content": answer, "is_error": failed}]}, "tool_use_result": result or answer, "session_id": session})

def read(name):
    text = (project / name).read_text(encoding="utf-8")
    use("Read", {"file_path": str(project / name)}, text, {"type": "text", "file": {"filePath": str(project / name), "content": text, "numLines": len(text.splitlines()), "startLine": 1}})

def change(name, old, new):
    """Really changes the file. The answer has the lines around it, like Claude Code's."""
    path = project / name
    before = path.read_text(encoding="utf-8")
    path.write_text(before.replace(old, new, 1), encoding="utf-8")
    lines = [line for line in difflib.unified_diff(before.splitlines(), before.replace(old, new, 1).splitlines(), lineterm="") if not line.startswith(("---", "+++", "@@"))]
    use("Edit", {"file_path": str(path), "old_string": old, "new_string": new}, "The file has been updated.", {"filePath": str(path), "oldString": old, "newString": new, "originalFile": before, "structuredPatch": [{"lines": lines}], "replaceAll": False})
    hook("PostToolUse", tool_name="Edit", tool_input={"file_path": str(path)}, tool_response={}, tool_use_id="t")

def tick(done):
    todos = ["Find why the button does nothing", "Make it copy the link", "Run the tests"]
    use("TodoWrite", {"todos": [{"content": text, "status": "completed" if n < done else "in_progress" if n == done else "pending", "activeForm": text} for n, text in enumerate(todos)]}, "Todos have been modified.")

if waits := re.search(r"read the file (\S+) instead", prompt):  # "Plan first" and "Only answer": it may only read
    asked = (project / waits[1]).read_text(encoding="utf-8")
    read("app.py")
    use("Grep", {"pattern": "Share"}, "app.py:12", {"mode": "files_with_matches", "numFiles": 1, "filenames": ["app.py"]})
    if "want to see a plan" in asked:
        finish("ANSWER: Here is my plan:\n\n1. Let the button **Share** copy the page's link.\n2. Say \"Link copied\" beside it.\n3. Try it at computer and phone size.\n\nIt changes `app.py`, and takes about 5 minutes.")
    finish("ANSWER: Two things would cost you points today:\n\n- **There is no live link**, so judges can't try it.\n- Only one claim is proven. Ask the parents if you may show their words.\n\nI'm a stand-in for a real agent, so this is only an example.")
if talk := re.search(r"that it shows, then stop: (.+? talk --show \w+)", prompt):  # a message from the page
    shown = run(talk[1])
    words = shown.rpartition("THEIR MESSAGE")[2].partition("\n")[2].strip()
    wish = words.split("\n")[0][:80].replace('"', "'")
    old = '<button type="button">Share</button>'
    if words.rstrip().endswith("?"):
        finish(f"ANSWER: You asked: {wish} I'm only a stand-in for a real agent, so I can't really answer. A real one looks it up in the plan and the code first.")
    elif agent == "claude" and "do what they want now" in shown and old in (project / "app.py").read_text(encoding="utf-8"):
        tick(0)
        read("app.py")
        say("The button **Share** exists, but no code is connected to it. I'll make it copy the page's link.")
        tick(1)
        change("app.py", old, """<button type="button" onclick="navigator.clipboard.writeText(location.href); this.textContent = 'Link copied'">Share</button>""")
        tick(2)
        run("python -m pytest -q", [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"])
        run('git commit -qam "fix: Share copies the link"')
        tick(3)
        hook("Stop", last_assistant_message="Share copies the link.")
        finish("ANSWER: Done. **Share** now copies the link and says so. The tests pass.\n\nI'm a stand-in, so I change the same button whatever you write.")
    else:
        run(f'allnighter task new --title "{wish}" --done-when "A person sees it working" --kind feature')
        hook("Stop", last_assistant_message="It is in the plan.")
        finish("ANSWER: It's in the plan now, so the next free agent builds it. (I'm a stand-in: a real agent would say here what it understood, and do it at once if nobody else works.)")
command = re.search(r"then stop: (.+? next \w+(?: --skip \S+)?)", prompt)[1]
step = run(command)
task = re.search(r'"id": "([0-9a-f]+)"', step)
name = (here / "name.txt").read_text().strip() if (here / "name.txt").exists() else ("alerts" if agent == "claude" else "labels")
say("I read the task. There are two ways to warn the parent: SMS with Twilio, or the browser's own notification.")
say("QUESTION: Twilio costs credits and needs an account. Should I use it? Nobody is here to answer, so I take the browser notification.")
edit(f"{name}.py", f'"""Made by the stand-in for {agent}."""\n\n\ndef warn(dish, allergy):\n    return f"{{dish}} contains {{allergy}}"\n')
edit(f"tests/test_{name}.py", f"from {name} import warn\n\n\ndef test_warn():\n    assert warn('Pad thai', 'peanut') == 'Pad thai contains peanut'\n")
if mode == "limit":  # in the middle of the task: one file is there, not tested, not committed
    hook("StopFailure", error="rate_limit")
    finish("You've hit your session limit · resets 3:40am (Asia/Kolkata)", failed=True)
run("python -m pytest -q")
subprocess.run(["git", "add", f"{name}.py", f"tests/test_{name}.py"], cwd=project, capture_output=True)
subprocess.run(["git", "commit", "-qm", f"feat: {name} for parents"], cwd=project, capture_output=True)
if task: run(f'allnighter done {task[1]} "Warns the parent in the browser. Checked with 1 new test."')
hook("Stop", last_assistant_message="Browser notification works. I left Twilio out.")
finish("The browser notification works, with 1 new test. I left Twilio out, because it needs an account.")
