"""What an agent should do: Builder, Reviewer, or a role that the team made up itself.

The team's own roles are on the board, so every teammate can use them. Which agent
has which role stays on each laptop. The hook uses this file, so it needs only
Python's standard library.
"""
import re

from allnighter.board import list_values, put, read_board

BUILT_IN = {
    "builder": {"text": "finish the goal, then run the tests.", "can_edit": True},
    "reviewer": {"text": "run the tests, compare the code with the goal, and report problems.", "can_edit": False},
}
MAX_TEXT = 500


def read_roles(project):
    """Return {name: {"text", "can_edit"}}."""
    own = {name: role for name, role in list_values(read_board(project), "role").items() if role}
    return {**own, **BUILT_IN}


def get_role(project, name):
    """A role that was removed counts as Builder, so its agent can go on working."""
    return BUILT_IN.get(name) or read_roles(project).get(name, BUILT_IN["builder"])


def can_edit(project, name):
    return get_role(project, name)["can_edit"]


def describe_role(project, name):
    role = get_role(project, name)
    return f"Your role is {name.capitalize()}: {role['text']}" + ("" if role["can_edit"] else " Don't edit files.")


def check_role(project, name):
    names = read_roles(project)
    if name not in names:
        raise ValueError(f'There is no role "{name}". Choose from: {", ".join(names)}. Make a new one with: allnighter role add')


def add_role(project, name, text, can_edit):
    name, text = name.strip().lower(), " ".join(text.split())
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,19}", name):
        raise ValueError("A role's name is one word with 2 to 20 letters, for example: tester")
    if name in BUILT_IN:
        raise ValueError(f"{name.capitalize()} is built in. Choose another name.")
    if not text or len(text) > MAX_TEXT:
        raise ValueError(f"Say in at most {MAX_TEXT} characters what this role does.")
    put(project, f"role/{name}", {"text": text, "can_edit": can_edit})
    return name


def remove_role(project, name):
    if name in BUILT_IN:
        raise ValueError(f"{name.capitalize()} is built in, so it stays.")
    check_role(project, name)
    put(project, f"role/{name}", None)  # not deleted, so that the teammates' boards hear about it
