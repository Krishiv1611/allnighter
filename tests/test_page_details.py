"""The small things on the page that people notice: its own windows, nothing jumps away while it draws itself again, long lists, readable numbers, and stickers only for what is done."""
import re
import time
from pathlib import Path

from allnighter.board import get, put, read_board
from allnighter.hackathon import read_tasks
from tests.test_plan_page import add_teammates, answer, project, real_page, worker  # noqa: F401 (fixtures)

STATIC = Path(__file__).parent.parent / "allnighter" / "static"


def test_no_window_of_the_browser_is_left():
    """They say "127.0.0.1 says", and their button "OK" doesn't say what it does."""
    for file in STATIC.glob("*.js"):
        assert not re.search(r"(?<![\w.])(alert|confirm|prompt)\(", file.read_text(encoding="utf-8")), file.name


def test_the_files_of_the_page_do_not_take_each_others_names():
    """They share one room: a second function with the same name replaces the first one, and nobody says so."""
    files = [STATIC / name for name in re.findall(r'src="/static/(\w+\.js)"', (STATIC / "index.html").read_text(encoding="utf-8"))]
    names = [name for file in files for name in set(re.findall(r"^(?:async )?(?:function|const|let) (\w+)", file.read_text(encoding="utf-8"), re.M))]
    assert len(files) > 10 and {name for name in names if names.count(name) > 1} == set()


def test_what_a_person_uses_stays_when_the_page_draws_itself_again(real_page):  # noqa: F811
    page = real_page
    add_teammates(page)
    page.go("build")
    page.locator("#mates summary").first.click()
    row = page.locator(".task").first
    row.get_by_role("button", name="Drop").focus()
    page.evaluate("""() => {
        const next = structuredClone(plan);
        next.together.teammates[0].last = "ran the tests";
        next.tasks.push({ ...next.tasks[0], id: "new", title: "Another task" });
        showEverything(next);
    }""")
    assert "ran the tests" in page.locator("#mates").inner_text(), "it was drawn again"
    assert page.locator("#mates details").evaluate_all("rows => rows.map((row) => row.open)") == [True, False]
    assert row.get_by_role("button", name="Drop").evaluate("button => button === document.activeElement")

    page.evaluate("() => { getSelection().selectAllChildren(document.querySelector('#mates .words')); }")
    chosen = page.evaluate("getSelection().toString()")
    page.evaluate("() => { const next = structuredClone(plan); next.together.teammates[0].last = 'pushed'; showEverything(next); }")
    assert chosen and page.evaluate("getSelection().toString()") == chosen, "nobody can copy a text that is drawn again"


def change_plan(page, change):
    """The server's answer, with what `change` does to it. Call page.evaluate("refresh()") to see something new at once."""
    def answer_changed(route):
        plan = route.fetch().json()
        change(plan)
        route.fulfill(json=plan)

    page.route("**/api/plan", answer_changed)


def test_only_the_button_with_the_name_does_it(project, real_page):  # noqa: F811
    page = real_page
    page.go("build")
    drop = page.locator(".task", has_text="Main path").get_by_role("button", name="Drop")
    drop.click()
    assert page.evaluate("document.activeElement.textContent") == "Cancel", "Enter alone changes nothing"
    page.keyboard.press("Escape")
    page.get_by_role("dialog").wait_for(state="hidden")
    assert drop.evaluate("button => button === document.activeElement"), "people who use the keyboard stay at their place"
    drop.click()
    assert 'Drop the task "Main path"?' in answer(page, "Cancel")
    page.evaluate("refresh()")
    assert drop.count() == 1
    drop.click()
    answer(page, "Drop the task")
    page.get_by_text("Every free task is taken.").wait_for()
    assert [task["status"] for task in read_tasks(read_board(project)).values() if task["title"] == "Main path"] == ["dropped"]


def test_a_long_list_opens_with_a_click_and_stays_open(real_page):  # noqa: F811
    page, count = real_page, 20

    def add_many(plan):
        plan["tasks"] = [{**plan["tasks"][0], "id": str(number), "title": f"Task {number}", "by_hand": False, "holder": ""} for number in range(count)]

    change_plan(page, add_many)
    page.go("build")
    page.get_by_role("button", name="Show 17 more").click()
    shown = page.locator(".task:visible")
    assert shown.count() == 20
    count = 21
    page.evaluate("refresh()")
    page.get_by_role("heading", name="Free to take (21)").wait_for()
    assert shown.count() == 21, "it stays open when a task is added"
    page.get_by_role("button", name="Show fewer").click()
    assert shown.count() == 3


def test_big_numbers_and_far_days_are_readable(worker, real_page):  # noqa: F811
    page = real_page
    page.go("tonight")
    field, start = page.locator("#first-form [name=tokens]"), page.get_by_role("button", name="Go for first place: work until we lead")
    field.wait_for()
    assert field.input_value() == "3,000,000"
    field.fill("5")
    start.click()
    assert field.evaluate("field => field.validationMessage") == "Write a number between 10,000 and 20,000,000." and worker.started is None
    field.fill("2500000")
    page.keyboard.press("Tab")
    assert field.input_value() == "2,500,000"
    start.click()
    page.get_by_text("Your agents have started.").wait_for()
    assert worker.started[0][-2:] == ["--max-tokens", "2500000"]

    left = lambda days: page.evaluate("days => describeLeft(Date.now() / 1000 + days * 86400 + 30)", days)
    assert (left(0.5), left(5)) == ("12 h 0 min left", "5 days left")
    assert re.fullmatch(r"Until .*20\d\d.*", left(400)), "nobody can picture 400 days"


def test_a_sticker_means_that_the_stage_is_done(real_page):  # noqa: F811
    """Submit had one without a video and with a broken check, and Proof with 1 of 2 claims verified."""
    page = real_page
    page.go("submit")
    page.locator("#submission").wait_for()

    def look(name, step="done", part="done", **changes):
        return page.evaluate("""([name, changes]) => {
            showEverything({ ...structuredClone(plan), ...changes });
            return [describeStage(name)[0], document.querySelector(`#pages [data-stage=${name}]`).classList.contains("earned")];
        }""", [name, {"step": step, "part": part, **changes}])

    video, passed, good = {"seconds": 171, "person": "me"}, {"problems": [], "passed": ["the tests"], "skipped": [], "tested": True, "is_old": False}, {"problems": [], "is_old": False}
    assert look("submit", video=None, check=passed, final=good) == ["No video yet", False]
    assert look("submit", video=video, check={**passed, "problems": ["The tests fail"]}, final=good) == ["The check has 1 problem", False]
    assert look("submit", video=video, check=passed, final=None) == ["Answers are ready", False], "no stranger has looked at it yet"
    assert look("submit", video=video, check=passed, final=good) == ["Answers are ready", True]
    claims = lambda *states: [{"id": str(number), "claim": "x", "how": "y", "proof": "z", "time": 1, "task": "", "verified": state} for number, state in enumerate(states)]
    assert look("proof", evidence=claims(True, False), tasks=[]) == ["1 of 2 verified", False]
    assert look("proof", evidence=claims(True, True), tasks=[]) == ["2 of 2 verified", True]
    assert look("proof", "evidence", "evidence", evidence=claims(True, True), tasks=[])[1] is False, "the next step belongs to it, so something is missing"


def test_a_new_project_asks_for_a_team_first_and_hides_the_stages(project, real_page):  # noqa: F811
    """Whoever was invited landed in an empty project, and the button to join was the last one on Team."""
    page = real_page
    change_plan(page, lambda plan: plan.update(brief=None, idea=None, step="read", part="read", repository="asha/menu-guard"))
    choice = page.locator("#no-team")
    for name in ("tonight", "team"):
        page.go(name)
        page.get_by_role("button", name="Join the team").wait_for()
        assert choice.bounding_box()["y"] < 400
    page.evaluate("showEverything({ ...structuredClone(plan), installed: ['claude'] })")
    assert page.get_by_role("button", name=re.compile("alone|solo")).count() == 1  # with one agent there is nothing to choose, so it isn't offered twice
    names = page.locator("#pages a:visible b")
    assert names.all_inner_texts() == ["Tonight", "Team", "Agents"]
    page.get_by_role("button", name="Show the nine stages").click()
    assert names.count() == 12 and page.evaluate("document.activeElement.dataset.stage") == "rules"
    page.go("rules")
    page.locator("#rules-empty").wait_for()
    assert not choice.is_visible()
    page.go("tonight")
    page.get_by_role("button", name="I play alone").click()
    assert "only this agent works" in answer(page, "Play alone")
    choice.wait_for(state="hidden")
    assert get(project, "solo") == "claude"


def test_the_chat_stands_beside_the_page_and_not_on_it(real_page):  # noqa: F811
    page = real_page
    for width in (1100, 1280, 1600):
        page.set_viewport_size({"width": width, "height": 700})
        page.go("build")
        if not page.locator("#talk").is_visible():
            page.locator("#talk-open").click()
        chat = page.locator("#talk").bounding_box()
        for button in page.locator("main button:visible").all():
            box = button.bounding_box()
            assert box["x"] + box["width"] <= chat["x"], f"{button.inner_text()} at {width}"


def test_a_window_does_what_it_said_although_the_page_went_on(real_page):  # noqa: F811
    """The browser's own windows stopped the page. Ours don't, so the next step or the task can change while a person reads the question."""
    page, sent = real_page, []
    page.route("**/api/plan/*", lambda route: sent.append(route.request.post_data_json) or route.fulfill(json={}))
    page.route("**/api/room/share", lambda route: sent.append(route.request.post_data_json) or route.fulfill(json={"id": 1}))
    page.go("tonight")
    page.locator("#start-step").wait_for()

    def change(before, press, after, button):
        page.evaluate("(changes) => showEverything({ ...structuredClone(plan), ...changes })", before)
        page.evaluate(press)
        page.evaluate("(changes) => showEverything({ ...structuredClone(plan), ...changes })", after)
        answer(page, button)
        page.wait_for_timeout(50)
        return sent.pop()

    skipped = change({"step": "video", "can_skip": True}, "find('skip-step').click()", {"step": "submit"}, "Skip this step")
    assert skipped == {"step": "video"}
    freed = change({"step": "video", "holder": "ravi/codex"}, "find('free-step').click()", {"step": "submit", "holder": "asha/claude"}, "Take this step over")
    assert freed == {"name": "video", "holder": "ravi/codex"}
    page.evaluate("() => { shownTask = 3; shownGoal = 'The login'; shareHandoff(); shownTask = 4; }")
    assert "The login" in answer(page, "Share the task")
    page.wait_for_timeout(50)
    assert sent == [{"task": 3}]


def test_a_form_shows_why_it_did_not_work(real_page):  # noqa: F811
    """The reason stood below the window, so the button seemed to do nothing."""
    page = real_page
    page.route("**/api/plan/note", lambda route: route.fulfill(status=400, json={"detail": "Write what you decided."}))
    page.go("team")
    field = page.get_by_label("Every agent of the team hears this")
    field.fill("Use blue")
    size = {"width": 1280, "height": int(field.bounding_box()["y"] + field.bounding_box()["height"]) + 4}
    page.set_viewport_size(size)  # the field is the last thing in the window
    page.keyboard.press("Enter")
    reason = page.get_by_text("Write what you decided.")
    reason.wait_for()
    box = reason.bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= size["height"]


def test_gits_own_words_are_one_click_away(real_page):  # noqa: F811
    """"fatal: '...' does not appear to be a git repository" says nothing to somebody at 3 a.m."""
    page, problem = real_page, "fatal: 'nowhere.git' does not appear to be a git repository"

    def answer_changed(route):
        project = route.fetch().json()
        route.fulfill(json={**project, "team": {"repository": "asha/team", "last_saved": None, "problem": problem}})

    page.route("**/api/project", answer_changed)
    page.go("agents")
    team = page.locator("#team")
    team.get_by_text("couldn't reach the team's repository").wait_for()
    assert not team.get_by_text("fatal:").is_visible()
    team.get_by_text("What Git said").click()
    assert team.get_by_text("fatal:").is_visible()
    problem = "asha/team isn't private, so Allnighter sent nothing."
    page.evaluate("refresh()")
    team.get_by_text("Team: not up to date. asha/team isn't private, so Allnighter sent nothing.").wait_for()


def test_the_team_chooses_until_when_features_are_built(project, real_page):  # noqa: F811
    page = real_page
    page.go("tonight")
    page.get_by_role("button", name="New features stop").click()
    window = page.get_by_role("dialog")
    assert "the video and the form come first" in window.inner_text()
    window.get_by_label("New features stop").select_option("Never: build them up to the deadline")
    window.get_by_role("button", name="Save for the team").click()
    page.get_by_role("button", name="New features until the deadline").wait_for()
    assert get(project, "brief")["finish_hours"] == 0


def test_a_refused_link_shows_the_way_out(project, worker, real_page):  # noqa: F811
    """The reason named another page, and the field for the text stood closed below it."""
    for name in ("brief", "idea"):
        put(project, name, None)
    worker.log.write_text("https://x.dev doesn't let programs read it. Copy its text, and paste it in the app, under the link.", encoding="utf-8")
    worker.job = {"name": "read", "started": time.time() - 3, "ended": time.time(), "result": "failed"}
    page = real_page
    page.go("tonight")
    page.locator("#pasted").wait_for(state="visible")
    assert "under the link" in page.locator("#job-last").inner_text()
    assert not page.locator("#job-open").is_visible(), "no agent began, so there is no conversation"
    assert page.locator("#read-own").is_visible(), "and whoever has an idea already reads where to say it"
    put(project, "handover", {"text": "", "files": 4})
    page.go("idea")
    page.get_by_label("Your idea, in your own words").wait_for(), "code alone doesn't say what we want"


def test_the_bar_says_what_the_agent_did(worker, real_page):  # noqa: F811
    """It showed only the last line, which is about the push."""
    worker.log.write_text("Claude Code, 4.0 minutes, 9,000 new tokens: The login works now.\nPushed to GitHub.\n", encoding="utf-8")
    worker.job = {"name": "step", "step": "build", "started": time.time() - 240, "ended": time.time(), "result": "finished"}
    real_page.go("tonight")
    real_page.locator("#job-last").get_by_text("The login works now. Pushed to GitHub.").wait_for()


def test_it_says_what_we_go_on_with_and_where_we_find_it_again(real_page):  # noqa: F811
    page, sent = real_page, []
    page.route("**/api/plan/open", lambda route: sent.append(route.request.post_data_json) or route.fulfill(json={}))
    add_teammates(page)
    page.go("tonight")
    page.locator("#mates").get_by_role("button", name="Go on with it").wait_for()
    page.evaluate("""() => {
      const mate = plan.together.teammates[1];
      Object.assign(mate, { goal: "The hackathon's step 'fix'", text: "Claude Code stopped at its usage limit: The hackathon's step 'fix'", files: ["menu.py"], more: 3, agent: "codex" });
      showEverything({ ...structuredClone(plan), waiting: [{ page: "agents", folder: "C:/x/shop-ravi-7", text: "You went on with ravi's work." }] });
      document.querySelector("#mates .stopped button").click();
    }""")
    assert "step 'fix'" not in page.locator("#mates").inner_text()
    said = answer(page, "Go on with it")
    assert "step 'fix'" not in said and "4 changed files" in said and "ravi's Codex stopped" in said and "your own files stay as they are" in said
    page.evaluate("() => showEverything({ ...structuredClone(plan), waiting: [{ page: 'agents', folder: 'C:/x/shop-ravi-7', text: \"You went on with ravi's work.\" }] })")
    page.locator("#waiting").get_by_role("button", name="Open it again").click()
    page.wait_for_timeout(100)
    assert [(item.get("continue_task"), item.get("folder")) for item in sent] == [("7", None), (None, "C:/x/shop-ravi-7")]
