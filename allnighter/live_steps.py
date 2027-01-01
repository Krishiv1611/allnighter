"""What an agent does, step by step, for the chat on the page: files that it reads and changes, commands, and its own to-do list.

Claude Code and Codex print a line of JSON for each thing they do. StepsFile turns these lines into small steps, and adds
them to a file that the page's server reads meanwhile. A step that goes on, such as a command whose result comes later, is
written again with the same ID, and its newest line counts.

shortcut: Antigravity prints nothing before its end, so it has no steps. See describe_line() in agents.py
"""
import hashlib
import json
import re
import time
from contextlib import suppress
from difflib import unified_diff
from pathlib import Path

from allnighter.activity import describe_command, find_ours, one_line, shorten_path
from allnighter.safe_files import has_secret_name
from allnighter.secrets_filter import hide_secrets

LIVE = "now"  # the name of the file for the step that runs, beside those of the messages
MARK = "ANSWER:"  # some agents print everything they said, so this shows where the answer to the person begins
MOST_STEPS = 200
MOST_LINES = 200  # of each diff
MOST_TEXT = 4000  # characters of each output
MOST_COMPARED = 200_000  # characters. Comparing longer texts takes too long
EDITS = ("Edit", "MultiEdit", "Write", "NotebookEdit")
SEARCHES = {"Grep": "pattern", "Glob": "pattern", "WebSearch": "query", "WebFetch": "url"}
TODO_STATES = ("pending", "in_progress", "completed")
NOISE = re.compile(r"<system-reminder>.*?</system-reminder>|</?tool_use_error>", re.DOTALL)
GOES_TO = re.compile(r"""^cd\s+("[^"]*"|'[^']*'|\S+)\s*(?:&&|;)\s*""")


def find_steps_file(project, name):
    return Path(project) / ".allnighter" / "talk" / f"{name}.jsonl"


# ---------- Small texts ----------

def clean_text(text, is_end=False):
    """Without keys, and not too long. is_end: the end says the most, as in the output of a test."""
    text = text[-10 * MOST_TEXT:] if is_end else text[:10 * MOST_TEXT]
    text = hide_secrets(NOISE.sub("", text), raw_output=is_end).strip("\n")  # before it is cut, because half a key doesn't look like one
    if len(text) <= MOST_TEXT:
        return text
    return "...\n" + text[-MOST_TEXT:] if is_end else text[:MOST_TEXT] + "\n..."


def name_file(project, name):
    path = Path(project, name)
    with suppress(ValueError, OSError):
        return path.resolve().relative_to(Path(project).resolve()).as_posix()
    return shorten_path(str(name))


def shorten_command(project, command):
    """People don't need to read where the project lies, because it's always the same folder."""
    command = command.strip()
    place = GOES_TO.match(command)
    if place and place[1].strip("\"'").replace("\\", "/").rstrip("/").endswith(Path(project).name):
        command = command[place.end():]
    return hide_secrets(command.replace(f"{project}\\", "").replace(f"{Path(project).as_posix()}/", ""))[:2000]


def make_print(text):
    """The fingerprint of a file's content. talk_changes.py sees with it whether only the agent wrote this file."""
    return hashlib.sha256(text.removeprefix("\ufeff").replace("\r\n", "\n").encode("utf-8", errors="replace")).hexdigest()[:16]


# ---------- What an edit changed ----------

def compare(old, new):
    """The lines of a diff: " " stands before a line that stayed, "-" and "+" before the others, and "@@" where something is left out."""
    if len(old) + len(new) > MOST_COMPARED:
        return []
    lines = list(unified_diff(old.splitlines(), new.splitlines(), n=3, lineterm=""))[2:]
    return ["@@" if line.startswith("@@") else line for line in lines][1:]  # nobody needs the first "@@"


def describe_lines(name, lines):
    """How much changed, and the lines themselves, without keys."""
    counts = {"plus": sum(line.startswith("+") for line in lines), "minus": sum(line.startswith("-") for line in lines)}
    if has_secret_name(name):
        return {**counts, "lines": [], "more": 0, "secret": True}
    shown = hide_secrets("\n".join(line[:500] for line in lines[:MOST_LINES])).split("\n") if lines else []  # all lines at once, because a private key has several
    return {**counts, "lines": shown, "more": max(0, len(lines) - MOST_LINES)}


def compare_input(tool, data):
    """The lines that an edit wants to change. Claude Code's answer replaces them with the exact place."""
    if tool == "Write":
        return compare("", data.get("content", ""))
    edits = data.get("edits") or [data]
    lines = [compare(edit.get("old_string", ""), edit.get("new_string") or edit.get("new_source", "")) for edit in edits]
    return [line for number, part in enumerate(lines) for line in (["@@"] if number else []) + part]


def read_patch(answer):
    """The exact lines from Claude Code's answer to an edit, or None if it says nothing about them."""
    patch = answer.get("structuredPatch")
    if patch:
        return [line for number, part in enumerate(patch) for line in (["@@"] if number else []) + part["lines"]]
    return None


def find_prints(tool, answer):
    """The fingerprints of the file before and after this edit, if the answer holds enough for them."""
    old = answer.get("originalFile")
    if tool == "Write" and isinstance(answer.get("content"), str):
        return [make_print(old) if isinstance(old, str) else "", make_print(answer["content"])]
    if tool == "Edit" and isinstance(old, str) and answer.get("oldString") and answer["oldString"] in old:
        return [make_print(old), make_print(old.replace(answer["oldString"], answer["newString"], -1 if answer.get("replaceAll") else 1))]
    return None


# ---------- The file that the agent's program writes ----------

class StepsFile:
    def __init__(self, project, name, conversation=None):
        """conversation: what resume.py needs to go on with it later."""
        self.project, self.path, self.conversation = Path(project), find_steps_file(project, name), conversation
        self.steps = {}  # {ID: step}
        self.doing = {}  # {the agent's own ID of a tool: ID of our step}
        self.used = {}  # {ID of a message: new tokens}
        self.tasks = {}  # {ID in Claude Code's list of tasks: {"text", "state"}}
        self.new_tasks = {}  # {ID of a tool: the text of the task that it makes}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run = time.time()
        self.path.write_text(json.dumps({"run": self.run}) + "\n", encoding="utf-8")

    def write(self, data):
        with open(self.path, "a", encoding="utf-8") as file:
            file.write(json.dumps(data) + "\n")

    def add(self, step, step_id=None):
        """A new step, or the newest state of an old one."""
        step_id = step_id or len(self.steps) + 1
        step = {**self.steps.get(step_id, {"id": step_id}), **step}
        if step != self.steps.get(step_id):
            self.steps[step_id] = step
            self.write(step)
        return step_id

    def say(self, text):
        text = text.partition(MARK)[0].strip()  # what comes after it is the answer, which the page shows by itself
        if text:
            self.add({"kind": "say", "text": clean_text(text)})

    def read(self, line):
        """One line that the agent printed. This only helps people to see something, so a form that we don't know never disturbs the work."""
        with suppress(ValueError, KeyError, TypeError, AttributeError, IndexError, OSError):
            data = json.loads(line)
            if self.conversation and data.get("session_id"):
                self.conversation.note(data["session_id"])
            if data["type"] == "assistant":
                self.read_claude(data["message"])
            elif data["type"] == "user":
                self.read_results(data)
            elif data["type"].startswith("item."):
                self.read_codex(data["item"], data["type"] == "item.completed")
            elif data["type"] == "turn.completed":
                self.count("turn", {**data["usage"], "input_tokens": data["usage"]["input_tokens"] - data["usage"].get("cached_input_tokens", 0)})

    def count(self, name, usage):
        """New tokens only, as in read_result() of autopilot.py. Several lines can belong to one message, and then the last one counts."""
        self.used[name] = sum(usage.get(kind) or 0 for kind in ("input_tokens", "cache_creation_input_tokens", "output_tokens"))
        self.write({"tokens": sum(self.used.values())})

    def close(self):
        """Keep only the newest state of the last steps. The file gets another "run", so the page reads it from the start."""
        tokens = [{"tokens": sum(self.used.values())}] if self.used else []
        lines = [{"run": time.time()}, *tokens, *list(self.steps.values())[-MOST_STEPS:]]
        short = self.path.with_suffix(".new")
        with suppress(OSError):  # the page reads it right now. Then the long one stays
            short.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
            short.replace(self.path)

    # ---------- Claude Code ----------

    def read_claude(self, message):
        if message.get("usage"):
            self.count(message.get("id"), message["usage"])
            if self.conversation:
                self.conversation.note(size=sum(message["usage"].get(kind) or 0 for kind in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")))
        for part in message["content"]:
            if part["type"] == "text":
                self.say(part["text"])
            elif part["type"] == "tool_use":
                step = self.describe_tool(part.get("id"), part["name"], part["input"])
                if step:
                    self.doing[part.get("id")] = self.add({"done": False, **step}, self.find_todo() if step["kind"] == "todo" else None)

    def describe_tool(self, tool_id, tool, data):
        """The step for a tool that Claude Code uses, or None if people don't need to see it."""
        if tool in ("Bash", "PowerShell"):
            return self.describe_command(data["command"], data.get("description", ""), data.get("run_in_background", False))
        if tool == "Read":
            return {"kind": "read", "what": name_file(self.project, data["file_path"])}
        if tool in EDITS:
            name = name_file(self.project, data.get("file_path") or data["notebook_path"])
            return {"kind": "edit", "what": name, "tool": tool, **describe_lines(name, compare_input(tool, data))}
        if tool in SEARCHES:
            return {"kind": "search", "what": hide_secrets(one_line(data[SEARCHES[tool]])), "web": tool.startswith("Web")}
        if tool == "TodoWrite":
            return self.make_todo([(item["content"], item["status"]) for item in data["todos"]])
        if tool == "TaskCreate":  # newer versions of Claude Code keep their list with these two
            self.new_tasks[tool_id] = data["subject"]
            return None
        if tool == "TaskUpdate":
            self.change_task(str(data["taskId"]), data)
            return self.list_tasks()
        return {"kind": "own", "what": f"Uses {tool.split('__')[-1]}"} if tool.startswith("mcp__") else None

    def describe_command(self, command, words="", goes_on=False):
        if re.search(r"\btalk --show\b", command):  # that is the message of the person, which stands above it already
            return None
        ours, short = find_ours(command), shorten_command(self.project, command)
        if ours and not re.search(r"&&|[;\n]", short):
            return {"kind": "own", "what": ours}
        return {"kind": "run", "what": short, "words": hide_secrets(one_line(words)), "is_test": describe_command(command) == "Runs the tests", "goes_on": bool(goes_on)}

    def read_results(self, data):
        for part in data["message"]["content"]:
            if part["type"] != "tool_result":
                continue
            answer = data.get("tool_use_result")
            answer, tool_id = answer if isinstance(answer, dict) else {}, part.get("tool_use_id")
            if tool_id in self.new_tasks:
                self.tasks[str(answer["task"]["id"])] = {"text": self.new_tasks.pop(tool_id), "state": "pending"}
                self.add(self.list_tasks(), self.find_todo())
            step_id = self.doing.pop(tool_id, None)
            if step_id:
                self.finish(step_id, part, answer)

    def finish(self, step_id, part, answer):
        step, has_failed = self.steps[step_id], bool(part.get("is_error"))
        content = part.get("content") or ""
        text = content if isinstance(content, str) else "\n".join(item.get("text", "") for item in content)
        more = {"done": True, "failed": has_failed}
        if step["kind"] in ("run", "own", "search") or has_failed:
            more["output"] = clean_text(text, is_end=step["kind"] == "run")
        if step["kind"] == "read" and not has_failed:
            file = answer.get("file") or {}
            more["count"] = file.get("numLines") or 0
            more["output"] = "" if has_secret_name(step["what"]) else clean_text(file.get("content") or "")
        if step["kind"] == "search":
            more["count"] = answer.get("numFiles") or 0
        if step["kind"] == "edit" and has_failed:
            more.update(plus=0, minus=0, lines=[], more=0)  # it changed nothing
        elif step["kind"] == "edit":
            lines = read_patch(answer)
            if lines is not None:
                more.update(describe_lines(step["what"], lines))
            more["is_new"], more["prints"] = answer.get("type") == "create", find_prints(step["tool"], answer)
        self.add(more, step_id)

    # ---------- Its own list of what to do ----------

    def find_todo(self):
        """The agent has one list. It stays at its place, and its ticks change."""
        return next((step_id for step_id, step in self.steps.items() if step["kind"] == "todo"), None)

    def make_todo(self, items):
        return {"kind": "todo", "items": [{"text": hide_secrets(one_line(text)), "state": state if state in TODO_STATES else "pending"} for text, state in items[:30]]}

    def change_task(self, task_id, data):
        if data.get("status") == "deleted":
            self.tasks.pop(task_id, None)
        elif task_id in self.tasks:
            self.tasks[task_id].update({name: data[old] for name, old in (("text", "subject"), ("state", "status")) if data.get(old)})

    def list_tasks(self):
        return self.make_todo([(task["text"], task["state"]) for task in self.tasks.values()])

    # ---------- Codex ----------

    def read_codex(self, item, is_over):
        kind = item["type"]
        if kind == "agent_message" and is_over:
            self.say(item["text"])
        elif kind == "command_execution":
            step = self.describe_command(item["command"])
            if step and is_over:
                output = clean_text(item.get("aggregated_output") or "", is_end=True)
                self.add({**step, "done": True, "failed": bool(item.get("exit_code")), "output": output}, self.doing.pop(item.get("id"), None))
            elif step:
                self.doing[item.get("id")] = self.add({**step, "done": False}, self.doing.get(item.get("id")))
        elif kind == "file_change" and is_over:  # it says which files, and not which lines
            for change in item["changes"]:
                self.add({"kind": "edit", "what": name_file(self.project, change["path"]), "done": True, "failed": item.get("status") == "failed", "is_new": change.get("kind") == "add", "lines": [], "plus": 0, "minus": 0, "more": 0})
        elif kind == "todo_list":
            self.add({**self.make_todo([(todo["text"], "completed" if todo.get("completed") else "pending") for todo in item["items"]]), "done": True}, self.find_todo())
        elif kind == "web_search" and is_over:
            self.add({"kind": "search", "what": hide_secrets(one_line(item["query"])), "web": True, "done": True})


# ---------- What the page reads ----------

def load_lines(project, name):
    try:
        lines = find_steps_file(project, name).read_text(encoding="utf-8").split("\n")[:-1]  # the last one isn't complete yet, or it's empty
    except OSError:  # an older message, or one whose agent hasn't begun
        return []
    return [json.loads(line) for line in lines]


def read_steps(project, name, after=0, run=0):
    """The steps that are new or changed since line number `after`. run: what the page knows of this file. Another one means that it was written anew."""
    lines = load_lines(project, name)
    now = lines[0]["run"] if lines else 0
    news = lines[max(1, after if now == run else 0):]
    changed = {line["id"]: {key: value for key, value in line.items() if key not in ("prints", "tool")} for line in news if "id" in line}
    tokens = next((line["tokens"] for line in reversed(lines) if "tokens" in line), 0)
    return {"run": now, "next": len(lines), "steps": [changed[step_id] for step_id in sorted(changed)][-MOST_STEPS:], "tokens": tokens}


def read_todo(project, name):
    """The agent's own list of what it does, or []."""
    steps = [line for line in load_lines(project, name) if line.get("kind") == "todo"]
    return steps[-1]["items"] if steps else []


def read_prints(project, name):
    """{file: the fingerprints before and after each edit}. None stands for an edit that we know too little about."""
    steps = {line["id"]: line for line in load_lines(project, name) if "id" in line}
    prints = {}
    for _, step in sorted(steps.items()):
        if step["kind"] == "edit" and not step.get("failed"):
            prints.setdefault(step["what"], []).append(step.get("prints"))
    return prints
