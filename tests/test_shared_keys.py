"""Keys that are typed once and arrive on every laptop, and that nobody else can read."""
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
from contextlib import contextmanager

import pytest
import uvicorn

from allnighter import hosting, shared_keys
from allnighter.board import get, put, read_board, read_rows
from allnighter.git_tools import git
from allnighter.laptops import describe_missing_keys, share_key_names
from allnighter.people import remove_member
from allnighter.plan_page import describe_plan
from allnighter.shared_keys import find_rule, receive_keys, save_settings, share_settings, stop_sharing, use_theirs
from allnighter.web import create_app
from tests.test_hackathon import TASK, prepare
from tests.test_locks import no_program_in_the_background, sync  # noqa: F401 (fixture)
from tests.test_plan_page import FakeWorker
from tests.test_team import api, both_in_team, no_background  # noqa: F401 (fixtures)

SPEAK = {"must": ["Never share, sell or transfer API credentials", "Public repository"], "sponsors": [{"tool": "Sign-Speak API with IRIS 5", "credits": "$100 of credit. Cannot be transferred or shared", "why": "x", "counts": "must"}]}

EXAMPLE = """# Copy to .env.local. Never commit real values.

# Secret key of the sponsor. Server only.
SIGN_SPEAK_API_KEY=

# "yes" stops every call to Sign-Speak, whatever else is set.
SIGN_SPEAK_OFF=no

# Online storage. Leave empty on your own computer.
DB_URL=
BLOB_TOKEN=
"""


def exchange(krish, asha):
    """What both apps do about every 20 seconds."""
    for project, me in ((krish, "krish"), (asha, "asha")):
        if get(project, f"person/{me}") is None and get(project, f"member/{me}") is None:
            put(project, f"person/{me}", {"agents": []})  # the app does it when it starts
    for _ in range(2):
        receive_keys(krish, "krish"), receive_keys(asha, "asha")
        sync(krish, asha)
    receive_keys(krish, "krish"), receive_keys(asha, "asha")


def states(project, me):
    rows = read_rows(project)
    return {item["id"]: item["state"] for item in shared_keys.describe_settings(project, rows, read_board(project), me)["list"]}


def test_typed_once_and_on_both_laptops(both_in_team):  # noqa: F811
    krish, asha = both_in_team
    (krish / ".env.example").write_text("# Where the data is\nDB_URL=\n\nMODE=slow\n")
    (asha / ".env.local").write_bytes(b"# mine\r\nPORT=1\r\n")
    said = save_settings(krish, "krish", 'DB_URL="postgres://a:hidden1@b/c?d=e"  # the test one\n\n# c\nexport MODE=fast', True)
    assert "about a minute" in said and "hidden1" not in said
    exchange(krish, asha)
    assert (asha / ".env.local").read_bytes() == b'# mine\r\nPORT=1\r\nDB_URL="postgres://a:hidden1@b/c?d=e"\r\nMODE=fast\r\n', "the rest of her file stays as it is"
    assert (krish / ".env").read_text() == 'DB_URL="postgres://a:hidden1@b/c?d=e"\nMODE=fast\n'
    assert states(asha, "asha") == {"PORT": "here", "DB_URL": "same", "MODE": "same"}
    for folder in both_in_team:
        assert not git(folder, "status", "--porcelain", "--", ".env", ".env.local"), "Git must not see it"
        assert not [file.name for file in (folder / ".allnighter").glob("env-*")]
    save_settings(krish, "krish", "MODE=new", True)
    exchange(krish, asha)
    assert "MODE=new" in (asha / ".env.local").read_text() and "MODE=fast" not in (asha / ".env.local").read_text(), "a newer value replaces the team's older one"


def test_nobody_reads_a_value_on_the_way(both_in_team, repositories):  # noqa: F811
    krish, asha = both_in_team
    save_settings(krish, "krish", "DB_URL=hidden1", True)
    exchange(krish, asha)
    assert "DB_URL=hidden1" in (asha / ".env").read_text()
    assert "hidden1" not in json.dumps(read_board(asha)) + json.dumps(describe_plan(asha, FakeWorker(asha)), default=str)
    names = subprocess.run(["git", "for-each-ref", "--format=%(refname)"], cwd=repositories["team"], capture_output=True, text=True).stdout.split()
    sent = "".join(subprocess.run(["git", "log", "-p", name], cwd=repositories["team"], capture_output=True, text=True, encoding="utf-8").stdout for name in names)
    assert "secret/DB_URL" in sent and "hidden1" not in sent and "PRIVATE KEY" not in sent
    with sqlite3.connect(krish / ".allnighter" / "allnighter.db") as database:
        assert "hidden1" not in "\n".join(database.iterdump())


def test_only_members_can_open_it(both_in_team, tmp_path):  # noqa: F811
    krish, asha = both_in_team
    save_settings(krish, "krish", "DB_URL=hidden1", True)
    first = get(krish, "secret/DB_URL")
    receive_keys(asha, "asha")
    with pytest.raises(ValueError):
        shared_keys.unlock(asha, "DB_URL", first)
    sync(krish, asha)
    with pytest.raises(ValueError, match="happens by itself"):
        use_theirs(asha, "DB_URL")
    exchange(krish, asha)
    both = get(krish, "secret/DB_URL")
    assert len(both["for"]) == 2 and shared_keys.unlock(asha, "DB_URL", both) == "hidden1"
    with pytest.raises(ValueError):
        shared_keys.unlock(asha, "OTHER", both)  # nobody can pass one key off as another
    remove_member(krish, "asha")
    receive_keys(krish, "krish")
    assert len(get(krish, "secret/DB_URL")["for"]) == 1, "who left can't open what comes next"
    assert (krish / ".env").read_text() == "DB_URL=hidden1\n"


def test_an_own_value_is_never_replaced_without_a_question(both_in_team):  # noqa: F811
    krish, asha = both_in_team
    (asha / ".env").write_text("DB_URL=hers\n")
    save_settings(krish, "krish", "DB_URL=his", True)
    exchange(krish, asha)
    assert (asha / ".env").read_text() == "DB_URL=hers\n" and states(asha, "asha")["DB_URL"] == "different"
    use_theirs(asha, "DB_URL")
    assert (asha / ".env").read_text() == "DB_URL=his\n" and states(asha, "asha")["DB_URL"] == "same"
    stop_sharing(krish, "DB_URL")
    exchange(krish, asha)
    assert (asha / ".env").read_text() == "DB_URL=his\n" and states(asha, "asha") == {"DB_URL": "here"}


def test_a_key_that_the_rules_make_personal_stays(both_in_team):  # noqa: F811
    krish, asha = both_in_team
    put(krish, "brief", {**SPEAK, "name": "IRIS", "criteria": []})
    said = save_settings(krish, "krish", "SIGN_SPEAK_API_KEY=hidden1\nSIGN_SPEAK_OFF=no\nBLOB_TOKEN=hidden2", True)
    assert "SIGN_SPEAK_API_KEY stays on this laptop" in said and "Cannot be transferred or shared" in said
    exchange(krish, asha)
    assert sorted((asha / ".env").read_text().split()) == ["BLOB_TOKEN=hidden2", "SIGN_SPEAK_OFF=no"]
    share_settings(krish, "krish", ["SIGN_SPEAK_API_KEY"], allowed=True)
    assert get(krish, "secret/SIGN_SPEAK_API_KEY")


@pytest.mark.parametrize("brief, name, is_personal", [
    (SPEAK, "SIGN_SPEAK_API_KEY", True), (SPEAK, "SIGN_SPEAK_OFF", False), (SPEAK, "UPSTASH_REDIS_REST_TOKEN", False), (None, "SIGN_SPEAK_API_KEY", False),
    ({"must": ["Do not share your account or API keys"], "sponsors": []}, "GEMINI_API_KEY", True),
    ({"must": ["No sharing of the video before the deadline"], "sponsors": []}, "GEMINI_API_KEY", False),
    ({"must": [], "sponsors": [{"tool": "Gemini API", "credits": "$50 for each team"}]}, "GEMINI_API_KEY", False),
])
def test_which_keys_are_personal(brief, name, is_personal):
    assert bool(find_rule(brief, name)) == is_personal


def test_a_file_that_git_knows_is_never_written(both_in_team):  # noqa: F811
    krish, _ = both_in_team
    (krish / ".env").write_text("A=1\n")
    git(krish, "add", "-f", ".env")
    with pytest.raises(ValueError, match="git rm --cached .env"):
        save_settings(krish, "krish", "DB_URL=hidden1", False)
    assert (krish / ".env").read_text() == "A=1\n"


@pytest.mark.parametrize("text, problem", [("hidden1", "Line 1"), ("A=1\nhidden1 hidden2", "Line 2"), ('KEY="-----BEGIN hidden1\nabc"', "several lines"), ("A=\n", "no value"), ("# only this", "no value")])
def test_what_is_no_setting_is_refused_without_repeating_it(krish, text, problem):
    with pytest.raises(ValueError, match=problem) as error:
        save_settings(krish, "me", text, False)
    assert "hidden" not in str(error.value) and not (krish / ".env").exists()


def test_each_part_of_a_project_has_its_own_file(both_in_team):  # noqa: F811
    krish, asha = both_in_team
    for folder in both_in_team:
        (folder / "web").mkdir()
        (folder / "web" / "package.json").write_text('{"dependencies": {"next": "16"}}')
        (folder / "web" / ".env.example").write_text("API_KEY=\n")
    save_settings(krish, "krish", "API_KEY=hidden1", True)
    exchange(krish, asha)
    assert (asha / "web" / ".env.local").read_text() == "API_KEY=hidden1\n" and not (asha / ".env").exists()
    with pytest.raises(ValueError, match="no place"):
        shared_keys.split_id(asha, "../API_KEY")


def test_a_damaged_value_is_said_and_stops_nothing_else(both_in_team):  # noqa: F811
    krish, asha = both_in_team
    save_settings(krish, "krish", "A_KEY=hidden1\nB_KEY=hidden2", True)
    exchange(krish, asha)
    value = get(krish, "secret/A_KEY")
    put(krish, "secret/A_KEY", {**value, "locked": value["locked"].replace("M", "N", 3)})
    save_settings(krish, "krish", "B_KEY=hidden3", True)
    sync(krish, asha)
    receive_keys(asha, "asha")
    assert "B_KEY=hidden3" in (asha / ".env").read_text() and "A_KEY=hidden1" in (asha / ".env").read_text()
    assert "A_KEY" in shared_keys.read_state(asha)["problem"]


def test_agents_hear_what_is_missing_only_if_it_does_not_come_by_itself(both_in_team):  # noqa: F811
    krish, asha = both_in_team
    (krish / ".env").write_text("DB_URL=x\nC_KEY=y\n")
    share_key_names(krish, "krish"), share_key_names(asha, "asha")
    share_settings(krish, "krish", ["DB_URL"])
    sync(krish, asha)
    [said] = describe_missing_keys(read_board(asha))
    assert "C_KEY" in said and "DB_URL" not in said


def test_hosting_gets_a_value_without_its_comment(krish):
    (krish / ".env").write_text("DB_URL='abc'  # the test one\n")
    (krish / "app.py").write_text("DB_URL")
    assert hosting.read_values(krish, krish) == {"DB_URL": "abc"}


# ---------- The page ----------

def test_the_page_shares_with_one_click_and_shows_no_value(both_in_team, monkeypatch):  # noqa: F811
    pytest.importorskip("playwright")
    from allnighter.browser import open_browser

    krish, asha = both_in_team
    prepare(krish, TASK)
    put(krish, "brief", {**get(krish, "brief"), **SPEAK})
    for folder in both_in_team:
        (folder / ".env.example").write_text(EXAMPLE)
    monkeypatch.setattr("allnighter.plan_page.share", lambda _: None)
    put(asha, "person/asha", {"agents": []})
    sync(krish, asha)
    with open_browser() as browser, serve(krish) as address:
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(8000)
        if "PICTURES" in os.environ:
            page.on("console", lambda said: print("CONSOLE", said.text)), page.on("pageerror", lambda error: print("ERROR", error))
        page.goto(f"{address}/#/team")
        rows = page.locator("#keys-list > li")
        row = rows.filter(has_text="BLOB_TOKEN")
        row.get_by_role("button", name="Type it").click()
        assert page.locator("#keys-text").input_value() == "BLOB_TOKEN="
        page.keyboard.type("hidden1")
        page.keyboard.press("Enter")
        page.keyboard.type("SIGN_SPEAK_API_KEY=hidden2")
        page.locator("#keys-form").get_by_role("button", name="Save").click()
        page.locator("#keys-form .result", has_text="SIGN_SPEAK_API_KEY stays on this laptop").wait_for()
        row.get_by_text("Shared with the team").wait_for()
        assert page.locator("#keys-text").input_value() == "" and not re.search(r"hidden\d", page.content())
        rows.filter(has_text="SIGN_SPEAK_API_KEY").get_by_role("button", name="Share").click()
        dialog = page.get_by_role("dialog")
        assert "Did the organisers allow" in dialog.inner_text()
        dialog.get_by_role("button", name="Cancel").click()
        assert get(krish, "secret/SIGN_SPEAK_API_KEY") is None
        if folder := os.environ.get("PICTURES"):
            page.locator("#keys").screenshot(path=f"{folder}/keys-wide.png")
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator("#keys").screenshot(path=f"{folder}/keys-phone.png")
    exchange(krish, asha)
    assert (asha / ".env.local").read_text() == "BLOB_TOKEN=hidden1\n"


def serve(project):
    return serve_app(create_app(project))


@contextmanager
def serve_app(app):
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning"))  # any free port, because tests run side by side
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(10)
