"""A bare Git repository stands in for GitHub, and each folder is one person's laptop."""
import hashlib
import subprocess

import pytest

from lobby.code_version import get_code_version
from lobby.safe_files import find_unsafe_files
from lobby.setup_project import turn_on
from lobby.team_save import (
    claim_work, delete_my_saves, fetch_team, git, list_saves, save_work, send_work, take_work,
)

HANDOFF = {"goal": "Add login", "text": "GOAL\n  Add login\n", "agent": "claude", "branch": "main",
           "code_version": "", "unpushed": True}


def run_git(folder, *arguments):
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    subprocess.run(["git", *identity, *arguments], cwd=folder, check=True, capture_output=True)


@pytest.fixture
def github(tmp_path):
    """The project's repository and the team's private one."""
    for name in ("project.git", "team.git"):
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(tmp_path / name)], check=True)
    return {"project": str(tmp_path / "project.git"), "team": str(tmp_path / "team.git")}


@pytest.fixture
def krish(tmp_path, github):
    folder = tmp_path / "krish"
    run_git(tmp_path, "clone", "-q", github["project"], "krish")
    run_git(folder, "switch", "-q", "-c", "main")
    (folder / "app.py").write_text("def login():\n    return None\n")
    (folder / "old.py").write_text("x = 1\n")
    (folder / ".gitignore").write_text("ignored.txt\n")
    run_git(folder, "add", "-A")
    run_git(folder, "commit", "-qm", "first")
    run_git(folder, "push", "-q", "-u", "origin", "main")
    turn_on(folder, ["pytest"], [])
    return folder


@pytest.fixture
def asha(tmp_path, github, krish):
    run_git(tmp_path, "clone", "-q", github["project"], "asha")
    turn_on(tmp_path / "asha", ["pytest"], [])
    return tmp_path / "asha"


def work_halfway(folder):
    """Edited, new, staged and deleted files, and a commit that was never pushed."""
    (folder / "committed.py").write_text("done = True\n")
    run_git(folder, "add", "committed.py")
    run_git(folder, "commit", "-qm", "not pushed yet")
    (folder / "app.py").write_text("def login():\n    return 'half'\n")
    (folder / "new folder").mkdir()
    (folder / "new folder" / "new é.py").write_text("new = 1\n", encoding="utf-8")
    (folder / "staged.py").write_text("staged = 1\n")
    run_git(folder, "add", "staged.py")
    (folder / "old.py").unlink()


def look_at(folder):
    """Everything about a folder that Lobby must not change."""
    files = {
        str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*")
        if path.is_file() and ".git" not in path.parts and ".lobby" not in path.parts
    }
    index = hashlib.sha256((folder / ".git" / "index").read_bytes()).hexdigest()
    return git(folder, "rev-parse", "HEAD"), git(folder, "branch", "--show-current"), index, git(folder, "stash", "list"), files


def share(folder, github, me="krish", task=12, **extra):
    save_work(folder, me, task, {**HANDOFF, **extra})
    send_work(folder, github["team"], me, task)


def files_in_team_repository(github):
    """Every file name and every text that ever reached the team's repository."""
    ids = git(github["team"], "rev-list", "--all", "--objects")
    texts = [git(github["team"], "cat-file", "-p", line.split()[0]) for line in ids.splitlines()]
    return ids + "\n".join(texts)


# ---------- What may leave the laptop ----------

@pytest.mark.parametrize("name", [".env", ".env.local", "config/.env.production", "server.pem", "private.key", "id_rsa", "id_ed25519"])
def test_secret_files_stay_even_if_git_does_not_ignore_them(krish, name):
    (krish / name).parent.mkdir(exist_ok=True)
    (krish / name).write_text("hello")
    assert [file["name"] for file in find_unsafe_files(krish)] == [name]


@pytest.mark.parametrize("text", [
    "KEY = 'sk-" + "a" * 30 + "'",
    "url = 'postgres://aman:hunter2@db.example.com/shop'",
    "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----",
])
def test_files_that_contain_a_secret_stay(krish, text):
    (krish / "settings.py").write_text(text)
    assert find_unsafe_files(krish) == [{"name": "settings.py", "why": "contains a key or password"}]


def test_very_large_files_stay(krish):
    (krish / "video.bin").write_bytes(b"0" * (6 * 1024 * 1024))
    assert find_unsafe_files(krish) == [{"name": "video.bin", "why": "larger than 5 MB"}]


@pytest.mark.parametrize("name, text", [
    (".env.example", "KEY=your-key-here"),
    ("login.py", 'password = form["password"]\ntoken = make_token(user)\n'),
    ("keyboard.py", "key = event.key"),
])
def test_normal_code_about_passwords_travels(krish, name, text):
    (krish / name).write_text(text)
    assert find_unsafe_files(krish) == []


def test_no_secret_reaches_the_team_repository(krish, github):
    work_halfway(krish)
    (krish / ".env").write_text("SECRET=hunter-one")
    (krish / "server.pem").write_text("hunter-two")
    (krish / "ignored.txt").write_text("hunter-three")
    (krish / "app.py").write_text("url = 'mysql://root:hunter-four@db/shop'")
    share(krish, github)

    everything = files_in_team_repository(github)
    assert "hunter-" not in everything
    assert "staged = 1" in everything  # the normal work did arrive


@pytest.mark.parametrize("name, text", [("notes.txt", "sk-" + "b" * 30), (".env", "SECRET=1")])
def test_a_secret_in_an_unpushed_commit_stops_everything(krish, github, name, text):
    (krish / name).write_text(text)
    run_git(krish, "add", "-f", name)
    run_git(krish, "commit", "-qm", "oops")
    run_git(krish, "rm", "-q", "--cached", name)
    (krish / name).unlink()
    save_work(krish, "krish", 12, HANDOFF)

    with pytest.raises(ValueError, match="A commit you haven't pushed contains a secret"):
        send_work(krish, github["team"], "krish", 12)
    assert git(github["team"], "for-each-ref") == ""


# ---------- Saving ----------

def test_saving_changes_nothing_on_my_laptop(krish, github):
    work_halfway(krish)
    before = look_at(krish)
    share(krish, github)
    assert look_at(krish) == before


def test_the_work_is_not_a_branch(krish, github):
    share(krish, github)
    assert git(github["team"], "branch", "--list") == ""
    assert "refs/lobby/krish/12" in git(github["team"], "for-each-ref")


def test_two_tasks_do_not_replace_each_other(krish, github):
    share(krish, github, task=12)
    share(krish, github, task=15, goal="Fix the footer")
    fetch_team(krish, github["team"])
    assert {save["task"] for save in list_saves(krish)} == {12, 15}


# ---------- Taking ----------

def test_a_teammate_gets_exactly_my_half_finished_work(krish, asha, github):
    work_halfway(krish)
    share(krish, github, code_version=get_code_version(krish))
    fetch_team(asha, github["team"])

    place = take_work(asha, "krish", 12)

    assert place == asha  # her folder was clean, so she continues right there
    assert git(asha, "branch", "--show-current") == "lobby/krish-12"
    assert (asha / "app.py").read_text() == "def login():\n    return 'half'\n"
    assert (asha / "new folder" / "new é.py").exists()
    assert (asha / "committed.py").exists() and not (asha / "old.py").exists()
    assert "app.py" in git(asha, "status", "--porcelain")  # still uncommitted, like on my laptop
    assert get_code_version(asha) == get_code_version(krish)


def test_her_own_unfinished_work_is_never_touched(krish, asha, github):
    work_halfway(krish)
    share(krish, github)
    fetch_team(asha, github["team"])
    (asha / "app.py").write_text("ASHA IS WORKING HERE")
    (asha / "mine.py").write_text("mine")
    run_git(asha, "add", "mine.py")
    (asha / "draft.txt").write_text("not staged")
    before = look_at(asha)

    place = take_work(asha, "krish", 12)

    assert look_at(asha) == before
    assert place == asha.parent / "asha-krish-12"
    assert (place / "app.py").read_text() == "def login():\n    return 'half'\n"


def test_taking_the_same_work_twice_keeps_both_copies(krish, asha, github):
    share(krish, github)
    fetch_team(asha, github["team"])
    take_work(asha, "krish", 12)
    git(asha, "switch", "-q", "main")
    take_work(asha, "krish", 12)
    assert git(asha, "branch", "--show-current") == "lobby/krish-12-2"


def test_unknown_work_is_explained(asha, github):
    fetch_team(asha, github["team"])
    with pytest.raises(ValueError, match="no saved work from ravi"):
        take_work(asha, "ravi", 3)


def test_only_one_person_can_claim_a_task(krish, asha, github):
    share(krish, github)
    assert claim_work(asha, github["team"], "krish", 12, "asha") == "asha"
    assert claim_work(krish, github["team"], "krish", 12, "ravi") == "asha"
    assert claim_work(asha, github["team"], "krish", 12, "asha") == "asha"  # asking again is fine

    fetch_team(krish, github["team"])
    assert list_saves(krish)[0]["taken_by"] == "asha"


def test_leaving_deletes_only_my_saves(krish, asha, github):
    share(krish, github, me="krish", task=12)
    share(asha, github, me="asha", task=4)
    delete_my_saves(krish, github["team"], "krish")

    fetch_team(asha, github["team"])
    assert [save["person"] for save in list_saves(asha)] == ["asha"]


def test_no_internet_is_an_error_and_not_a_silence(krish):
    save_work(krish, "krish", 12, HANDOFF)
    with pytest.raises(ValueError):
        send_work(krish, str(krish / "nowhere.git"), "krish", 12)


@pytest.mark.parametrize("person", ["../main", "a b", "-x", ""])
def test_strange_names_cannot_leave_their_place(krish, person):
    with pytest.raises(ValueError, match="GitHub name"):
        take_work(krish, person, 1)
