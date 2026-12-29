"""Two people change the same project. Git really saves and compares; local repositories stand in for GitHub."""
import json
import time
from pathlib import Path

import pytest

from allnighter import push, team_sync, together
from allnighter.board import put, read_board, read_rows
from allnighter.people import describe_people, describe_team_now, say_doing
from allnighter.push import push_work
from allnighter.settings import read_settings, write_settings
from allnighter.storage import read_events
from allnighter.tasks import find_tasks
from allnighter.team_save import claim_work, list_saves, make_commit
from allnighter.team_sync import allnighter_file, fetch_everything, has_unsaved_changes, read_state, read_team, save_for_team
from allnighter.together import describe_together, read_theirs
from tests.helpers import record, run_git, run_hook
from tests.test_team import api, both_in_team, join  # noqa: F401 (fixtures)

REAL_MESSAGES = Path(__file__).parent / "real_messages"
MENU = "".join(f"line {number}\n" for number in range(1, 21))


@pytest.fixture
def menu(both_in_team):  # noqa: F811
    """Both have the same file with 20 lines."""
    krish, asha = both_in_team
    (krish / "menu.py").write_text(MENU)
    run_git(krish, "add", "-A")
    run_git(krish, "commit", "-qm", "menu")
    run_git(krish, "push", "-q", "origin", "HEAD:main")
    run_git(asha, "pull", "-q", "origin", "main")
    return krish, asha


def change(folder, line, text, name="menu.py"):
    path = folder / name
    path.write_text(path.read_text().replace(f"line {line}\n", f"{text}\n"))


def find_clashes(folder):
    """The same as the page."""
    return [clash for clash in together.find_clashes(folder) if together.is_real(folder, clash)]


def share(folder, *others):
    """What the background programs do after a while."""
    assert save_for_team(folder), read_state(folder)["problem"]
    for other in others:
        fetch_everything(other)


# ---------- Noticing it ----------

def test_the_same_lines_are_noticed_before_anybody_commits(menu):
    krish, asha = menu
    change(krish, 5, "krish")
    share(krish, asha)
    assert find_clashes(asha) == []  # she hasn't changed anything
    change(asha, 5, "asha")
    [clash] = find_clashes(asha)
    assert (clash["person"], clash["file"], clash["first"], clash["last"], clash["we_began"]) == ("krish", "menu.py", 5, 5, False)


def test_other_lines_of_the_same_file_are_no_alarm(menu):
    krish, asha = menu
    change(krish, 5, "krish")
    share(krish, asha)
    change(asha, 7, "asha")
    assert find_clashes(asha) == []
    change(asha, 6, "asha")  # Git can't join lines that touch either
    assert len(find_clashes(asha)) == 1


def test_the_same_change_twice_is_no_alarm(menu):
    krish, asha = menu
    change(krish, 5, "both")
    share(krish, asha)
    change(asha, 5, "both")
    assert find_clashes(asha) == []


def test_two_new_files_with_one_name_and_a_file_that_is_gone(menu):
    krish, asha = menu
    (krish / "photo é.py").write_text("krish = 1\n", encoding="utf-8")
    (krish / "menu.py").unlink()
    share(krish, asha)
    (asha / "photo é.py").write_text("krish = 1\n", encoding="utf-8")
    assert find_clashes(asha) == []  # the same file
    (asha / "photo é.py").write_text("asha = 1\n", encoding="utf-8")
    change(asha, 5, "asha")
    assert {clash["file"] for clash in find_clashes(asha)} == {"photo é.py", "menu.py"}


def test_committed_work_that_is_not_pushed_counts_and_goes_first(menu):
    krish, asha = menu
    change(krish, 5, "krish")
    run_git(krish, "commit", "-qam", "not pushed")
    change(asha, 5, "asha")
    share(asha, krish)
    share(krish, asha)
    assert [clash["we_began"] for clash in find_clashes(asha)] == [False]
    assert [clash["we_began"] for clash in find_clashes(krish)] == [True]


def test_exactly_one_of_two_is_told(menu):
    krish, asha = menu
    change(krish, 5, "krish")
    share(krish)
    time.sleep(0.05)
    change(asha, 5, "asha")
    share(asha, krish, asha)
    assert [clash["we_began"] for clash in find_clashes(krish)] == [True]
    assert [clash["we_began"] for clash in find_clashes(asha)] == [False]


def test_changes_by_hand_are_shared_too(menu):
    krish, asha = menu
    share(krish)
    assert not has_unsaved_changes(krish)
    change(krish, 5, "typed without an agent")
    assert has_unsaved_changes(krish)
    share(krish, asha)
    assert not has_unsaved_changes(krish)
    [theirs] = read_theirs(asha)
    assert theirs["person"] == "krish" and theirs["agent"] == "" and list(theirs["files"]) == ["menu.py"]
    assert list_saves(asha) == []  # it is no task that somebody could take over
    run_git(krish, "checkout", "menu.py")
    share(krish, asha)
    assert read_theirs(asha)[0]["files"] == {}  # taken back


# ---------- No false alarms ----------

def test_work_that_we_have_joined_is_no_alarm_although_their_save_is_old(menu):
    krish, asha = menu
    change(krish, 5, "krish")
    share(krish, asha)  # then he commits in a terminal and closes his laptop, so this save stays the last one
    run_git(krish, "commit", "-qam", "done")
    run_git(krish, "push", "-q", "origin", "HEAD:main")
    run_git(asha, "pull", "-q", "origin", "main")
    change(asha, 5, "x")
    (asha / "menu.py").write_text((asha / "menu.py").read_text().replace("krish\n", "krish and asha\n"))
    assert find_clashes(asha) == []


def test_nobody_is_warned_in_the_middle_of_a_merge(menu):
    krish, asha = menu
    change(krish, 5, "krish")
    run_git(krish, "commit", "-qam", "done")
    run_git(krish, "push", "-q", "origin", "HEAD:main")
    share(krish, asha)
    change(asha, 5, "asha")
    run_git(asha, "commit", "-qam", "mine")
    assert len(find_clashes(asha)) == 1
    run_git(asha, "fetch", "-q", "origin")
    with pytest.raises(Exception):
        run_git(asha, "merge", "origin/main")
    assert find_clashes(asha) == []


def test_work_that_we_took_over_is_no_alarm(menu, repositories):
    krish, asha = menu
    task = record(krish, "prompt", "Change the menu", session="k1")
    record(krish, "edit", "menu.py", session="k1")
    change(krish, 5, "krish")
    share(krish, asha)
    change(asha, 5, "asha")
    assert len(find_clashes(asha)) == 1
    claim_work(asha, repositories["team"], "krish", task, "asha")
    fetch_everything(asha)
    assert find_clashes(asha) == []


@pytest.mark.parametrize("damage", ["half a file", "no file", "an old save", "a commit that is gone", "another history"])
def test_old_broken_and_missing_saves_give_no_alarm_and_no_error(menu, repositories, damage):
    krish, asha = menu
    change(krish, 5, "krish")
    share(krish, asha)
    change(asha, 5, "asha")
    path = allnighter_file(asha, "theirs.json")
    if damage == "half a file":
        path.write_text(path.read_text()[:50])
    elif damage == "no file":
        path.unlink()
    elif damage == "a commit that is gone":
        path.write_text(path.read_text().replace(read_theirs(asha)[0]["base"], "0" * 40))
    else:
        then = time.time() - (2 * 24 * 3600 if damage == "an old save" else 0)
        commit = make_commit(krish, "krish", "HEAD^{tree}", f"Allnighter save: task 1\n\n{json.dumps({'goal': 'x', 'text': 'x', 'saved': then, 'last_active': then})}")
        run_git(krish, "push", "-q", "--force", repositories["team"], f"{commit}:refs/allnighter/krish/1", *(f":{name}" for name in ["refs/allnighter/krish/now-" + team_sync.my_place(krish, "krish").split("/")[1]]))
        fetch_everything(asha)
    assert find_clashes(asha) == []
    assert edit_message(asha, "claude") == ""


# ---------- Telling the agent at the moment of its edit ----------

def edit_message(folder, agent, name="menu.py", session="a1"):
    """Send this agent's real message about an edit. Antigravity hears us only before its next call of the model."""
    lines = [json.loads(line) for line in (REAL_MESSAGES / f"{agent}.jsonl").read_text(encoding="utf-8").splitlines()]
    data = next(line["data"] for line in lines if line["event"] == "PostToolUse" and any(tool in json.dumps(line["data"]) for tool in ('"Write"', '"apply_patch"', '"edit_file"')))
    text = json.dumps(data).replace("tokens.py" if agent != "claude" else "notes_claude.txt", name).replace(json.dumps("D:\\projects\\lobby\\playground\\")[1:-1], json.dumps(str(folder) + "\\" if "\\" in str(folder) else str(folder) + "/")[1:-1])
    data = {**json.loads(text), "session_id": session, "conversationId": session, "cwd": str(folder)}
    answer = run_hook(folder, agent, "PostToolUse", data)
    if agent == "antigravity":
        assert json.loads(answer) == {}
        answer = run_hook(folder, agent, "PreInvocation", {"conversationId": session, "invocationNum": 4, "lastUserInput": "x"})
        return "".join(step["systemMessage"]["systemMessage"] for step in json.loads(answer).get("injectSteps", []))
    return json.loads(answer)["hookSpecificOutput"]["additionalContext"] if answer else ""


@pytest.fixture
def quiet_background(monkeypatch, menu):
    """The hook of these tests starts no program that waits a minute."""
    for folder in menu:
        allnighter_file(folder, "team_waiting").touch()


@pytest.mark.parametrize("agent", ["claude", "codex", "antigravity"])
def test_the_agent_hears_it_once_right_after_its_edit(menu, quiet_background, agent):
    krish, asha = menu
    change(krish, 5, "krish")
    share(krish, asha)
    change(asha, 12, "asha")
    assert edit_message(asha, agent) == ""  # other lines
    change(asha, 5, "asha")
    note = edit_message(asha, agent)
    assert "krish" in note and "menu.py" in note and "line 5" in note
    command = note.split("git show ")[1].split()[0].rstrip(".")
    assert "krish\n" in together.git(asha, "show", command) + "\n"  # the way to go on works
    assert edit_message(asha, agent) == ""  # once is enough
    assert edit_message(asha, agent, session="a2") != ""  # another conversation doesn't know it


def test_the_one_who_began_is_not_interrupted(menu, quiet_background):
    krish, asha = menu
    change(krish, 5, "krish")
    share(krish)
    change(asha, 5, "asha")
    share(asha, krish)
    assert edit_message(krish, "claude") == ""


def test_a_file_of_a_task_that_a_teammate_does_is_named_once(menu, quiet_background):
    krish, asha = menu
    put(asha, "task/7", {"title": "Read a photo", "status": "open", "files": ["menu.py"], "order": 1, "kind": "feature"})
    put(asha, "claim/7", "krish/claude")
    change(asha, 5, "asha")
    note = edit_message(asha, "claude")
    assert "Read a photo" in note and "krish's Claude Code" in note
    assert edit_message(asha, "claude") == ""
    put(asha, "claim/7", "asha/claude")  # our own task
    assert edit_message(asha, "claude", session="a2") == ""


def test_without_a_team_nothing_changes(krish):
    assert edit_message(krish, "claude", name="app.py") == ""
    assert not allnighter_file(krish, "theirs.json").exists()


# ---------- Turning it off ----------

def test_a_person_can_keep_it_to_themself(menu):
    krish, asha = menu
    write_settings(krish, {**read_settings(krish), "quiet": True})
    record(krish, "prompt", "Change the menu", session="k1")
    record(krish, "edit", "menu.py", session="k1")
    change(krish, 5, "krish")
    share(krish, asha)
    change(asha, 5, "asha")
    assert find_clashes(asha) == []
    assert list_saves(asha)[0]["files"] == []  # their agents still can go on with the work, but nobody sees the files
    change(krish, 6, "by hand")
    assert not has_unsaved_changes(krish)


# ---------- News travels faster ----------

@pytest.mark.parametrize("saved_ago, expected", [(None, 5), (600, 5), (20, 40), (58, 5)])
def test_the_first_change_after_a_pause_is_sent_soon(krish, monkeypatch, saved_ago, expected):
    slept = []
    now = time.time()
    monkeypatch.setattr(team_sync, "fetch_everything", lambda project: None)
    monkeypatch.setattr(team_sync, "save_with_retries", lambda project: None)
    monkeypatch.setattr(team_sync, "read_state", lambda project: {"last_saved": saved_ago and now - saved_ago})
    monkeypatch.setattr(team_sync.time, "sleep", slept.append)
    monkeypatch.setattr("sys.argv", ["team_sync.py", str(krish), "60"])
    team_sync.main()
    assert slept[0] == pytest.approx(expected, abs=1)


def test_many_saves_are_read_with_one_git(menu, repositories, monkeypatch):
    krish, asha = menu
    for number in range(12):
        commit = make_commit(krish, "krish", "HEAD^{tree}", f"Allnighter save: task {number}\n\n{json.dumps({'goal': f'Task {number}', 'text': 'x', 'saved': time.time()}, indent=1)}")
        run_git(krish, "update-ref", f"refs/allnighter-team/krish/{number}", commit)
    calls = []
    real = together.git
    monkeypatch.setattr("allnighter.team_save.git", lambda *arguments, **options: calls.append(arguments[1]) or real(*arguments, **options))
    assert len(list_saves(krish)) == 12 and len(calls) == 2  # the saves, and who took them


# ---------- Joining safely ----------

@pytest.fixture
def renamed(menu, monkeypatch):
    """Krish renames a function, Asha calls it by its old name. Git sees no conflict."""
    krish, asha = menu
    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "test@example.com")
    for folder in menu:
        write_settings(folder, {**read_settings(folder), "test_commands": ["python test_all.py"]})
    (krish / "app.py").write_text("def sign_in():\n    return None\n")
    run_git(krish, "commit", "-qam", "better name")
    run_git(krish, "push", "-q", "origin", "HEAD:main")
    (asha / "test_all.py").write_text("from app import login\n\nlogin()\n")
    run_git(asha, "add", "-A")
    run_git(asha, "commit", "-qm", "call it")
    return krish, asha


def test_work_that_breaks_only_together_is_not_pushed(renamed, repositories):
    _, asha = renamed
    before = together.git(asha, "rev-parse", "HEAD")
    on_github = together.git(repositories["project"], "rev-parse", "main")
    said = push_work(asha, "asha")
    assert said.startswith("Not pushed.") and "cannot import name 'login'" in said and "git merge origin/main" in said
    assert together.git(repositories["project"], "rev-parse", "main") == on_github
    assert together.git(asha, "rev-parse", "HEAD") == before and not push.is_in_the_middle(asha)  # as it was
    assert read_board(asha)["push/asha"]["solvable"]  # an agent gets it as its next step


def test_a_test_that_failed_before_stops_nobody(renamed, repositories):
    _, asha = renamed
    (asha / "test_all.py").write_text("raise SystemExit('needs a key')\n")
    run_git(asha, "commit", "-qam", "broken anyway")
    assert push_work(asha, "asha").startswith("Pushed 2 commits")


def test_a_push_in_the_same_second_is_tried_again(menu, monkeypatch):
    krish, _ = menu
    change(krish, 5, "krish")
    run_git(krish, "commit", "-qam", "mine")
    real, tries = push.git, []

    def git(project, *arguments, **options):
        if arguments[0] == "push" and not tries:
            tries.append(1)
            raise ValueError("! [remote rejected] HEAD -> main (cannot lock ref 'refs/heads/main': is at 1 but expected 2)")
        return real(project, *arguments, **options)

    monkeypatch.setattr(push, "git", git)
    assert push_work(krish, "krish").startswith("Pushed 1 commit")


# ---------- What the page shows ----------

def look(folder, me="asha"):
    return describe_together(folder, describe_people(read_rows(folder), read_board(folder), me))


def test_the_page_says_who_changes_what_and_who_should_look(menu):
    krish, asha = menu
    put(krish, "person/krish", {"agents": ["claude"]})
    record(krish, "prompt", "Change the menu", session="k1")
    record(krish, "edit", "menu.py", session="k1")
    change(krish, 5, "krish")
    share(krish, asha)
    change(asha, 5, "asha")
    seen = look(asha)
    [person] = seen["teammates"]
    assert (person["name"], person["files"], person["more"], person["by_hand"]) == ("krish", ["menu.py"], 0, False)
    assert time.time() - person["saved"] < 60
    assert seen["clashes"][0]["text"] == "krish and you changed the same lines of menu.py: line 5. krish began first, so your change should fit in. Your agent hears this by itself."
    assert seen["shares"] is True


def test_the_page_names_work_that_stopped(menu):
    krish, asha = menu
    put(krish, "person/krish", {"agents": ["claude"]})
    record(krish, "prompt", "Change the menu", session="k1")
    record(krish, "edit", "menu.py", session="k1")
    record(krish, "stopped", "its usage limit", session="k1")
    change(krish, 5, "krish")
    share(krish, asha)
    [person] = look(asha)["teammates"]
    assert person["state"] == "stopped"
    assert person["text"] == "Claude Code stopped at its usage limit: Change the menu"


def test_unfinished_work_of_a_closed_laptop_can_be_continued(menu, monkeypatch):
    """Nobody said "stopped", because the laptop was simply closed."""
    krish, asha = menu
    put(krish, "person/krish", {"agents": ["claude"]})
    record(krish, "prompt", "Change the menu", session="k1")
    record(krish, "edit", "menu.py", session="k1")
    task = str(find_tasks(read_events(krish))[0]["id"])
    change(krish, 5, "krish")
    share(krish, asha)
    [person] = look(asha)["teammates"]
    assert (person["state"], person["task"]) == ("away", ""), "without the app, they look away while they work"
    later = time.time() + 11 * 60
    monkeypatch.setattr(together.time, "time", lambda: later)
    [person] = look(asha)["teammates"]
    assert (person["state"], person["text"], person["task"]) == ("stopped", "Away, and this is unfinished: Change the menu", task)
    claim_work(asha, read_team(asha)["url"], "krish", int(task), "asha")
    fetch_everything(asha)
    [person] = look(asha)["teammates"]
    assert (person["state"], person["task"]) == ("away", ""), "somebody has it now"


def test_the_page_names_the_kind_of_the_last_action_and_nothing_private(menu):
    krish, asha = menu
    put(krish, "person/krish", {"agents": ["claude"]})
    record(krish, "prompt", "Change the menu", session="k1")
    record(krish, "edit", str(krish / "secret plans" / "menu.py"), session="k1")
    change(krish, 5, "krish")
    share(krish, asha)
    assert look(asha)["teammates"][0]["last"] == "edited menu.py"
    record(krish, "command", "curl -H 'key: 123' example.com", session="k1", passed=False)
    share(krish, asha)
    assert look(asha)["teammates"][0]["last"] == "ran a command, and it failed"
    write_settings(krish, {**read_settings(krish), "quiet": True})
    record(krish, "edit", "other.py", session="k1")
    share(krish, asha)
    assert look(asha)["teammates"][0]["last"] == ""


def test_what_a_person_does_by_hand_is_told_and_ends_by_itself(menu, monkeypatch):
    krish, asha = menu
    put(krish, "person/krish", {"agents": ["claude"]})
    say_doing(krish, "krish", "  The login\npage ")
    share(krish, asha)
    [person] = look(asha)["teammates"]
    assert (person["state"], person["text"], person["by_hand"]) == ("working", "The login page", True)
    assert "- krish, by hand: The login page" in describe_team_now(read_rows(asha), read_board(asha), "asha"), "so that no agent does the same"
    say_doing(krish, "krish", "")
    share(krish, asha)
    assert look(asha)["teammates"][0]["text"] == ""
    say_doing(krish, "krish", "The login page")
    later = time.time() + 5 * 60 * 60
    monkeypatch.setattr("allnighter.people.time.time", lambda: later)
    assert describe_people(read_rows(krish), read_board(krish), "krish")[0]["doing"] == "", "after some hours it is old news"


def test_alone_there_is_nothing_to_show(krish):
    assert look(krish, "me") == {"teammates": [], "clashes": [], "news": None, "shares": True}
