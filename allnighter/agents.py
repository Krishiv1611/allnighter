"""Everything that is different between the three agents lives in this file.

Each agent describes its work in its own way. The read_... functions turn
those messages into one common event, so the rest of Allnighter never needs to
know which agent did the work.
"""
import json
import re
from pathlib import Path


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

# "quick" and "think" come right after the program's name. Quick is for the many small questions, such as a score for a rival.
# Think is for what decides the whole hackathon: the idea and the plan. It takes the best model that the account has by default.
# A step without either uses the model and the effort that the agent itself has as its default.
AGENTS = {
    "claude": {
        "name": "Claude Code",
        "program": "claude",
        "open_options": [],
        # No tools, so it can only answer. Without the person's plugins, one question costs
        # about 1,000 tokens instead of 77,000.
        "quick": ["--model", "sonnet"],
        "think": ["--effort", "high"],
        "ask_options": ["-p", "--tools", "", "--safe-mode", "--system-prompt", "Answer exactly in the format you are asked for."],
        "run_options": ["-p", "--output-format", "json", "--permission-mode", "auto", "--setting-sources", "project,local", "--disallowedTools", "Agent"],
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
        "open_options": [],
        # shortcut: Codex 0.180 warns that -c is old, but older versions know nothing else. Use --effort after "exec" when -c stops working
        "quick": ["-c", "model_reasoning_effort=low"],
        "think": ["-c", "model_reasoning_effort=high"],
        "ask_options": ["exec", "--sandbox", "read-only", "--skip-git-repo-check", "-"],
        "run_options": ["exec", "--json", "--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true", "-"],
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
        "quick": ["--effort", "low"],
        "think": ["--effort", "high"],
        "ask_options": ["-p"],
        "run_options": ["--output-format", "json"],
        "read": read_antigravity,
        "hook_file": ".agents/hooks.json",
        "hook_events": ["PreInvocation", "PreToolUse", "PostToolUse", "Stop"],
        "edit_tools": ".*(write|edit|replace).*",
        "reviewer_options": [],
    },
}


def make_answer(agent, event_name, text):
    """What the hook prints so that the agent sees a short note from Allnighter."""
    if agent == "antigravity":
        return json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": text}}]} if text else {})
    if not text:
        return ""
    return json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}})


def make_refusal(agent, role):
    """What the hook prints to stop a role that only checks, such as Reviewer, from editing a file."""
    reason = f"Allnighter: your role is {role.capitalize()}, so you can't edit files. Report the problem instead."
    if agent == "antigravity":
        return json.dumps({"decision": "deny", "reason": reason})
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason,
    }})


def read_message(agent, event_name, data):
    """Turn an agent's message into an event, or None if we don't need it."""
    return AGENTS[agent]["read"](event_name, data)
