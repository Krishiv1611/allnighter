"""`lobby pr share` and `lobby pr take`: pass work on through a GitHub pull request.

We use GitHub's own tool, `gh`, so Lobby never sees your password.

Anyone can comment on a public pull request, so a comment could be a trap for
your agent. We only read handoffs from people who belong to the project, and
everything the agent receives is visible in the comment: nothing is hidden.
"""
import json
import re
import shutil
import subprocess

from lobby.agents import AGENTS
from lobby.briefing import split_sections
from lobby.shared_handoff import make_received_text, make_shared_handoff, save_received_handoff

TITLE = "### Lobby handoff"
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}  # how GitHub describes people in the project
GITHUB_TIMEOUT = 30  # seconds


def run_gh(project, *arguments, text=None):
    """Run GitHub's command-line tool and return what it prints."""
    program = shutil.which("gh")
    if program is None:
        raise ValueError("This needs GitHub's tool. Install it from https://cli.github.com, then run: gh auth login")
    try:
        result = subprocess.run(
            [program, *arguments], cwd=project, input=text, timeout=GITHUB_TIMEOUT,
            capture_output=True, text=True, encoding="utf-8",
        )
    except subprocess.TimeoutExpired:
        raise ValueError("GitHub didn't answer in time. Please try again.")
    if result.returncode != 0:
        raise ValueError(f"GitHub said: {result.stderr.strip()}")
    return result.stdout


# ---------- Turning a handoff into a comment, and back ----------

def make_comment(handoff, number):
    # The fence must be longer than any row of backticks inside the text.
    longest = max((len(ticks) for ticks in re.findall(r"`+", handoff["text"])), default=0)
    fence = "`" * max(3, longest + 1)
    return (
        f"{TITLE}\n\n"
        f"Branch: `{handoff['branch']}` | Last agent: `{handoff['agent']}` | Code version: `{handoff['code_version']}` | Unpushed code: {'yes' if handoff['unpushed'] else 'no'}\n\n"
        f"{fence}text\n{handoff['text']}{fence}\n\n"
        f"To continue this work: `lobby pr take {number} <agent>`\n"
    )


COMMENT_PATTERN = re.compile(
    re.escape(TITLE) + r"\n\n"
    r"Branch: `(?P<branch>[^`\n]*)` \| Last agent: `(?P<agent>\w*)` \| "
    r"Code version: `(?P<code_version>\w*)` \| Unpushed code: (?P<unpushed>yes|no)\n\n"
    r"(?P<fence>`{3,})text\n(?P<text>.*?\n)(?P=fence)\n",
    re.DOTALL,
)


def read_comment(body):
    """Return the handoff in a comment, or None if it is an ordinary comment."""
    match = COMMENT_PATTERN.match(body.replace("\r\n", "\n"))
    if match is None:
        return None

    handoff = match.groupdict()
    del handoff["fence"]
    handoff["unpushed"] = handoff["unpushed"] == "yes"
    handoff["goal"] = split_sections(handoff["text"]).get("GOAL", "")
    return handoff


def find_newest_handoff(comments):
    """Return the newest handoff written by someone from the project."""
    for comment in reversed(comments):
        if comment["authorAssociation"] not in TRUSTED and not comment["viewerDidAuthor"]:
            continue
        handoff = read_comment(comment["body"])
        if handoff:
            return {**handoff, "from": comment["author"]["login"]}
    raise ValueError("No handoff found on this pull request from someone in the project.")


# ---------- The commands ----------

def said_yes(question):
    return input(f"{question} (y/n) ").strip().lower() == "y"


def run_share(project, options):
    from lobby.cli import choose_task

    handoff = make_shared_handoff(project, choose_task(project, options.task))
    pull_request = json.loads(run_gh(project, "pr", "view", "--json", "number,url,state"))
    if pull_request["state"] != "OPEN":
        raise ValueError("The pull request for this branch is closed.")
    repository = json.loads(run_gh(project, "repo", "view", "--json", "nameWithOwner,visibility"))

    print(handoff["text"])
    print(f"This goes to: {pull_request['url']}")
    if repository["visibility"] == "PUBLIC":
        print(f"{repository['nameWithOwner']} is PUBLIC, so anyone on the internet can read it.")
    if handoff["unpushed"]:
        print("Note: some of your code isn't on GitHub yet. Commit and push it, so others can continue.")

    if not said_yes("Post this handoff?"):
        print("Nothing was posted.")
        return
    comment = make_comment(handoff, pull_request["number"])
    link = run_gh(project, "pr", "comment", str(pull_request["number"]), "--body-file", "-", text=comment)
    print(f"Posted: {link.strip()}")


def run_take(project, options):
    number = options.number
    answer = json.loads(run_gh(project, "pr", "view", str(number), "--json", "comments"))
    handoff = find_newest_handoff(answer["comments"])
    text = make_received_text(
        project, handoff, f"on pull request {number}", f"To get their code, run: gh pr checkout {number}.",
    )

    print(text)
    if not said_yes(f"Give this to {AGENTS[options.agent]['name']}?"):
        print("Nothing was changed.")
        return 0
    task_id = save_received_handoff(project, handoff, text)
    if options.no_open:
        return 0

    from lobby.cli import open_agent

    return open_agent(project, options.agent, task_id, options.role)


ACTIONS = {"share": run_share, "take": run_take}
