"""A slow stand-in for claude and codex. It uses no AI and no internet.

It behaves like the real programs in the four things that matter here:
- it reads its prompt from standard input, and runs `allnighter next` as told
- it calls the project's own hooks, with the message format in tests/real_messages
- claude --output-format json prints ONE line at the end; stream-json prints a line for each action; codex exec --json always streams
- it stays silent on the terminal otherwise
The file mode.txt beside it says what happens: work, limit, crash.
"""
import json, os, re, subprocess, sys, time, uuid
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
if talk := re.search(r"that it shows, then stop: (.+? talk --show \w+)", prompt):  # a message from the page
    words = run(talk[1]).rpartition("THEIR MESSAGE")[2].partition("\n")[2].strip()
    wish = words.split("\n")[0][:80].replace('"', "'")
    if words.rstrip().endswith("?"):
        finish(f"ANSWER: You asked: {wish} I'm only a stand-in for a real agent, so I can't really answer. A real one looks it up in the plan and the code first.")
    else:
        run(f'allnighter task new --title "{wish}" --done-when "A person sees it working" --kind feature')
        hook("Stop", last_assistant_message="It is in the plan.")
        finish("ANSWER: It's in the plan now, so the next free agent builds it. (I'm a stand-in: a real agent would say here what it understood, and do it at once if nobody else works.)")
    sys.exit()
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
