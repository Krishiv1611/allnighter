"""The hackathon's plan on the page: its data, its buttons, the work it starts, and two teammates who use it together."""
import json
import subprocess
import sys
import threading
import time

import pytest
import uvicorn
from fastapi.testclient import TestClient

from allnighter import checks, hack_commands, plan_page, web
from allnighter.board import claim, get, put, read_board, say_active
from allnighter.hackathon import save
from allnighter.jobs import Worker
from allnighter.rival_lists import CLOSED
from allnighter.setup_project import turn_on
from allnighter.web import create_app
from tests.test_hackathon import BRIEF, PROPOSED, TASK, prepare
from tests.test_team import api, both_in_team, sync  # noqa: F401 (fixtures)

IDEAS = [PROPOSED, {**PROPOSED, "name": "NightNurse"}]


@pytest.fixture
def project(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "app.py").write_text("x = 1\n")
    turn_on(tmp_path, ["pytest"], [])
    return tmp_path


class FakeWorker(Worker):
    """Remembers what would run."""
    started = None

    def start(self, name, commands):
        self.started = commands


@pytest.fixture
def worker(project):
    return FakeWorker(project)


@pytest.fixture(autouse=True)
def only_claude_is_installed(monkeypatch):
    for module in (plan_page, hack_commands):
        monkeypatch.setattr(module, "list_installed_agents", lambda: ["claude"])


def open_app(project, worker=None):
    return TestClient(create_app(project, worker), base_url="http://127.0.0.1", headers={"X-Allnighter": "1"})


def press(app, action, expect=200, **data):
    answer = app.post(f"/api/plan/{action}", json=data)
    assert answer.status_code == expect, answer.text
    return answer.json()


def see(app):
    """What the page gets, without what the rules ask of people from the first hour."""
    plan = app.get("/api/plan").json()
    plan["tasks"] = [task for task in plan["tasks"] if task["kind"] != "submit"]
    plan["waiting"] = [item for item in plan["waiting"] if "as a draft" not in item["text"]]
    return plan


# ---------- What the page shows ----------

def test_the_page_starts_with_reading_the_hackathon(project):
    plan = see(open_app(project))
    assert (plan["step"], plan["part"], plan["brief"], plan["has_team"]) == ("read", "read", None, False)
    assert [agent["here"] for agent in plan["agents"]] == [True, False, False]


def test_a_problem_belongs_to_the_step_it_repeats(project):
    prepare(project, {**TASK})
    app = open_app(project)
    press(app, "task/change", id=see(app)["tasks"][0]["id"], status="done")
    assert see(app)["step"] == "check"
    put(project, "check", {"code_version": plan_page.get_code_version(project), "passed": [], "problems": ["it broke"], "skipped": []})
    assert (see(app)["step"], see(app)["part"]) == ("fix", "check")


def test_the_page_shows_who_works_on_what(project):
    prepare(project, TASK)
    app = open_app(project)
    task_id = see(app)["tasks"][0]["id"]
    claim(project, f"claim/{task_id}", "krish/codex", 60)
    assert see(app)["tasks"][0]["holder"] == "krish/codex"


# ---------- The buttons ----------

def test_the_team_votes_and_then_chooses(project):
    save(project, "brief", BRIEF)
    save(project, "ideas", IDEAS)
    app = open_app(project)
    press(app, "vote", name="NightNurse")
    assert see(app)["votes"] == {"me": "NightNurse"}
    assert "No proposed idea" in press(app, "choose", 400, name="Something else")["detail"]
    press(app, "choose", name="NightNurse")
    assert get(project, "idea")["name"] == "NightNurse"


def test_tasks_can_be_added_given_finished_and_dropped(project):
    prepare(project)
    app = open_app(project)
    press(app, "task", title="Login", done_when="It works", kind="feature")
    task = see(app)["tasks"][0]
    press(app, "task/change", id=task["id"], person="asha", agent="codex")
    press(app, "task/change", id=task["id"], status="done", result="Checked")
    changed = see(app)["tasks"][0]
    assert (changed["person"], changed["agent"], changed["status"], changed["title"]) == ("asha", "codex", "done", "Login")
    press(app, "task/change", id=task["id"], status="dropped")
    assert see(app)["tasks"] == []


def test_a_person_can_take_a_task_from_the_agents_and_give_it_back(project):
    prepare(project, TASK)
    app = open_app(project)
    task_id = see(app)["tasks"][0]["id"]
    press(app, "task/change", id=task_id, by_hand=True)
    assert see(app)["waiting"][0]["text"].startswith("Main path")
    press(app, "task/change", id=task_id, by_hand=False)
    assert see(app)["waiting"] == []


def test_a_person_can_free_what_a_crashed_agent_holds(project):
    prepare(project, TASK)
    app = open_app(project)
    task_id = see(app)["tasks"][0]["id"]
    claim(project, f"claim/{task_id}", "krish/codex", 60)
    press(app, "free", name=task_id)
    assert see(app)["tasks"][0]["holder"] == ""
    assert claim(project, f"claim/{task_id}", "me/claude", 60) == "me/claude"


def test_a_step_can_be_skipped_on_the_page(project):
    save(project, "brief", BRIEF)
    app = open_app(project)
    press(app, "skip", step="adopt")
    assert (see(app)["step"], see(app)["can_skip"]) == ("hunt", True)
    press(app, "skip", step="hunt")
    press(app, "skip", step="research")
    assert (see(app)["step"], see(app)["can_skip"]) == ("explore", True)
    press(app, "skip", step="explore")
    assert (see(app)["step"], see(app)["can_skip"]) == ("idea", False)


def test_a_person_confirms_a_claim_that_python_cannot_check(project):
    prepare(project)
    app = open_app(project)
    (project / "parents.md").write_text("Two parents used it at dinner.")
    press(app, "evidence", claim="Two parents used it", proof="parents.md")
    item = see(app)["evidence"][0]
    assert not item["verified"] and any("Two parents used it" in item["text"] and item["page"] == "proof" for item in see(app)["waiting"])
    press(app, "evidence/confirm", id=item["id"])
    assert see(app)["evidence"][0]["verified"] and see(app)["waiting"] == []


def test_the_deadline_can_move(project):
    save(project, "brief", BRIEF)
    app = open_app(project)
    press(app, "deadline", deadline="2099-02-01T17:00:00+05:30")
    assert see(app)["brief"]["deadline"] == "2099-02-01T17:00:00+05:30"


@pytest.mark.parametrize("action, data", [
    ("free", {"name": "nothing"}), ("skip", {"step": "read"}), ("skip", {}), ("evidence/confirm", {"id": "nothing"}),
    ("deadline", {"deadline": "tomorrow"}), ("deadline", {"deadline": "2001-01-01T00:00:00+00:00"}),
    ("task", {"title": "Login", "kind": "feature"}), ("task", {"title": "Login", "done_when": "x", "kind": "magic"}),
    ("task/change", {"id": "nothing", "status": "done"}), ("note", {"text": "  "}), ("note", {"text": 5}), ("note", {"text": "x" * 501}),
    ("role", {"name": "two words", "text": "x"}), ("start", {"what": "rm -rf"}), ("start", {}),
    ("start", {"what": "step", "agent": "codex"}), ("start", {"what": "step", "agent": "claude; rm"}),
    ("start", {"what": "loop", "hours": 1000}), ("start", {"what": "loop", "tokens": "many"}),
    ("start", {"what": "scan", "link": "C:/secret.txt"}), ("start", {"what": "scan", "link": "--help"}),
    ("read", {"agent": "claude", "links": "file:///etc/passwd"}), ("read", {"agent": "claude", "links": "--help"}), ("read", {"agent": "claude"}),
])
def test_wrong_input_is_explained_and_starts_nothing(project, worker, action, data):
    prepare(project)
    assert press(open_app(project, worker), action, 400, **data)["detail"]
    assert worker.started is None


def test_the_page_shows_what_the_testers_and_the_jury_found(project):
    look = {"time": 1, "agent": "codex", "summary": "It crashes.", "tried": ["empty: it crashed"], "found": 2, "serious": 1}
    put(project, "test", {"round": 1, "looks": {"code": look, "user": look}, "time": 1, "code_version": "v", "serious": 2, "again": False})
    put(project, "jury", {**look, "code_version": "v", "round": 1})
    plan = open_app(project).get("/api/plan").json()
    assert [item["name"] for item in plan["test"]["looks"]] == ["Used it like a real user", "Read its code and its tests"]
    assert plan["jury"]["summary"] == "It crashes." and plan["repository"] == ""


def test_the_page_names_the_repository(project, monkeypatch):
    names = []
    monkeypatch.setattr(plan_page, "set_name", lambda _, name: names.append(name) or "asha/night-owls is on GitHub now.")
    assert press(open_app(project), "repository", name=" Night Owls ")["said"].startswith("asha/night-owls") and names == ["Night Owls"]


def test_another_agent_hunts_if_the_chosen_one_cannot_use_github(project, worker, monkeypatch):
    monkeypatch.setattr(plan_page, "list_agents", lambda _: ["claude", "codex"])
    press(open_app(project, worker), "start", what="hunt", agent="codex")
    assert worker.started == [["run", "--hunt"]]


@pytest.mark.parametrize("data, commands", [
    ({"what": "step", "agent": "claude"}, [["run", "--rounds", "1", "--agents", "claude"]]),
    ({"what": "loop", "hours": "2.5", "tokens": "90000"}, [["run", "--hours", "2.5", "--max-tokens", "90000"]]),
    ({"what": "check"}, [["check"]]), ({"what": "scan"}, [["scan"]]),
    ({"what": "test"}, [["run", "--test"]]),
    ({"what": "hunt", "agent": "claude"}, [["run", "--hunt", "--agents", "claude"]]),
    ({"what": "scan", "link": "https://hacks.example/showcase"}, [["scan", "--from", "https://hacks.example/showcase"]]),
])
def test_only_fixed_commands_are_started(project, worker, data, commands):
    press(open_app(project, worker), "start", **data)
    assert worker.started == commands


def test_a_page_that_refuses_programs_can_be_pasted(project, worker):
    press(open_app(project, worker), "read", agent="claude", links="https://hack.example\nhttps://hack.example/rules", pasted="Deadline: Sunday")
    pasted = project / ".allnighter" / "pasted.txt"
    assert worker.started == [["read", "https://hack.example", "https://hack.example/rules", str(pasted)], ["run", "--rounds", "1", "--agents", "claude"]]
    assert pasted.read_text() == "Deadline: Sunday"


def test_only_our_own_pictures_can_be_opened(project):
    app = open_app(project)
    (project / ".allnighter" / "check").mkdir()
    (project / ".allnighter" / "check" / "phone.png").write_bytes(b"picture")
    assert app.get("/api/file/phone").content == b"picture"
    for name in ("video", "settings.json", "..%2Fsettings.json", "..%2F..%2Fapp.py"):
        assert app.get(f"/api/file/{name}").status_code == 404


@pytest.mark.parametrize("action", ["start", "stop", "read", "choose", "role", "task/change"])
def test_other_websites_cannot_use_the_plan(project, worker, action):
    stranger = TestClient(create_app(project, worker), base_url="http://127.0.0.1")
    assert stranger.post(f"/api/plan/{action}", json={"what": "check"}).status_code == 403
    assert worker.started is None


def test_pushing_is_on_until_somebody_turns_it_off(project):
    prepare(project)
    app = open_app(project)
    assert see(app)["pushes"]
    press(app, "push", on=False)
    assert not see(app)["pushes"]
    press(app, "push", on=True)
    assert see(app)["pushes"]


@pytest.mark.parametrize("answer, final, state", [
    ("", None, "missing"),
    ("yes, it is live", {}, "said"),  # only words, which nobody can open
    ("https://youtu.be/x", None, "said"),
    ("https://youtu.be/x", {}, "opened"),
    ("Here: https://youtu.be/x. And https://a.example", {}, "said"),  # one of them was never opened
    ("https://youtu.be/x", {"code_version": "older"}, "said"),
    ("https://youtu.be/y", {"problems": ["https://youtu.be/y isn't a video on YouTube"]}, "broken"),
    ("http://localhost:3000", {"problems": ["http://localhost:3000 only works on this laptop. Put it online"]}, "broken"),
])
def test_an_answer_gets_a_tick_only_if_its_link_opened(answer, final, state):
    board = {"brief": {"must": ["video"]}, "submission": {"must": {"video": answer}}}
    if final is not None:
        board["final"] = {"code_version": "v1", "problems": [], "opened": ["https://youtu.be/x"], **final}
    assert plan_page.describe_answers(board, "v1") == [{"name": "video", "answer": answer, "state": state}]


def test_the_page_says_when_nothing_was_tested(project):
    app = open_app(project)
    (project / ".allnighter" / "settings.json").write_text("{}")
    checks.run_checks(project)
    assert see(app)["check"]["tested"] is False and see(app)["check"]["skipped"]
    (project / ".allnighter" / "settings.json").write_text(json.dumps({"test_commands": ["git --version"]}))
    checks.run_checks(project)
    assert see(app)["check"]["tested"] is True


# ---------- Long work ----------

def wait_for(condition, seconds=20):
    end = time.time() + seconds
    while not condition():
        assert time.time() < end, "It took too long."
        time.sleep(0.05)


def test_work_runs_in_order_and_stops_after_a_failure(project):
    worker = Worker(project)
    worker.start("read", [["note", "first"], ["choose", "no such idea"], ["note", "never"]])
    wait_for(lambda: worker.describe()["ended"])
    assert worker.describe()["result"] == "failed"
    assert "No proposed idea is called" in "\n".join(worker.describe()["lines"])
    assert [note["text"] for key, note in read_board(project).items() if key.startswith("note/")] == ["first"]


def test_only_one_job_runs_and_it_can_be_stopped(project):
    worker = Worker(project)
    alive = project / "alive.txt"
    code = "import time\nwhile True: open('alive.txt', 'a').write('x'); time.sleep(0.05)"
    worker.start("loop", [["evidence", "run", "runs on", "--hours", "1", "--", sys.executable, "-c", code], ["note", "never"]])
    wait_for(alive.exists)
    with pytest.raises(ValueError, match="already running"):
        worker.start("check", [["check"]])
    claim(project, "claim/build", "me/claude", 60)
    say_active(project, "me", "claude")
    worker.stop()
    wait_for(lambda: worker.describe()["ended"])
    assert worker.describe()["result"] == "stopped"
    assert get(project, "claim/build") == ""  # nobody waits for a stopped agent
    assert not get(project, "active/me/claude")  # and it isn't shown as busy
    size = alive.stat().st_size
    time.sleep(0.4)
    assert alive.stat().st_size == size  # also the program that our program had started
    assert not any(key.startswith("note/") for key in read_board(project))


# ---------- Two teammates, each with their own page ----------

def test_two_teammates_see_the_same_plan(both_in_team, repositories, monkeypatch):  # noqa: F811
    monkeypatch.setattr(plan_page, "share", lambda project: sync(project, repositories))
    krish, asha = both_in_team
    krishs_page, ashas_page = open_app(krish), open_app(asha)
    save(krish, "brief", BRIEF)
    save(krish, "ideas", IDEAS)
    press(krishs_page, "vote", name="SafePlate")
    sync(asha, repositories)
    press(ashas_page, "vote", name="NightNurse")
    press(ashas_page, "choose", name="SafePlate")
    press(ashas_page, "role", name="tester", text="break it.", can_edit=False)
    sync(krish, repositories)

    ours, theirs = see(krishs_page), see(ashas_page)
    assert ours["votes"] == theirs["votes"] == {"krish": "SafePlate", "asha": "NightNurse"}
    assert ours["idea"] == theirs["idea"] and ours["idea"]["approved_by"] == "asha"
    assert "tester" in [role["name"] for role in ours["roles"]]
    assert (ours["me"], theirs["me"]) == ("krish", "asha")


# ---------- The real page, in a real browser ----------

def test_the_page_gets_what_the_research_found(project):
    save(project, "winners", {"projects": [{"name": "a"}], "lessons": ["b"]})
    put(project, "rivals", [{"name": f"team{number}/app", "stars": 3} for number in range(70)])
    plan = see(open_app(project))
    assert plan["winners"]["lessons"] == ["b"] and plan["rivals"] == 70
    assert len(plan["rival_list"]) == 60 and plan["rival_list"][0]["name"] == "team0/app" and plan["coverage"]
    assert len(open_app(project).get("/api/rivals").json()) == 70


def test_the_page_shows_sponsors_what_everybody_builds_and_all_ideas(project):
    sponsors = [{"tool": "Maps", "counts": "no"}, {"tool": "Gemini API", "counts": "criterion", "why": "Impact", "credits": "25 dollars"}]
    save(project, "brief", {**BRIEF, "sponsors": sponsors})
    put(project, "api/Gemini API", {"url": "https://api.example", "variable": "MODEL_BASE_URL", "limit": 200})
    put(project, "used/asha/Gemini API", {"paid": 12, "saved": 80, "tokens": 900})
    put(project, "used/ravi/Gemini API", {"paid": 3, "saved": 0, "tokens": 100})
    put(project, "field", {"kinds": [{"what": "Chat", "count": 31}], "gaps": [], "strongest": [], "of": 100})
    put(project, "longlist", [{**PROPOSED, "total": 61.0, "from": "people", "said": []}])
    plan = see(open_app(project))
    assert [(item["tool"], item["share"]) for item in plan["sponsors"]] == [("Gemini API", 0.6), ("Maps", 0)]
    assert (plan["credits"][0]["paid"], plan["credits"][0]["saved"], plan["credits"][0]["allowed"]) == (15, 80, 100)
    assert plan["field"]["kinds"][0]["count"] == 31
    assert plan["longlist"] == [{"name": "SafePlate", "one_line": PROPOSED["one_line"], "user": "a parent", "total": 61.0, "from": "people"}]


def test_a_person_hands_over_an_idea_and_starts_another_hackathon(project):
    app = open_app(project)
    press(app, "adopt", text="An app that reads menus")
    save(project, "brief", BRIEF)
    assert (see(app)["step"], see(app)["part"], see(app)["handover"]["text"]) == ("adopt", "idea", "An app that reads menus")
    assert "The code stays" in press(app, "fresh")["said"]
    assert see(app)["step"] == "read" and see(app)["handover"] is None
    assert "no hackathon yet" in press(app, "fresh", 400)["detail"]


def test_a_copied_gallery_arrives_without_its_code(project, worker):
    pytest.importorskip("playwright")
    from allnighter.browser import open_browser

    save(project, "brief", BRIEF)
    put(project, "rivals", [])
    put(project, "scanned", {"problems": {"https://x.devpost.com/project-gallery": CLOSED}})
    port = web.find_free_port(9180)
    server = uvicorn.Server(uvicorn.Config(create_app(project, worker), port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    wait_for(lambda: server.started)
    copied = """<script>window.bad = 1</script><a href="https://devpost.com/software/owl" onclick="window.bad = 1"><img src=x onerror="window.bad = 1">
        <h5> Owl &amp; Co </h5><p>Helps <i>nurses</i></p></a>"""
    try:
        with open_browser() as browser:
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{port}/#/research")
            page.get_by_label("Open the gallery, press Ctrl+A").fill("Owl & Co")  # it's open already, because the list is closed
            page.evaluate("""html => {
                const data = new DataTransfer();
                data.setData("text/html", html);
                document.getElementById("list-pasted").dispatchEvent(new ClipboardEvent("paste", { clipboardData: data }));
            }""", copied)
            page.get_by_role("button", name="Add these entries").click()
            page.get_by_text("Reading the list now.").wait_for()
            assert page.evaluate("window.bad") is None
    finally:
        server.should_exit = True
    path = project / ".allnighter" / "pasted-list.html"
    assert worker.started == [["scan", "--from", str(path)]]
    assert path.read_text(encoding="utf-8") == '<a href="https://devpost.com/software/owl"><b>Owl &amp; Co</b><b>Helps</b><b>nurses</b></a>'


def test_a_person_can_click_from_the_idea_to_a_finished_task(project):
    pytest.importorskip("playwright")
    from allnighter.browser import open_browser

    save(project, "brief", BRIEF)
    save(project, "winners", {"projects": [{"name": "a"}], "lessons": ["b"]})
    put(project, "rivals", [])
    save(project, "ideas", [{**PROPOSED, "one_line": "<img src=x onerror=alert(1)>"}, IDEAS[1]])
    port = web.find_free_port(8970)
    server = uvicorn.Server(uvicorn.Config(create_app(project), port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    wait_for(lambda: server.started)
    try:
        with open_browser() as browser:
            page, errors = browser.new_page(), []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("dialog", lambda dialog: dialog.accept())
            page.goto(f"http://127.0.0.1:{port}")
            go_to = lambda name: page.locator(f'#pages a[href="#/{name}"]').click()
            page.get_by_role("link", name="Open Idea").click()  # the home page leads to the current step
            page.get_by_text("<img src=x onerror=alert(1)>").wait_for()  # shown as text, never run
            idea = page.locator(".idea", has_text="NightNurse")
            idea.get_by_role("button", name="Vote").click()
            idea.get_by_text("Votes: you").wait_for()
            idea.get_by_role("button", name="Build this one").click()
            page.get_by_text("Build another idea instead").click()
            page.get_by_role("button", name="Build this one instead").first.click()
            page.locator("#chosen-name", has_text="SafePlate").wait_for()
            page.get_by_role("link", name="The next step is Build").click()
            page.get_by_role("heading", name="Split the work").wait_for()

            page.get_by_text("Add a task").click()
            page.get_by_label("What to do").fill("Login")
            page.get_by_label("How anyone can see that it's done").fill("It works")
            page.get_by_role("button", name="Add task").click()
            page.get_by_role("heading", name="Free to take (1)").wait_for()
            page.get_by_label('Which agent does "Login"').select_option("antigravity")
            wait_for(lambda: any(task.get("agent") == "antigravity" for key, task in read_board(project).items() if key.startswith("task/")))
            page.locator(".task", has_text="Login").get_by_role("button", name="Done", exact=True).click()
            page.get_by_role("heading", name="Done (1)").wait_for()

            go_to("team")
            page.get_by_label("Add a teammate, with their GitHub name").fill("asha")
            page.get_by_role("button", name="Add to the team").click()
            page.locator("#people li", has_text="asha").get_by_text("Invited").wait_for()
            page.locator("#people li", has_text="asha").get_by_role("button", name="Remove").click()
            page.locator("#people-result", has_text="asha isn't in the team any more").wait_for()
            page.get_by_role("button", name="Play solo with Claude Code").click()
            page.get_by_role("button", name="Stop playing solo").click()
            page.get_by_role("button", name="Play solo with Claude Code").wait_for()
            page.get_by_label("Every agent of the team hears this").fill("Use Postgres")
            page.keyboard.press("Enter")
            page.locator("#notes").get_by_text("Use Postgres").wait_for()
            for name in ("rules", "research", "check", "proof", "rank", "video", "submit", "tonight", "agents"):
                go_to(name)
                page.locator(f"#page-{name} h1").wait_for()
            assert page.locator("#stars i").count() == 1
            page.get_by_text("Make a role of your own").click()
            page.get_by_label("Name, in one word").fill("tester")
            page.get_by_label("What it does").fill("break it.")
            page.get_by_label("It may edit files").uncheck()
            page.get_by_role("button", name="Save role").click()
            page.get_by_label("Role of Codex").select_option("tester", timeout=10_000)
            wait_for(lambda: '"codex": "tester"' in (project / ".allnighter" / "settings.json").read_text())
            assert errors == []
    finally:
        server.should_exit = True


# ---------- Several members at once ----------

def test_research_goes_on_beside_everything_else(project, worker, monkeypatch):
    searches = []
    monkeypatch.setattr(plan_page, "Worker", lambda project, log, is_step: searches.append(FakeWorker(project, log, is_step)) or searches[-1])
    monkeypatch.setattr(FakeWorker, "start", lambda self, name, commands: self.log.write_text("", encoding="utf-8") and None or setattr(self, "started", commands) or setattr(self, "job", {"name": name, "started": 1, "ended": None, "result": ""}))
    prepare(project, TASK)
    app = open_app(project, worker)
    press(app, "start", what="step", agent="claude")
    press(app, "research", topic="--version", agent="claude")
    assert searches[0].started == [["research", "--agents", "claude", "--", "--version"]] and not searches[0].is_step, "a question is never read as an option"
    assert "Write what you want to know" in press(app, "research", 400, topic=" ", agent="claude")["detail"]
    for _ in range(2):
        press(app, "research", topic="Who judges?", agent="claude")
    assert "3 agents look into something already" in press(app, "research", 400, topic="One more", agent="claude")["detail"]
    assert [search["topic"] for search in see(app)["searches"]] == ["--version", "Who judges?", "Who judges?"]
    searches[0].job.update(ended=2, result="failed")
    searches[0].log.write_text("The research didn't work: usage limit reached", encoding="utf-8")
    failed = see(app)["searches"][0]
    assert "usage limit" in failed["problem"]
    press(app, "research/stop", id=failed["id"])
    assert len(see(app)["searches"]) == 2


def test_findings_become_a_better_plan(project, worker):
    prepare(project, TASK)
    app = open_app(project, worker)
    press(app, "finding", text="The jury's lead runs a school for the deaf")
    finding, = see(app)["findings"]
    assert finding["verdict"] is None and see(app)["events"][0]["text"].startswith("found out: The jury's lead")
    press(app, "replan", agent="claude")
    assert worker.started == [["run", "--plan", "--agents", "claude"]]
    worker.job = {"name": "first", "started": 1, "ended": None, "result": ""}  # the agents work alone already
    worker.log.write_text("", encoding="utf-8")
    assert "next step" in press(app, "replan", agent="claude")["said"] and see(app)["step"] == "improve"
    press(app, "finding/decide", id=finding["id"], verdict="reject", why="Not true any more")
    assert see(app)["findings"][0]["verdict"]["why"] == "Not true any more" and see(app)["step"] != "improve"
    assert press(app, "finding/decide", 400, id="nope", verdict="use", why="x")


def test_first_place_is_a_button_for_everybody(project, worker):
    app = open_app(project, worker)
    assert see(app)["goal"] is None
    prepare(project, TASK)
    press(app, "start", what="first", hours="6", tokens="3000000")
    assert worker.started == [["run", "--first", "--hours", "6.0", "--max-tokens", "3000000"]]
    assert "at most 48 hours" in press(app, "start", 400, what="first", hours="60", tokens="1")["detail"]
    put(project, "goal", {"by": "asha", "time": 5})
    goal = see(app)["goal"]
    assert (goal["by"], goal["state"]) == ("asha", "climbing") and "AI's estimate" in goal["text"]
    press(app, "first/join", on=True, hours="2", tokens="500000")
    assert see(app)["join"] == {"hours": 2.0, "tokens": 500000, "joined": 0}
    press(app, "first/join", on=False)
    press(app, "first/stop")
    assert see(app)["join"] == {} and see(app)["goal"] is None


def test_the_team_says_yes_to_a_name(project, worker):
    prepare(project, TASK)
    app = open_app(project, worker)
    put(project, "names", [{"name": "Menu Owl", "why": "short"}])
    assert any("Agree on a name" in item["text"] for item in see(app)["waiting"])
    assert "The product is called Menu Owl" in press(app, "name", name="Menu Owl")["said"]
    plan = see(app)
    assert (plan["title"], plan["named"]) == ("Menu Owl", {"me": "Menu Owl"}) and not any("Agree on a name" in item["text"] for item in plan["waiting"])


def test_the_page_shows_what_a_teammate_does_and_what_is_left_for_us(project, worker):
    prepare(project, {**TASK, "files": ["a.py"]}, {**TASK, "title": "Export", "files": ["b.py"]})
    put(project, "person/asha", {"agents": ["claude"], "version": "0.5.0"})
    put(project, "claim/evidence", "asha/claude")
    say_active(project, "asha", "claude", "Choosing the proof")
    say_active(project, "asha", "antigravity+research-1a", "Research: Which dataset is free?")
    plan = see(open_app(project, worker))
    asha = next(person for person in plan["people"] if person["name"] == "asha")
    assert [(work["agent"], work["what"], work["beside"]) for work in asha["work"]] == [("claude", "Choosing the proof", False), ("antigravity", "Research: Which dataset is free?", True)]
    assert plan["old"] == ["asha"] and plan["step"] not in ("evidence", "done") and not plan["holder"]
