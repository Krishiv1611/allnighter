"""Ask GitHub about the project and its team, through GitHub's own tool, `gh`.

People are already signed in to it, so Allnighter never sees a password.
"""
import json
import shutil
import subprocess
import sys

GITHUB_TIMEOUT = 30  # seconds
NOT_INSTALLED = "This needs GitHub's tool. Install it from https://cli.github.com, then run: gh auth login"


def run_gh(project, *arguments, text=None, accept_part=False):
    """Run GitHub's command-line tool and return what it prints. `accept_part`: an answer with gaps is good enough."""
    program = shutil.which("gh")
    if program is None:
        raise ValueError(NOT_INSTALLED)
    try:
        result = subprocess.run(
            [program, *arguments], cwd=project, input=None if text is None else text.encode("utf-8"), timeout=GITHUB_TIMEOUT, capture_output=True,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("GitHub didn't answer in time. Please try again.")
    # Windows PowerShell writes a README in UTF-16, and other files can hold anything.
    said = result.stdout.decode("utf-16" if result.stdout[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", errors="replace").replace("\r\n", "\n")
    if result.returncode != 0 and not (accept_part and '"data":{' in said):
        raise ValueError(f"GitHub said: {result.stderr.decode('utf-8', errors='replace').strip()}")
    return said


def ask(project, path, *options):
    """Ask GitHub's API one question and return the answer."""
    answer = run_gh(project, "api", path, *options)
    return json.loads(answer) if answer.strip() else None


def ask_graph(project, query, **variables):
    """Ask for many things at once. What GitHub can't find is None in the answer."""
    answer = run_gh(project, "api", "graphql", "--input", "-", text=json.dumps({"query": query, "variables": variables}), accept_part=True)
    return json.loads(answer)["data"]


def sign_in(project):
    """Make sure the person is signed in, and return their GitHub name."""
    try:
        run_gh(project, "auth", "status")
    except ValueError as error:
        if str(error) == NOT_INSTALLED:
            raise
        if not sys.stdout or not sys.stdout.isatty():  # the app started this, so nobody can type here. Windows calls an empty input a terminal too
            raise ValueError("Sign in to GitHub first: on the first page of the app, or in a terminal with gh auth login")
        print("Please sign in to GitHub first.")
        subprocess.run([shutil.which("gh"), "auth", "login", "--web", "--git-protocol", "https"], cwd=project)
    return ask(project, "user")["login"]


def find_project_name(project):
    """Return the project's name on GitHub, such as krish/shop."""
    try:
        return json.loads(run_gh(project, "repo", "view", "--json", "nameWithOwner"))["nameWithOwner"]
    except ValueError as error:
        raise ValueError(f"Allnighter needs your project on GitHub to find your team. {error}")


def find_people(project, name):
    """The project's collaborators are the team."""
    people = ask(project, f"repos/{name}/collaborators?per_page=100")
    return [person["login"] for person in people if person["permissions"]["push"]]


def find_repository(project, name):
    """Return a repository's details, or None if we can't see it."""
    try:
        return ask(project, f"repos/{name}")
    except ValueError as error:
        if "404" in str(error):
            return None
        raise


def create_private_repository(project, name):
    description = "Unfinished work, saved by Allnighter for this project's team. Keep this private."
    run_gh(project, "repo", "create", name, "--private", "--description", description)
    # Nothing should ever run in here.
    ask(project, f"repos/{name}/actions/permissions", "-X", "PUT", "-F", "enabled=false")


def invite(project, name, person):
    ask(project, f"repos/{name}/collaborators/{person}", "-X", "PUT", "-f", "permission=push")


def find_person(project, name):
    """Return the name as GitHub writes it. Someone who doesn't exist is a plain problem."""
    try:
        return ask(project, f"users/{name}")["login"]
    except ValueError as error:
        if "404" in str(error):
            raise ValueError(f"GitHub knows nobody called {name}.")
        raise


def remove(project, name, person):
    """Take away this person's access, or the invitation that they haven't accepted yet."""
    for invitation in ask(project, f"repos/{name}/invitations?per_page=100"):
        if (invitation["invitee"] or {}).get("login", "").lower() == person.lower():
            ask(project, f"repos/{name}/invitations/{invitation['id']}", "-X", "DELETE")
    ask(project, f"repos/{name}/collaborators/{person}", "-X", "DELETE")


def accept_invitation(project, name):
    """Accept an invitation to this repository. Returns False if there is none."""
    for invitation in ask(project, "user/repository_invitations?per_page=100"):
        if invitation["repository"]["full_name"].lower() == name.lower():
            ask(project, f"user/repository_invitations/{invitation['id']}", "-X", "PATCH")
            return True
    return False
