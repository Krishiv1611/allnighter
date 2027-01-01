"""Finished work goes to GitHub by itself. A bare repository stands in for GitHub."""
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from allnighter import autopilot, push
from allnighter.board import get, put, read_board
from allnighter.git_tools import git
from allnighter.hack_commands import describe_waiting, make_step_text, run_done, run_push
from allnighter.hackathon import read_tasks
from allnighter.push import get_newer_work, push_work, take_stuck_push
from allnighter.shared_handoff import has_unshared_code
from tests.helpers import run_git
from tests.test_hackathon import TASK, prepare

KEY = "sk-ant-" + "api03-" + "x" * 40


@pytest.fixture(autouse=True)
def name_for_commits(monkeypatch):
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.com")


def commit(folder, name, text):
    (folder / name).write_text(text)
    run_git(folder, "add", "-f", name)
    run_git(folder, "commit", "-qm", f"change {name}")


def on_github(repositories, branch="main"):
    return git(repositories["project"], "rev-parse", branch)


def test_finished_commits_reach_github(krish, repositories):
    assert push_work(krish, "krish") == ""  # nothing new
    commit(krish, "menu.py", "menu = 1\n")
    commit(krish, "menu.py", "menu = 2\n")
    (krish / "half.py").write_text("not committed\n")
    assert push_work(krish, "krish") == "Pushed 2 commits to the branch main on GitHub."
    assert on_github(repositories) == git(krish, "rev-parse", "HEAD")
    assert "half.py" not in git(repositories["project"], "ls-tree", "--name-only", "main")
    assert push_work(krish, "krish") == ""


def test_a_new_branch_is_pushed_too(krish, repositories):
    run_git(krish, "switch", "-qc", "menu")
    assert push_work(krish, "krish") == ""  # no work on it yet
    commit(krish, "menu.py", "menu = 1\n")
    assert "1 commit to the branch menu" in push_work(krish, "krish")
    assert on_github(repositories, "menu") == git(krish, "rev-parse", "HEAD")
    assert not has_unshared_code(krish) or git(krish, "status", "--porcelain")


@pytest.mark.parametrize("name, text", [("app.py", f"key = '{KEY}'\n"), (".env", "A=1\n")])
def test_a_key_stops_the_push_even_if_a_later_commit_removes_it(krish, repositories, name, text):
    before = on_github(repositories)
    commit(krish, name, text)
    run_git(krish, "rm", "-q", "--cached", name)
    run_git(krish, "commit", "-qm", "remove it")
    said = push_work(krish, "krish")
    assert said.startswith("Not pushed.") and name in said and KEY not in said
    assert on_github(repositories) == before


def test_our_private_plan_is_never_pushed(krish, repositories):
    before = on_github(repositories)
    commit(krish, ".allnighter/plan.md", "secret plan\n")
    assert "private plan" in push_work(krish, "krish")
    run_git(krish, "rm", "-q", "--cached", ".allnighter/plan.md")
    run_git(krish, "commit", "-qm", "remove it")
    assert "private plan" in push_work(krish, "krish")  # the older commit still holds it
    assert on_github(repositories) == before


def test_newer_work_of_a_teammate_is_joined_and_kept(krish, asha, repositories):
    commit(asha, "login.py", "login = 1\n")
    push_work(asha, "asha")
    commit(krish, "menu.py", "menu = 1\n")
    assert "Pushed 1 commit " in push_work(krish, "krish")
    files = git(repositories["project"], "ls-tree", "--name-only", "main").splitlines()
    assert "login.py" in files and "menu.py" in files


def test_a_conflict_changes_nothing_and_the_next_agent_hears_about_it(krish, asha, repositories):
    commit(asha, "app.py", "asha = 1\n")
    push_work(asha, "asha")
    commit(krish, "app.py", "krish = 1\n")
    theirs, ours = on_github(repositories), git(krish, "rev-parse", "HEAD")
    assert "git merge origin/main" in push_work(krish, "krish")
    assert (on_github(repositories), git(krish, "rev-parse", "HEAD")) == (theirs, ours)
    assert not push.is_in_the_middle(krish) and (krish / "app.py").read_text() == "krish = 1\n"

    assert "git merge origin/main" in take_stuck_push(krish, "krish")
    push_work(krish, "krish")  # the agent couldn't solve it
    assert take_stuck_push(krish, "krish") == ""  # so now a person must

    run_git(krish, "merge", "-q", "-X", "ours", "origin/main")
    assert "Pushed" in push_work(krish, "krish") and not get(krish, "push/krish")


def test_an_open_change_in_another_file_does_not_stop_the_exchange(krish, asha, repositories):
    commit(asha, "login.py", "login = 1\n")
    push_work(asha, "asha")
    commit(krish, "menu.py", "menu = 1\n")
    (krish / "app.py").write_text("half = 1\n")
    assert "Pushed 1 commit " in push_work(krish, "krish")
    assert (krish / "app.py").read_text() == "half = 1\n" and (krish / "login.py").exists()
    assert "app.py" in git(krish, "diff", "--name-only")  # still only here, and not committed for them


def test_newer_work_waits_for_an_open_change_in_the_same_file(krish, asha, repositories):
    commit(asha, "app.py", "asha = 1\n")
    push_work(asha, "asha")
    commit(krish, "menu.py", "menu = 1\n")
    (krish / "app.py").write_text("half = 1\n")
    assert "aren't committed" in push_work(krish, "krish") and "Commit those first" in take_stuck_push(krish, "krish")
    assert (krish / "app.py").read_text() == "half = 1\n" and not push.is_in_the_middle(krish)

    commit(krish, "app.py", "half = 1\n")  # the agent did a part of it, so another one gets a try
    assert "git merge origin/main" in push_work(krish, "krish") and take_stuck_push(krish, "krish")


@pytest.mark.parametrize("line", ["Authorization: Bearer YOUR_SIGNING_API_KEY", "Authorization: Bearer your-api-key-goes-here", "SIGNING_API_KEY=your-key-here", "Bearer $SIGNING_API_KEY"])
def test_a_placeholder_in_the_readme_is_no_key(krish, repositories, line):
    commit(krish, "README.md", f"Set your key first:\n{line}\n")
    assert "Pushed 1 commit " in push_work(krish, "krish")


def test_somebody_who_was_quicker_is_no_problem(krish, asha, repositories, monkeypatch):
    commit(krish, "menu.py", "menu = 1\n")
    commit(asha, "login.py", "login = 1\n")
    real, calls = push.join_newer_work, []

    def join(*arguments):
        real(*arguments)
        if not calls:
            calls.append(1)
            run_git(asha, "push", "-q", "origin", "main")  # right between our look and our push

    monkeypatch.setattr(push, "join_newer_work", join)
    assert "Pushed 1 commit " in push_work(krish, "krish")
    assert {"login.py", "menu.py"} <= set(git(repositories["project"], "ls-tree", "--name-only", "main").splitlines())


def test_nothing_is_pushed_without_a_repository_or_a_branch_or_in_a_merge(krish, asha):
    commit(krish, "menu.py", "menu = 1\n")
    (krish / ".git" / "MERGE_HEAD").write_text(git(krish, "rev-parse", "HEAD"))
    assert "isn't finished" in push_work(krish, "krish")
    (krish / ".git" / "MERGE_HEAD").unlink()
    run_git(krish, "switch", "-q", "--detach")
    assert push_work(krish, "krish") == ""
    run_git(asha, "remote", "remove", "origin")
    commit(asha, "menu.py", "menu = 1\n")
    assert push_work(asha, "asha") == ""


def test_a_push_that_fails_is_told_and_forgotten_once_it_works(krish, repositories, tmp_path):
    commit(krish, "menu.py", "menu = 1\n")
    (tmp_path / "project.git").rename(tmp_path / "away.git")
    assert push_work(krish, "krish").startswith("Not pushed.") and get(krish, "push/krish")["problem"]
    assert take_stuck_push(krish, "krish") == ""  # no agent can bring GitHub back
    (tmp_path / "away.git").rename(tmp_path / "project.git")
    assert push_work(krish, "krish").startswith("Pushed") and not get(krish, "push/krish")


def test_done_pushes_and_what_stops_it_becomes_the_next_step(krish, repositories, capsys):
    prepare(krish, TASK, {**TASK, "title": "second"})
    commit(krish, "app.py", "x = 1\n")
    first = next(name for name, task in read_tasks(read_board(krish)).items() if task["title"] == TASK["title"])
    run_done(krish, SimpleNamespace(task=first, result="it works", unsure=""))
    assert "Pushed 1 commit" in capsys.readouterr().out

    commit(krish, "app.py", f"key = '{KEY}'\n")
    push_work(krish, "me")
    assert "The newest commits aren't on GitHub yet. app.py" in describe_waiting(krish)
    text = make_step_text(krish, "claude")
    assert text.startswith("STEP: Get our newest commits onto GitHub") and "app.py in a new commit holds a key" in text and "second" not in text
    assert "Get our newest commits" not in make_step_text(krish, "claude")


def test_the_loop_pushes_what_an_agent_committed(krish, repositories, monkeypatch, capsys):
    prepare(krish, TASK)

    def work(*_):
        commit(krish, "app.py", "x = 1\n")
        return {"tokens": 1, "answer": "ok", "out_of_usage": False}

    monkeypatch.setattr(autopilot, "run_agent", work)
    autopilot.run(krish, ["claude"], "me", 1, 1, 1000)
    assert "Pushed 1 commit" in capsys.readouterr().out and on_github(repositories) == git(krish, "rev-parse", "HEAD")


def test_a_person_can_turn_it_off(krish, repositories, capsys):
    before = on_github(repositories)
    commit(krish, "menu.py", "menu = 1\n")
    run_push(krish, SimpleNamespace(on=False, off=True, late=False))
    assert push_work(krish, "krish") == "" and on_github(repositories) == before
    with pytest.raises(ValueError, match="the user pushes"):
        run_push(krish, SimpleNamespace(on=False, off=False, late=False))
    run_push(krish, SimpleNamespace(on=True, off=False, late=False))
    run_push(krish, SimpleNamespace(on=False, off=False, late=False))
    assert "Pushed 1 commit" in capsys.readouterr().out and on_github(repositories) != before


def test_a_step_begins_with_the_newest_work_of_teammates(krish, asha):
    commit(asha, "login.py", "login = 1\n")
    push_work(asha, "asha")
    (krish / "app.py").write_text("half done\n")
    get_newer_work(krish)
    assert (krish / "login.py").exists() and (krish / "app.py").read_text() == "half done\n"

    commit(asha, "app.py", "asha = 1\n")
    push_work(asha, "asha")
    before = git(krish, "rev-parse", "HEAD")
    get_newer_work(krish)  # it would overwrite the half-done file
    assert git(krish, "rev-parse", "HEAD") == before and (krish / "app.py").read_text() == "half done\n"


def test_work_on_another_branch_is_joined_into_main(krish, asha, repositories):
    run_git(krish, "switch", "-qc", "menu")
    commit(krish, "menu.py", "menu = 1\n")
    commit(asha, "login.py", "login = 1\n")
    push_work(asha, "asha")
    assert push_work(krish, "krish") == "Pushed 1 commit to the branch menu and into main on GitHub."
    assert on_github(repositories) == on_github(repositories, "menu") == git(krish, "rev-parse", "HEAD")
    assert {"menu.py", "login.py"} <= set(git(repositories["project"], "ls-tree", "--name-only", "main").splitlines())
    assert push_work(krish, "krish") == "" and git(krish, "branch", "--show-current").strip() == "menu"


def test_a_clash_with_main_pushes_nothing_and_names_main(krish, asha, repositories):
    commit(asha, "app.py", "asha = 1\n")
    push_work(asha, "asha")
    run_git(krish, "switch", "-qc", "menu")
    commit(krish, "app.py", "krish = 1\n")
    before = on_github(repositories)
    assert "git merge origin/main" in push_work(krish, "krish")
    assert on_github(repositories) == before and "origin/main" in take_stuck_push(krish, "krish")


def test_a_protected_main_still_gets_the_branch_and_a_person_hears_why(krish, repositories):
    hook = Path(repositories["project"], "hooks", "update")
    hook.write_text('#!/bin/sh\n[ "$1" != refs/heads/main ]\n', newline="\n")
    hook.chmod(0o755)
    prepare(krish)
    run_git(krish, "switch", "-qc", "menu")
    commit(krish, "menu.py", "menu = 1\n")
    before = on_github(repositories)
    said = push_work(krish, "krish")
    assert "pull request" in said and not said.startswith("Not pushed")
    assert on_github(repositories, "menu") == git(krish, "rev-parse", "HEAD") and on_github(repositories) == before
    assert "aren't in main yet" in describe_waiting(krish)


def test_after_the_deadline_a_pushed_branch_does_not_slip_into_main(krish, repositories):
    run_git(krish, "switch", "-qc", "menu")
    commit(krish, "menu.py", "menu = 1\n")
    run_git(krish, "push", "-q", "origin", "menu")
    prepare(krish)
    put(krish, "brief", {**get(krish, "brief"), "deadline_time": time.time() - 60})
    before = on_github(repositories)
    assert "deadline has passed" in push_work(krish, "krish") and on_github(repositories) == before
