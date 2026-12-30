"""Say in plain words what an agent does right now. People read "Runs the tests", and not a line of Bash.

autopilot.py prints each action as one line: "> npm test ⇒ Run the tests" for a command, where the words after the
arrow are the agent's own, "Edit src/app.py" for a tool, and everything else is what the agent said.
"""
import re

SAYS = " ⇒ "  # between a command and the agent's own words about it
TOOLS = {"Edit": "Edits", "MultiEdit": "Edits", "Write": "Writes", "NotebookEdit": "Edits", "Read": "Reads", "Grep": "Searches the code for", "Glob": "Looks for files like", "WebSearch": "Searches the web for", "WebFetch": "Reads", "ToolSearch": "Looks for a tool", "TodoWrite": "Updates its to-do list"}
OURS = {
    "next": "Gets its next step", "done": "Marks the task as done", "note": "Saves a decision for the team", "save": "Saves its result in the plan", "show": "Reads the plan",
    "check": "Checks the whole project", "browse": "Tries the product in a browser", "video": "Works on the video", "task": "Changes the plan", "talk": "Reads your message",
    "research": "Reads what the team found out", "scan": "Looks for rivals", "evidence": "Collects proof", "tell": "Passes your message on", "finding": "Decides about a finding", "how": "Reads how a step is done",
}
COMMANDS = (  # the first one that fits counts
    (r"git (?:\S+ )*?commit\b", "Saves its work as a commit"),
    (r"\b(?:pytest|unittest|vitest|jest|playwright test|go test|cargo test)\b|\b(?:npm|pnpm|yarn|bun)(?: run)? test\b", "Runs the tests"),
    (r"\b(?:npm|pnpm|yarn|bun)(?: run)? (?:lint|typecheck|check)\b|\btsc\b|\beslint\b|\bruff\b|\bmypy\b", "Checks the code for mistakes"),
    (r"\b(?:npm|pnpm|yarn|bun)(?: run)? build\b|\bvite build\b|\bnext build\b|\bcargo build\b", "Builds the project"),
    (r"\b(?:npm|pnpm|yarn|bun) (?:i|install|ci|add)\b|\bpip install\b|\buv (?:sync|add|pip)\b", "Installs what the project needs"),
    (r"\b(?:npm|pnpm|yarn|bun)(?: run)? (?:dev|start)\b", "Starts the project"),
    (r"git (?:\S+ )*?(?:status|diff|log|show|blame)\b", "Looks at what changed"),
    (r"git (?:\S+ )*?(?:merge|rebase|pull|fetch|cherry-pick)\b", "Joins the newest code"),
    (r"\bcurl\b|\bwget\b", "Opens a web address"),
    (r"\bgh\b", "Looks something up on GitHub"),
)
WRITES = re.compile(r"\bcat\s*>+\s*[\"']?([^\s\"'<]+)|\btee\s+(?:-a\s+)?[\"']?([^\s\"'<]+)")
READS = re.compile(r"^(?:cd \S+ && )?(?:ls|cat|head|tail|sed -n|grep|rg|find|wc|tree|Get-Content|Get-ChildItem|Select-String)\b")
NOT_WORDS = re.compile(r"^(?:Round \d+: |--- )")


def one_line(text, limit=200):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit] + "..."


def shorten_path(text):
    """The last two parts say enough: "src/app.py"."""
    return "/".join(text.replace("\\", "/").rstrip("/").split("/")[-2:])


def find_ours(command):
    """What one of Allnighter's own commands does, or ""."""
    ours = re.search(r"\ballnighter(?:\.exe)?[\"']?(?:\.cli)? (\w+)", command)
    return OURS.get(ours[1], "") if ours else ""


def describe_command(command):
    command = " ".join(command.split())
    if ours := find_ours(command):
        return ours
    if written := WRITES.search(command):
        return f"Writes {shorten_path(written[1] or written[2])}"
    if READS.search(command):
        return "Reads the code"
    return next((words for pattern, words in COMMANDS if re.search(pattern, command)), f"Runs a command: {command.split(' ')[0].split('/')[-1][:30]}")


def say_plainly(line):
    """One printed line in plain words. A sentence of the agent stays as it is."""
    line = line.strip()
    if line.startswith(">"):
        command, mark, words = line[1:].strip().rpartition(SAYS)
        return words if mark and words else describe_command(line[1:])
    tool, _, about = line.partition(" ")
    if tool in TOOLS and about:
        return f"{TOOLS[tool]} {shorten_path(about) if tool in ('Edit', 'MultiEdit', 'Write', 'NotebookEdit', 'Read') else about}"[:200]
    return line[:300]


def list_doings(lines, most=6):
    """The last different things, the newest last."""
    said = []
    for line in lines:
        words = "" if NOT_WORDS.match(line) else say_plainly(line).partition(" new tokens: ")
        words = words and (words[2] or words[0])  # what the agent said at the end of its session
        if len(re.findall(r"[^\W\d_]{2,}", words)) > 1 and words not in said[-1:]:
            said.append(words)
    return said[-most:]
