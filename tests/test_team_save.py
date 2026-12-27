"""A bare Git repository stands in for GitHub, and each folder is one person's laptop."""
import pytest

from allnighter.code_version import get_code_version
from allnighter.git_tools import git
from allnighter.safe_files import find_unsafe_files
from allnighter.team_save import (
    claim_work, delete_my_saves, fetch_team, list_saves, save_work, send_work, take_work,
)
from tests.helpers import look_at, run_git, work_halfway

HANDOFF = {"goal": "Add login", "text": "GOAL\n  Add login\n", "agent": "claude", "branch": "main",
           "code_version": "", "unpushed": True}


def share(folder, repositories, me="krish", task=12, **extra):
    save_work(folder, me, task, {**HANDOFF, **extra})
    send_work(folder, repositories["team"], me, task)


def files_in_team_repository(repositories):
    """Every file name and every text that ever reached the team's repository."""
    ids = git(repositories["team"], "rev-list", "--all", "--objects")
    texts = [git(repositories["team"], "cat-file", "-p", line.split()[0]) for line in ids.splitlines()]
    return ids + "\n".join(texts)


# ---------- What may leave the laptop ----------

@pytest.mark.parametrize("name", [".env", ".env.local", "config/.env.production", "server.pem", "private.key", "id_rsa", "id_ed25519",
    ".envrc", ".env-prod", ".env_local", "prod.env", "id_rsa_old", ".streamlit/secrets.toml", "credentials.json",
])
def test_secret_files_stay_even_if_git_does_not_ignore_them(krish, name):
    (krish / name).parent.mkdir(exist_ok=True)
    (krish / name).write_text("hello")
    assert [file["name"] for file in find_unsafe_files(krish)] == [name]


@pytest.mark.parametrize("text", [
    "KEY = 'sk-" + "a" * 30 + "'",
    "url = 'postgres://aman:hunter2@db.example.com/shop'",
    "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----",
    "//registry.npmjs.org/:_authToken=abc123def456",
])
def test_files_that_contain_a_secret_stay(krish, text):
    (krish / "settings.py").write_text(text)
    assert find_unsafe_files(krish) == [{"name": "settings.py", "why": "contains a key or password"}]


def test_a_key_in_a_file_from_powershell_stays(krish):
    # PowerShell's > writes UTF-16, which has an invisible character between the letters.
    (krish / "notes.txt").write_text("sk-" + "c" * 30, encoding="utf-16")
    assert find_unsafe_files(krish) == [{"name": "notes.txt", "why": "contains a key or password"}]


def test_very_large_files_stay(krish):
    (krish / "video.bin").write_bytes(b"0" * (6 * 1024 * 1024))
    assert find_unsafe_files(krish) == [{"name": "video.bin", "why": "larger than 5 MB"}]


@pytest.mark.parametrize("name, text", [
    (".env.example", "KEY=your-key-here"),
    ("login.py", 'password = form["password"]\ntoken = make_token(user)\n'),
    ("keyboard.py", "key = event.key"),
    ("id_rsa.pub", "ssh-ed25519 AAAA"),
    (".env.local.example", "KEY=your-key-here"),
    (".npmrc", "save-exact=true"),
    ("package.json", '{"name": "task-management-dashboard"}'),
    ("docker-compose.yml", "url: postgres://postgres:postgres@db:5432/shop"),
    ("database.py", "url = 'postgres://postgres:postgres@localhost:5432/shop'"),
])
def test_normal_code_about_passwords_travels(krish, name, text):
    (krish / name).write_text(text)
    assert find_unsafe_files(krish) == []


def test_no_secret_reaches_the_team_repository(krish, repositories):
    work_halfway(krish)
    (krish / ".env").write_text("SECRET=hunter-one")
    (krish / "server.pem").write_text("hunter-two")
    (krish / "ignored.txt").write_text("hunter-three")
    (krish / "app.py").write_text("url = 'mysql://root:hunter-four@db/shop'")
    share(krish, repositories)

    everything = files_in_team_repository(repositories)
    assert "hunter-" not in everything
    assert "staged = 1" in everything  # the normal work did arrive


@pytest.mark.parametrize("name, text", [("notes.txt", "sk-" + "b" * 30), (".env", "SECRET=1")])
def test_a_secret_in_an_unpushed_commit_stops_everything(krish, repositories, name, text):
    (krish / name).write_text(text)
    run_git(krish, "add", "-f", name)
    run_git(krish, "commit", "-qm", "oops")
    run_git(krish, "rm", "-q", "--cached", name)
    (krish / name).unlink()
    save_work(krish, "krish", 12, HANDOFF)

    with pytest.raises(ValueError, match=f"contains a secret in {name}"):
        send_work(krish, repositories["team"], "krish", 12)
    assert git(repositories["team"], "for-each-ref") == ""


def test_a_secret_in_a_commit_message_stops_everything(krish, repositories):
    run_git(krish, "commit", "-q", "--allow-empty", "-m", "a normal title", "-m", "try sk-" + "e" * 30)
    save_work(krish, "krish", 12, HANDOFF)
    with pytest.raises(ValueError, match="contains a secret in its message"):
        send_work(krish, repositories["team"], "krish", 12)


def test_a_secret_after_an_old_mac_line_ending_is_found(krish, repositories):
    (krish / "notes.txt").write_bytes(b"hello\rsk-" + b"f" * 30 + b"\r")
    run_git(krish, "add", "notes.txt")
    run_git(krish, "commit", "-qm", "notes")
    save_work(krish, "krish", 12, HANDOFF)
    with pytest.raises(ValueError, match="contains a secret in notes.txt"):
        send_work(krish, repositories["team"], "krish", 12)


def test_a_secret_inside_a_merge_commit_stops_everything(krish, repositories):
    run_git(krish, "switch", "-q", "-c", "other")
    (krish / "other.py").write_text("")
    run_git(krish, "add", "other.py")
    run_git(krish, "commit", "-qm", "other")
    run_git(krish, "switch", "-q", "main")
    run_git(krish, "merge", "-q", "--no-ff", "--no-commit", "other")
    (krish / "notes.txt").write_text("sk-" + "d" * 30, encoding="utf-16")  # added while merging
    run_git(krish, "add", "notes.txt")
    run_git(krish, "commit", "-qm", "merge")
    save_work(krish, "krish", 12, HANDOFF)

    with pytest.raises(ValueError, match="contains a secret in notes.txt"):
        send_work(krish, repositories["team"], "krish", 12)


# ---------- Saving ----------

def test_saving_changes_nothing_on_my_laptop(krish, repositories):
    work_halfway(krish)
    before = look_at(krish)
    share(krish, repositories)
    assert look_at(krish) == before


def test_the_work_is_not_a_branch(krish, repositories):
    share(krish, repositories)
    assert git(repositories["team"], "branch", "--list") == ""
    assert "refs/allnighter/krish/12" in git(repositories["team"], "for-each-ref")


def test_two_tasks_do_not_replace_each_other(krish, repositories):
    share(krish, repositories, task=12)
    share(krish, repositories, task=15, goal="Fix the footer")
    fetch_team(krish, repositories["team"])
    assert {save["task"] for save in list_saves(krish)} == {12, 15}


# ---------- Taking ----------

def test_a_teammate_gets_exactly_my_half_finished_work(krish, asha, repositories):
    work_halfway(krish)
    share(krish, repositories, code_version=get_code_version(krish))
    fetch_team(asha, repositories["team"])

    place = take_work(asha, "krish", 12)

    assert place == asha  # her folder was clean, so she continues right there
    assert git(asha, "branch", "--show-current") == "allnighter/krish-12"
    assert (asha / "app.py").read_text() == "def login():\n    return 'half'\n"
    assert (asha / "new folder" / "new é.py").exists()
    assert (asha / "committed.py").exists() and not (asha / "old.py").exists()
    assert "app.py" in git(asha, "status", "--porcelain")  # still uncommitted, like on my laptop
    assert get_code_version(asha) == get_code_version(krish)


def test_her_own_unfinished_work_is_never_touched(krish, asha, repositories):
    work_halfway(krish)
    share(krish, repositories)
    fetch_team(asha, repositories["team"])
    (asha / "app.py").write_text("ASHA IS WORKING HERE")
    (asha / "mine.py").write_text("mine")
    run_git(asha, "add", "mine.py")
    (asha / "draft.txt").write_text("not staged")
    before = look_at(asha)

    place = take_work(asha, "krish", 12)

    assert look_at(asha) == before
    assert place == asha.parent / "asha-krish-12"
    assert (place / "app.py").read_text() == "def login():\n    return 'half'\n"


def test_her_ignored_files_are_never_replaced(krish, asha, repositories):
    (krish / ".gitignore").write_text("")  # Krish stopped ignoring this file, so it is saved
    (krish / "ignored.txt").write_text("from krish")
    share(krish, repositories)
    fetch_team(asha, repositories["team"])
    (asha / "ignored.txt").write_text("HERS")

    place = take_work(asha, "krish", 12)

    assert (asha / "ignored.txt").read_text() == "HERS"
    assert place != asha and (place / "ignored.txt").read_text() == "from krish"


def test_a_save_that_allnighter_did_not_write_is_skipped(krish, repositories):
    share(krish, repositories)
    git(krish, "push", "-q", repositories["team"], "HEAD:refs/allnighter/ravi/5")
    fetch_team(krish, repositories["team"])
    assert [save["person"] for save in list_saves(krish)] == ["krish"]


def test_taking_the_same_work_twice_keeps_both_copies(krish, asha, repositories):
    share(krish, repositories)
    fetch_team(asha, repositories["team"])
    take_work(asha, "krish", 12)
    git(asha, "switch", "-q", "main")
    take_work(asha, "krish", 12)
    assert git(asha, "branch", "--show-current") == "allnighter/krish-12-2"


def test_unknown_work_is_explained(asha, repositories):
    fetch_team(asha, repositories["team"])
    with pytest.raises(ValueError, match="no saved work from ravi"):
        take_work(asha, "ravi", 3)


def test_only_one_person_can_claim_a_task(krish, asha, repositories):
    share(krish, repositories)
    assert claim_work(asha, repositories["team"], "krish", 12, "asha") == "asha"
    assert claim_work(krish, repositories["team"], "krish", 12, "ravi") == "asha"
    assert claim_work(asha, repositories["team"], "krish", 12, "asha") == "asha"  # asking again is fine

    fetch_team(krish, repositories["team"])
    assert list_saves(krish)[0]["taken_by"] == "asha"


def test_leaving_deletes_only_my_saves(krish, asha, repositories):
    share(krish, repositories, me="krish", task=12)
    share(asha, repositories, me="asha", task=4)
    delete_my_saves(krish, repositories["team"], "krish")

    fetch_team(asha, repositories["team"])
    assert [save["person"] for save in list_saves(asha)] == ["asha"]


def test_no_internet_is_an_error_and_not_a_silence(krish):
    save_work(krish, "krish", 12, HANDOFF)
    with pytest.raises(ValueError):
        send_work(krish, str(krish / "nowhere.git"), "krish", 12)


@pytest.mark.parametrize("person", ["../main", "a b", "-x", ""])
def test_strange_names_cannot_leave_their_place(krish, person):
    with pytest.raises(ValueError, match="GitHub name"):
        take_work(krish, person, 1)
