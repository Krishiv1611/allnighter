"""Putting the project online. Stand-ins answer for Vercel and GitHub, so no test uploads anything."""
import json
import time
from pathlib import Path

import pytest

from allnighter import checks, final_check, hosting
from allnighter.board import get, put, read_board
from allnighter.hackathon import list_open_tasks, list_waiting
from tests.helpers import run_git
from tests.test_hackathon import prepare

LIVE = "https://menu-guard.vercel.app"
ONE_VERSION = "https://menu-guard-abc123-asha.vercel.app"


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A Next.js app with settings, committed, in a hackathon that runs."""
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.com")
    for name in ("ALLNIGHTER_AGENT", "CLAUDECODE"):
        monkeypatch.delenv(name, raising=False)
    folder = tmp_path / "Menu Guard"
    (folder / ".allnighter").mkdir(parents=True)
    write(folder, ".allnighter/settings.json", "{}")
    run_git(folder, "init", "-q", "-b", "main")
    write(folder, "package.json", json.dumps({"scripts": {"build": "next build"}, "dependencies": {"next": "16"}}))
    write(folder, "app.js", "use(process.env.MENU_KEY, process.env.BASE_URL)")
    write(folder, ".gitignore", ".env\n.allnighter/\n")
    commit(folder)
    write(folder, ".env", 'MENU_KEY="value-of-the-key"\nBASE_URL=http://localhost:3000\nNOT_USED=other\nVERCEL_TOKEN=mine\n')
    prepare(folder)
    return folder


def write(folder, name, text):
    (folder / name).write_text(text, encoding="utf-8")


def commit(folder):
    run_git(folder, "add", "-A")
    run_git(folder, "commit", "-qm", "work")


@pytest.fixture
def vercel(monkeypatch):
    """Remembers each command, what it read, and which files it would upload."""
    calls = []

    def answer(folder, *arguments, text=""):
        calls.append((arguments, text, sorted(path.name for path in Path(folder).iterdir()) if arguments[0] == "deploy" else []))
        if problem := answer.problems.pop(arguments[0], ""):
            raise ValueError(f"Vercel said: {problem}")
        return {"deploy": ONE_VERSION, "inspect": json.dumps({"aliases": [ONE_VERSION[8:], LIVE[8:]]})}.get(arguments[0], "ok")

    answer.problems, answer.calls = {}, calls
    monkeypatch.setattr(hosting, "run_vercel", answer)
    monkeypatch.setattr(final_check, "open_link", lambda address: "" if address == LIVE else "answers 401 to someone who isn't signed in")
    monkeypatch.setattr(final_check, "try_online", lambda _: [])
    return answer


def test_an_app_with_a_server_goes_to_vercel_and_a_plain_public_page_to_github(project, tmp_path, monkeypatch):
    assert hosting.describe_hosting(project) == {"host": "vercel", "name": "Vercel", "keys": ["MENU_KEY"]}

    page = tmp_path / "page"
    page.mkdir()
    write(page, "index.html", '<script src="menu.js"></script>')
    monkeypatch.setattr(hosting, "get_own_name", lambda _: "asha/menu")
    monkeypatch.setattr(hosting, "find_repository", lambda *_: {"private": False})
    assert hosting.choose_host(page)[0] == "pages"
    monkeypatch.setattr(hosting, "find_repository", lambda *_: {"private": True})
    assert hosting.choose_host(page)[0] == "vercel"  # GitHub's free plan shows no private ones
    monkeypatch.setattr(hosting, "find_repository", lambda *_: {"private": False})
    write(page, "index.html", '<script src="/menu.js"></script>')
    assert hosting.choose_host(page)[0] == "vercel"  # this link would lead out of the project's folder on GitHub Pages
    (page / "index.html").unlink()
    with pytest.raises(ValueError, match="neither"):
        hosting.choose_host(page)


def test_only_committed_code_and_the_allowed_keys_go_to_vercel(project, vercel):
    write(project, "half.js", "not committed")
    said = hosting.put_online(project, "asha", ["MENU_KEY"])
    assert LIVE in said and get(project, "online") == LIVE
    uploaded = next(files for arguments, _, files in vercel.calls if arguments[0] == "deploy")
    assert uploaded == [".gitignore", "app.js", "package.json"]
    keys = [(arguments[2], text) for arguments, text, _ in vercel.calls if arguments[0] == "env"]
    assert keys == [("MENU_KEY", "value-of-the-key")]
    assert not any("value-of-the-key" in part for arguments, _, _ in vercel.calls for part in arguments)  # other programs can read a command
    assert "value-of-the-key" not in json.dumps(read_board(project))


def test_a_key_that_nobody_allowed_stays_here_and_a_person_hears_about_it(project, vercel):
    hosting.put_online(project, "asha", [])
    assert not [arguments for arguments, _, _ in vercel.calls if arguments[0] == "env"]
    assert any("lacks settings" in text and "MENU_KEY" in text for _, text in list_waiting_texts(project))


def list_waiting_texts(project):
    return [("", str(item)) for item in list_waiting(read_board(project), "v")]


def test_a_project_of_the_same_name_is_never_replaced(project, vercel):
    vercel.problems["project"] = "A project with this name already exists"
    hosting.put_online(project, "asha")
    first, second = [arguments[2] for arguments, _, _ in vercel.calls if arguments[0] == "project"]
    assert first == "menu-guard" and second.startswith("menu-guard-") and get(project, "hosting")["project"] == second


def test_only_a_version_that_passed_follows_by_itself(project, vercel):
    assert hosting.update_online(project, "asha") == ""  # nobody said yes yet
    hosting.put_online(project, "asha")
    vercel.calls.clear()
    write(project, "app.js", "newer")
    commit(project)
    assert hosting.update_online(project, "asha") == ""  # not checked
    put(project, "good", hosting.get_head(project))
    assert hosting.update_online(project, "krish") == ""  # it isn't in this person's account
    assert not vercel.calls

    vercel.problems["deploy"] = "the build failed"
    assert "the build failed" in hosting.update_online(project, "asha")
    assert any("still an older version" in text for _, text in list_waiting_texts(project))
    tries = len(vercel.calls)
    assert hosting.update_online(project, "asha") == "" and len(vercel.calls) == tries  # the same commit would only fail again

    write(project, "app.js", "repaired")
    commit(project)
    put(project, "good", hosting.get_head(project))
    assert LIVE in hosting.update_online(project, "asha")
    assert not any(arguments[0] == "project" for arguments, _, _ in vercel.calls)
    assert not any("still an older version" in text for _, text in list_waiting_texts(project))


def test_a_version_that_passed_on_a_teammates_laptop_goes_online_too(project, vercel):
    """Ours goes on meanwhile, so the newest version here is rarely the one that passed."""
    hosting.put_online(project, "asha")
    old = hosting.get_head(project)
    write(project, "passed.js", "works")
    commit(project)
    put(project, "good", hosting.get_head(project))
    write(project, "half.js", "not tested")
    commit(project)
    vercel.calls.clear()
    assert LIVE in hosting.update_online(project, "asha")
    files = next(files for arguments, _, files in vercel.calls if arguments[0] == "deploy")
    assert "passed.js" in files and "half.js" not in files
    assert get(project, "hosting")["commit"] == get(project, "good")
    for other in (old, "0" * 40):  # older than what judges see, and not in our folder yet
        put(project, "good", other)
        assert hosting.update_online(project, "asha") == ""


def test_the_yes_asks_for_the_sign_in_while_the_person_is_there(project, vercel, monkeypatch):
    windows = []
    monkeypatch.setattr(hosting, "open_sign_in", lambda _: windows.append(1))
    put(project, "good", hosting.get_head(project))
    vercel.problems["whoami"] = "not signed in"
    assert "your browser isn't enough" in hosting.start_online(project, "asha") and windows
    vercel.problems["whoami"] = "not signed in"
    assert "Nobody is signed in" in hosting.update_online(project, "asha") and hosting.update_online(project, "asha") == ""
    assert "your browser" not in hosting.start_online(project, "asha") and len(windows) == 1
    assert LIVE in hosting.update_online(project, "asha"), "after the sign-in, the same version gets another try"


def test_nothing_goes_online_with_a_key_in_the_code_or_after_the_deadline(project, vercel, monkeypatch):
    monkeypatch.setattr(checks, "find_leaks", lambda _: ["app.js: a key"])
    with pytest.raises(ValueError, match="app.js: a key"):
        hosting.put_online(project, "asha")
    monkeypatch.setattr(checks, "find_leaks", lambda _: [])
    put(project, "brief", {**get(project, "brief"), "deadline_time": time.time() - 60})
    with pytest.raises(ValueError, match="deadline has passed"):
        hosting.put_online(project, "asha")
    assert not vercel.calls


def test_what_breaks_only_online_becomes_one_task(project, vercel, monkeypatch):
    monkeypatch.setattr(final_check, "try_online", lambda _: ["The menu stays empty."])
    assert "doesn't work there" in hosting.put_online(project, "asha")
    hosting.put_online(project, "asha")
    tasks = [task for task in list_open_tasks(read_board(project)) if task["title"] == hosting.FIX]
    assert len(tasks) == 1 and "The menu stays empty." in tasks[0]["notes"]


def test_a_nicer_address_of_a_person_stays(project, vercel):
    put(project, "online", "https://menuguard.example")
    hosting.put_online(project, "asha")
    assert get(project, "online") == "https://menuguard.example"


def test_someone_who_is_not_signed_in_gets_a_window_and_an_agent_never_does(project, vercel, monkeypatch):
    from allnighter import agent_window

    windows = []
    monkeypatch.setattr(agent_window, "open_window", lambda command, folder: windows.append(command))
    monkeypatch.setattr(hosting, "LOOK_EVERY", 0)
    vercel.problems["whoami"] = "not signed in"
    with pytest.raises(ValueError, match="Nobody is signed in"):
        hosting.put_online(project, "asha")
    assert not windows
    vercel.problems["whoami"] = "not signed in"
    assert LIVE in hosting.put_online(project, "asha", can_ask=True) and windows[0][-1] == "login"


def test_an_agent_cannot_say_the_first_yes(project, vercel, monkeypatch, capsys):
    from allnighter.cli import main

    monkeypatch.chdir(project)
    monkeypatch.setenv("ALLNIGHTER_AGENT", "claude")
    main(["host", "--yes"])
    assert "Only a person allows this" in capsys.readouterr().out and not vercel.calls
    hosting.allow_online(project, hosting_person(project))
    main(["host"])
    assert LIVE in capsys.readouterr().out, "one yes in the app is enough"


def hosting_person(project):
    from allnighter.hack_commands import get_person

    return get_person(project)


def test_github_pages_waits_until_a_stranger_can_open_it(project, monkeypatch):
    asked, address = [], "https://asha.github.io/menu/"

    def answer(folder, path, *options):
        asked.append((path, options))
        return {"status": "built", "html_url": address}

    monkeypatch.setattr(hosting, "ask", answer)
    monkeypatch.setattr(hosting, "get_own_name", lambda _: "asha/menu")
    monkeypatch.setattr(hosting, "LOOK_EVERY", 0)
    answers = iter(["answers 404", ""])
    monkeypatch.setattr(final_check, "open_link", lambda _: next(answers))
    with pytest.raises(ValueError, match="allnighter push"):
        hosting.host_on_pages(project)  # GitHub doesn't have this commit
    run_git(project, "init", "-q", "--bare", "../github.git")
    run_git(project, "remote", "add", "origin", "../github.git")
    run_git(project, "push", "-q", "origin", "main")
    assert hosting.host_on_pages(project) == address
    assert "source[branch]=main" in asked[0][1]


def test_the_night_updates_the_live_project_after_a_passed_check(project, monkeypatch):
    from allnighter import autopilot

    put(project, "task/t1", {"title": "Main path", "done_when": "it works", "kind": "feature", "status": "done", "order": 1})
    monkeypatch.setattr(autopilot, "choose_free_step", lambda *_: ("check", ""))
    monkeypatch.setattr(autopilot, "run_checks", lambda _: {"passed": ["tests"], "problems": [], "skipped": [], "person": [], "pictures": []})
    updated = []
    monkeypatch.setattr(autopilot, "update_online", lambda _, person: updated.append(person) or "It is online.")
    autopilot.run(project, ["claude"], "asha", 1, 1, 1000)  # one round, so an error isn't swallowed
    assert updated == ["asha"]
