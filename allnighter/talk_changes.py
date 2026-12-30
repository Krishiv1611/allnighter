"""What one message in the chat changed in the project, and how to take exactly that back.

Before an agent begins and after it ends, Git keeps the state of all files, without a commit and without touching what is
staged. The difference is what changed meanwhile. A person can type in the same folder while the agent works, so the page
offers "Undo" only for files whose content comes from the agent alone. live_steps.py keeps a fingerprint for each edit.
"""
import shutil
import tempfile
from contextlib import suppress
from pathlib import Path

from allnighter.code_version import IGNORED_FOLDERS, run_git
from allnighter.git_tools import git
from allnighter.live_steps import describe_lines, make_print, name_file, read_prints
from allnighter.push import is_in_the_middle
from allnighter.safe_files import find_unsafe_files

MOST_FILES = 100  # a command can't hold more names


def take_snapshot(project):
    """The state of all files as {"tree", "left_out"}, or None if this isn't a Git project with a commit.

    left_out: files with keys, and very big ones. Nothing about them is kept, so they can't be undone either."""
    with suppress(ValueError, OSError), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        index = Path(folder, "index")  # our own list of staged files
        left_out = [file["name"] for file in find_unsafe_files(project)]
        real_index = Path(project) / git(project, "rev-parse", "--git-path", "index")
        if real_index.exists():
            shutil.copy(real_index, index)  # Git then knows what hasn't changed, which is much faster
        git(project, "read-tree", "--reset", "HEAD", index=index)
        git(project, "-c", "core.safecrlf=false", "add", "--all", "--", ":/", *[f":(top,exclude,literal){name}" for name in left_out], index=index)
        return {"tree": git(project, "write-tree", index=index), "left_out": left_out}
    return None


def list_changes(project, before, after):
    """[{"name", "plus", "minus"}] for each file that is different in these two snapshots. The names start at the top of the repository."""
    said = run_git(project, "diff-tree", "-r", "-z", "--numstat", "--no-renames", before["tree"], after["tree"]) or ""
    left_out, files = {*before["left_out"], *after["left_out"]}, []
    for line in filter(None, said.split("\0")):
        plus, minus, name = line.split("\t", 2)
        if name not in left_out and not IGNORED_FOLDERS.intersection(Path(name).parts):
            files.append({"name": name, "plus": int(plus) if plus.isdigit() else 0, "minus": int(minus) if minus.isdigit() else 0})  # "-" for a picture
    return files


def note_changes(project, message_id, before):
    """What the page has to know after an answer, or None if nothing changed."""
    after = before and take_snapshot(project)
    files = list_changes(project, before, after) if after else []
    if not files:
        return None
    return {
        "files": len(files), "plus": sum(file["plus"] for file in files), "minus": sum(file["minus"] for file in files),
        "before": before, "after": after, "is_ours": len(files) <= MOST_FILES and is_from_agent(project, message_id, files, before["tree"], after["tree"]),
    }


# ---------- May it be undone? ----------

def get_top(project):
    return Path(git(project, "rev-parse", "--show-toplevel"))


def read_print(project, tree, name):
    """The fingerprint of this file in a snapshot. "" if it wasn't there."""
    text = run_git(project, "cat-file", "blob", f"{tree}:{name}")
    return "" if text is None else make_print(text)


def is_from_agent(project, message_id, files, before, after):
    """True if each of these files went from edit to edit of the agent without anything in between. Otherwise a person or a program changed it too."""
    edits, top = read_prints(project, message_id), get_top(project)
    for file in files:
        prints = edits.get(name_file(project, top / file["name"])) or [None]
        if not all(prints):
            return False
        chain = [("", read_print(project, before, file["name"])), *prints, (read_print(project, after, file["name"]), "")]
        if any(earlier[1] != later[0] for earlier, later in zip(chain, chain[1:])):
            return False
    return True


def make_patch(project, changed, path):
    """The changes as a file for `git apply`. Git writes it, because a file can have any encoding."""
    names = [file["name"] for file in list_changes(project, changed["before"], changed["after"])]
    git(project, "diff", "--binary", "--full-index", "--no-renames", "--no-ext-diff", "--no-textconv", f"--output={path}", changed["before"]["tree"], changed["after"]["tree"], "--", *[f":(top,literal){name}" for name in names])
    return names


def why_not_undo(project, changed):
    """Why this can't be undone safely, or ""."""
    if not changed.get("is_ours"):
        return "Allnighter can't undo this, because it isn't sure that only the agent changed these files."
    if is_in_the_middle(project):
        return "A merge isn't finished in this project, so nothing can be undone now."
    with tempfile.TemporaryDirectory() as folder:
        try:
            make_patch(project, changed, Path(folder, "patch"))
        except ValueError:  # Git deletes what no commit holds after about two weeks
            return "This is too old to be undone. Git has the old version only if it was committed."
        try:
            git(get_top(project), "apply", "--reverse", "--check", "--whitespace=nowarn", str(Path(folder, "patch")))
        except ValueError:
            return "These lines were changed again since then, so undoing them could lose newer work."
    return ""


def undo_changes(project, changed, title):
    """Take exactly these changes back. If they were committed, that is a commit too, so nothing disappears from the history. Returns what to tell."""
    if problem := why_not_undo(project, changed):
        raise ValueError(problem)
    top = get_top(project)
    with tempfile.TemporaryDirectory() as folder:
        names = make_patch(project, changed, Path(folder, "patch"))
        places = [f":(top,literal){name}" for name in names]
        was_committed = not git(top, "status", "--porcelain", "--untracked-files=all", "--", *places)
        git(top, "apply", "--reverse", "--whitespace=nowarn", str(Path(folder, "patch")))
    if not was_committed:  # then the files hold other changes too, which nobody asked us to commit
        return "Undone. The files are as they were before this message."
    try:
        git(top, "add", "--all", "--", *places)
        git(top, "commit", "--quiet", "-m", f"Undo: {title}", "--", *places)
    except ValueError:  # Git has no name for the author, or a check of the project refuses the commit
        return "The files are as they were before this message, but Git didn't commit that. Commit it yourself."
    return "Undone, and saved as a commit."


# ---------- For the page ----------

def describe_changes(project, changed):
    """Each file with its lines, and why there is no "Undo"."""
    before, after = changed["before"], changed["after"]
    files = list_changes(project, before, after)
    shown = [{**file, **show_lines(project, file["name"], before["tree"], after["tree"])} for file in files[:MOST_FILES]]
    return {"files": shown, "more": len(files) - len(shown), "problem": why_not_undo(project, changed)}


def show_lines(project, name, before, after):
    said = run_git(project, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", before, after, "--", f":(top,literal){name}") or ""
    lines, is_inside = [], False
    for line in said.split("\n"):
        if line.startswith("@@"):
            lines += ["@@"] if is_inside else []
            is_inside = True
        elif is_inside and line[:1] in ("+", "-", " "):  # Git's note about a missing line end begins with a backslash
            lines.append(line.rstrip("\r"))
    return {"is_new": "\nnew file mode" in said, "is_gone": "\ndeleted file mode" in said, "is_picture": "\nBinary files" in said, **{key: value for key, value in describe_lines(name, lines).items() if key in ("lines", "more", "secret")}}
