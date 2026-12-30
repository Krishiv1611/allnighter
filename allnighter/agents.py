"""Everything that is different between the three agents lives in this file.

Each agent describes its work in its own way. The read_... functions turn
those messages into one common event, so the rest of Allnighter never needs to
know which agent did the work.
"""
import json
import re
import tempfile
from pathlib import Path

from allnighter.activity import SAYS, one_line


def make_event(agent, session_id, kind, text, output="", passed=None):
    return {
        "agent": agent,
        "session_id": session_id,
        "kind": kind,
        "text": text,
        "output": output,
        "passed": passed,
        "code_version": "",  # the hook fills this in after a test
    }


# ---------- Claude Code ----------

def read_claude(event_name, data):
    session = data.get("session_id", "")
    tool = data.get("tool_name", "")
    tool_input = data.get("tool_input", {})

    if event_name == "UserPromptSubmit":
        return make_event("claude", session, "prompt", data["prompt"])

    if event_name == "Stop" and data.get("last_assistant_message"):
        return make_event("claude", session, "claim", data["last_assistant_message"])

    if event_name == "StopFailure":  # an error ended the turn, so there is no final reply
        reason = "its usage limit" if data.get("error") == "rate_limit" else "an error"
        return make_event("claude", session, "stopped", reason)

    if tool in ("Bash", "PowerShell"):
        # Claude Code uses a different event for commands that fail.
        if event_name == "PostToolUseFailure":
            passed = None if data.get("is_interrupt") else False
            return make_event("claude", session, "command", tool_input["command"], data["error"], passed)

        if event_name == "PostToolUse":
            response = data["tool_response"]
            output = response.get("stdout", "") + response.get("stderr", "")
            # A background command has only started, so its result isn't known.
            unfinished = response.get("interrupted") or tool_input.get("run_in_background")
            passed = None if unfinished else True
            return make_event("claude", session, "command", tool_input["command"], output, passed)

    if event_name == "PostToolUse" and tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path = Path(tool_input.get("file_path") or tool_input["notebook_path"])
        if path.parent.name == "plans" and path.parent.parent.name == ".claude":
            # Claude keeps its plan in a file outside the project.
            plan = tool_input.get("content") or path.read_text(encoding="utf-8")
            return make_event("claude", session, "plan", plan)
        return make_event("claude", session, "edit", str(path))

    return None


# ---------- Codex ----------

def read_codex(event_name, data):
    session = data.get("session_id", "")
    tool = data.get("tool_name", "")

    if event_name == "UserPromptSubmit":
        return make_event("codex", session, "prompt", data["prompt"])

    if event_name == "Stop" and data.get("last_assistant_message"):
        return make_event("codex", session, "claim", data["last_assistant_message"])

    if event_name == "PostToolUse" and tool in ("Bash", "apply_patch"):
        command = data["tool_input"]["command"]
        if tool == "Bash":
            output = str(data.get("tool_response", ""))
            passed = find_codex_result(data.get("transcript_path"), data.get("tool_use_id"))
            return make_event("codex", session, "command", command, output, passed)
        files = re.findall(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", command, re.MULTILINE)
        return make_event("codex", session, "edit", ", ".join(files))

    return None


def find_codex_result(session_file, tool_use_id):
    """Codex's hook doesn't say if a command failed, but its session file does.

    Each command has an ID, so we can find the exact result. If it isn't there,
    we return None (unknown) and never guess from the output.
    """
    if not session_file or not tool_use_id or not Path(session_file).is_file():
        return None

    for line in reversed(Path(session_file).read_text(encoding="utf-8").splitlines()):
        if tool_use_id in line and '"CommandExecution"' in line:
            exit_code = json.loads(line)["payload"]["item"].get("exit_code")
            return None if exit_code is None else exit_code == 0
    return None


# ---------- Antigravity ----------

def read_antigravity(event_name, data):
    session = data.get("conversationId", "")

    # Antigravity runs this event before every model call. Call 0 is the first.
    if event_name == "PreInvocation" and data.get("invocationNum") == 0:
        return make_event("antigravity", session, "prompt", data["lastUserInput"])

    if event_name == "Stop":
        reply = read_last_reply(data.get("transcriptPath", ""))
        return make_event("antigravity", session, "claim", reply) if reply else None

    if event_name == "PostToolUse":
        tool = data["toolCall"]["name"]
        tool_input = data["toolCall"]["args"]

        if tool == "run_command":
            output = data.get("result", "")
            exit_code = re.match(r"Command exited with code (-?\d+)", output)
            passed = exit_code.group(1) == "0" if exit_code else None
            return make_event("antigravity", session, "command", tool_input["CommandLine"], output, passed)

        if tool in ("write_file", "edit_file"):
            return make_event("antigravity", session, "edit", tool_input["Path"])

    return None


def read_last_reply(transcript_path):
    """Antigravity's Stop message has no final reply, so read its transcript."""
    path = Path(transcript_path)
    if not path.is_file():
        return ""

    for line in reversed(path.read_text(encoding="utf-8").splitlines()):
        step = json.loads(line)
        if step.get("type") == "PLANNER_RESPONSE" and step.get("content"):
            return step["content"]
    return ""


# ---------- One table that describes every agent ----------

# What Codex may write during a step: the project with its .git folder, which its sandbox protects otherwise, so it couldn't
# commit. And the temporary folder. For anything else it has to ask its own reviewer.
# shortcut: tested with Codex 0.180, where these profiles are new. Look at its notes if a later version refuses them
CODEX_LIMITS = 'permissions={step={extends=":workspace",network={enabled=true},filesystem={":workspace_roots"={".git"="write"}}}}'

# "think", "work" and "quick" are the three kinds of work, each with the model and the effort that it gets by default.
# Think is for what decides the result: the idea, the plan, testing, scores and proof. Quick is only for summaries and
# tries. Work is every other step. What isn't named here is up to the agent's own settings, which means its best model.
# A person can choose something else for each of them, see models.py.
# What Antigravity may not do while it only answers a question. Otherwise it runs commands and writes files anywhere,
# and a stranger's README in the question could tell it to. What is left to it is searching the web.
NO_RIGHTS = ["command(*)", "write_file(*)", "read_file(*)", "mcp(*)"]

AGENTS = {
    "claude": {
        "name": "Claude Code",
        "program": "claude",
        "open_options": [],
        "resume_options": ["--resume"],  # and then the conversation's ID
        # No tools, so it can only answer. Without the person's plugins, one question costs
        # about 1,000 tokens instead of 77,000.
        "think": {"effort": "high"},
        "work": {},
        "quick": {"model": "sonnet"},
        "saver": {"think": {"effort": "medium"}, "work": {"model": "sonnet"}},  # instead of these, if the team wants to save tokens
        "choose": {"model": ["--model", "{}"], "effort": ["--effort", "{}"]},
        # This is how the editor extensions ask for its models. No model is asked, so it costs nothing.
        "list_models": ["-p", "--safe-mode", "--setting-sources", "project,local", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"],
        "list_question": '{"type": "control_request", "request_id": "models", "request": {"subtype": "initialize"}}\n',
        "efforts": ["low", "medium", "high", "xhigh", "max"],
        "ask_options": ["-p", "--tools", "", "--safe-mode", "--system-prompt", "Answer exactly in the format you are asked for."],
        "run_options": ["-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "auto", "--setting-sources", "project,local", "--disallowedTools", "Agent"],
        # For a session that may read and answer, but change nothing: without these tools it can't, whatever a file tells it to do.
        "read_options": ["-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "auto", "--setting-sources", "project,local", "--strict-mcp-config", "--tools", "Read,Grep,Glob,WebSearch,WebFetch"],
        # Things of the person's account that no step uses. Without them a session starts with 18,000 tokens instead of 31,000.
        "run_settings": {"ENABLE_CLAUDEAI_MCP_SERVERS": "false", "CLAUDE_CODE_DISABLE_ARTIFACT": "1", "CLAUDE_CODE_DISABLE_BUNDLED_SKILLS": "1"},
        "read": read_claude,
        "hook_file": ".claude/settings.local.json",
        "hook_events": ["UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "Stop", "StopFailure"],
        "edit_tools": "Edit|Write|MultiEdit|NotebookEdit",
        "reviewer_options": ["--disallowedTools=Edit,Write,NotebookEdit"],
    },
    "codex": {
        "name": "Codex",
        "program": "codex",
        "left_out": True,  # for now: it found 5 of 12 mistakes that we hid in an app, the others 12 and 11. Delete this line to use it again
        "open_options": [],
        "resume_options": ["resume"],
        "without_github": True,  # its sandbox hides the person's sign-in, and that's good
        "think": {"effort": "high"},
        "work": {},
        "quick": {"effort": "low"},
        "saver": {"think": {"effort": "medium"}, "work": {"effort": "low"}},
        # shortcut: Codex 0.180 warns that -c is old, but older versions know nothing else. Use --effort after "exec" when -c stops working
        "choose": {"model": ["-c", "model={}"], "effort": ["-c", "model_reasoning_effort={}"]},
        "list_models": ["debug", "models"],
        "efforts": ["low", "medium", "high", "xhigh", "max"],
        "ask_options": ["exec", "--sandbox", "read-only", "--skip-git-repo-check", "-"],
        "run_options": ["exec", "--json", "-c", CODEX_LIMITS, "-c", 'default_permissions="step"', "-"],
        "read_options": ["exec", "--json", "--sandbox", "read-only", "-"],
        "run_settings": {"npm_config_cache": str(Path(tempfile.gettempdir()) / "allnighter-npm")},  # its usual place is closed for the sandbox
        "read": read_codex,
        "hook_file": ".codex/hooks.json",
        "hook_events": ["UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop"],
        "edit_tools": "apply_patch",
        "reviewer_options": ["--sandbox", "read-only"],
    },
    "antigravity": {
        "name": "Antigravity",
        "program": "agy",
        "open_options": ["-i"],
        "resume_options": ["--conversation"],
        "think": {"effort": "high"},
        "work": {},
        "quick": {"effort": "low"},
        "saver": {"think": {"effort": "medium"}, "work": {"effort": "low"}},
        "choose": {"model": ["--model", "{}"], "effort": ["--effort", "{}"]},
        "list_models": ["models"],
        "efforts": ["low", "medium", "high", "xhigh"],
        "ask_options": ["--settings", json.dumps({"permissions": {"deny": NO_RIGHTS}}), "-p"],
        "run_options": ["--output-format", "json"],
        "read_options": ["--output-format", "json", "--settings", json.dumps({"permissions": {"deny": [right for right in NO_RIGHTS if right != "read_file(*)"]}})],
        "read": read_antigravity,
        "hook_file": ".agents/hooks.json",
        "hook_events": ["PreInvocation", "PreToolUse", "PostToolUse", "Stop"],
        "edit_tools": ".*(write|edit|replace).*",
        "reviewer_options": [],
    },
}


def leave_out(agents):
    """Without those that don't work well enough right now, unless a person has nothing else."""
    return [agent for agent in agents if not AGENTS[agent].get("left_out")] or list(agents)


def make_answer(agent, event_name, text):
    """What the hook prints so that the agent sees a short note from Allnighter."""
    if agent == "antigravity":
        return json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": text}}]} if text else {})
    if not text:
        return ""
    return json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}})


def make_refusal(agent, reason):
    """What the hook prints to stop an agent from editing a file."""
    reason = f"Allnighter: {reason}"
    if agent == "antigravity":
        return json.dumps({"decision": "deny", "reason": reason})
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason,
    }})


def describe_line(line):
    """What one line of a working agent's output tells a person, or "". Claude Code and Codex print JSON for each thing they do.

    shortcut: Antigravity prints nothing before its end, use its "stream-json" once somebody has seen what it looks like
    """
    try:
        data = json.loads(line)
        if data["type"] == "assistant":  # Claude Code
            return " ".join(filter(None, map(describe_part, data["message"]["content"])))
        item = data["item"]  # Codex
        if item["type"] == "command_execution":
            return f"> {item['command']}" if data["type"] == "item.started" else ""
        if item["type"] == "file_change":
            return "Edit " + ", ".join(change["path"] for change in item["changes"])
        return item.get("text", "") if data["type"] == "item.completed" else ""
    except (ValueError, KeyError, TypeError):  # any other line
        return ""


def describe_part(part):
    """One part of Claude Code's message: its words, or a tool that it uses."""
    if part["type"] == "text":
        return part["text"]
    if part["type"] != "tool_use":
        return ""
    if "command" in part["input"]:
        words = f"{SAYS}{part['input']['description']}" if part["input"].get("description") else ""  # its own words for what the command does
        return f"> {one_line(part['input']['command'], 200)}{words}" if words else f"> {part['input']['command']}"
    about = next((part["input"][name] for name in ("file_path", "pattern", "query", "url") if name in part["input"]), "")
    return f"{part['name']} {about}".strip()


def read_message(agent, event_name, data):
    """Turn an agent's message into an event, or None if we don't need it."""
    return AGENTS[agent]["read"](event_name, data)
