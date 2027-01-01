"""The small things on the page that people notice: its own windows, nothing jumps away while it draws itself again, long lists, readable numbers, and ticks only for what is done."""
import base64
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from allnighter.board import claim, get, put, read_board
from allnighter.hackathon import read_tasks, save
from allnighter.settings import read_settings
from tests.test_hackathon import TASK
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
    page.go("tonight")
    page.locator("#mates summary").first.click()
    page.go("build")
    page.evaluate("""() => {
        const next = structuredClone(plan);
        next.together.teammates[0].last = "ran the tests";
        next.tasks.push({ ...next.tasks[0], id: "new", title: "Another task" });
        showEverything(next);
    }""")
    assert "ran the tests" in page.locator("#mates").text_content(), "it was drawn again"
    assert page.locator("#mates details").evaluate_all("rows => rows.map((row) => row.open)") == [True]

    page.go("tonight")
    page.evaluate("() => { getSelection().selectAllChildren(document.querySelector('#mates summary .words')); }")
    chosen = page.evaluate("getSelection().toString()")
    page.evaluate("() => { const next = structuredClone(plan); next.together.teammates[0].last = 'pushed'; showEverything(next); }")
    assert chosen and page.evaluate("getSelection().toString()") == chosen, "nobody can copy a text that is drawn again"


def test_an_open_task_stays_with_the_keyboard_when_it_is_drawn_again(real_page):  # noqa: F811
    page = real_page
    add_teammates(page)
    page.go("build")
    page.locator(".task button.row").last.click()
    more, panel = page.get_by_label("More about this task"), page.locator("#task-panel")
    more.focus()
    page.evaluate("""() => {
        const next = structuredClone(plan);
        for (const task of next.tasks) task.holder = "asha/codex";
        next.tasks.push({ ...next.tasks[0], id: "new", title: "Another task" });
        showEverything(next);
    }""")
    assert panel.is_visible() and "asha's Codex is on it" in panel.inner_text() and more.evaluate("button => button === document.activeElement")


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
    row, more, drop = page.locator(".task button", has_text="Main path"), page.get_by_label("More about this task"), page.get_by_role("button", name="Drop", exact=True)
    task_id = next(task_id for task_id, task in read_tasks(read_board(project)).items() if task["title"] == "Main path")
    claim(project, f"claim/{task_id}", "asha/claude", 60)
    row.click()
    page.get_by_text("asha's Claude Code is on it").first.wait_for()
    more.click()
    drop.click()
    assert page.evaluate("document.activeElement.textContent") == "Cancel", "Enter alone changes nothing"
    page.keyboard.press("Escape")
    page.get_by_role("dialog").wait_for(state="hidden")
    assert more.evaluate("button => button === document.activeElement"), "people who use the keyboard stay at their place"
    assert page.locator("#task-panel").is_visible(), "Escape closed only the window on top"
    more.click()
    drop.click()
    assert 'Drop the task "Main path"?' in answer(page, "Cancel")
    page.evaluate("refresh()")
    assert row.count() == 1
    more.click()
    drop.click()
    answer(page, "Drop the task")
    row.wait_for(state="detached")
    assert read_tasks(read_board(project))[task_id]["status"] == "dropped" and not page.locator("#task-panel").is_visible()


def test_undo_takes_the_place_of_a_question(project, real_page):  # noqa: F811
    page = real_page
    page.go("build")
    row, more = page.locator(".task button", has_text="Main path"), page.get_by_label("More about this task")
    status = lambda: next(task["status"] for task in read_tasks(read_board(project)).values() if task["title"] == "Main path")
    for name, became in (("Drop", "dropped"), ("Mark as done", "done")):
        row.click()
        more.click()
        page.get_by_role("button", name=name, exact=True).click()
        page.locator("#toast").get_by_role("button", name="Undo").wait_for()
        assert status() == became and page.get_by_role("dialog").count() == 0
        page.get_by_role("button", name="Undo").click()
        page.wait_for_function("plan.tasks.some((task) => task.title === 'Main path' && task.status === 'open')")
    page.get_by_label("More on the page Tasks").click()
    assert page.get_by_role("button", name="Show dropped tasks").count() == 0
    page.keyboard.press("Escape")
    row.click()
    more.click()
    page.get_by_role("button", name="Drop", exact=True).click()
    row.wait_for(state="detached")
    page.get_by_label("More on the page Tasks").click()
    page.get_by_role("button", name="Show dropped tasks").click()
    page.get_by_role("button", name='Open "Main path" again').click()
    row.wait_for()
    assert status() == "open"


def test_a_task_opens_beside_the_list_and_the_address_keeps_it(project, real_page):  # noqa: F811
    page = real_page
    save(project, "tasks", [{**TASK, "title": "Second", "first": False}])
    page.set_viewport_size({"width": 1280, "height": 800})
    page.go("build")
    panel, name = page.locator("#task-panel"), page.locator("#task-name")
    first, second = page.locator(".task button", has_text="Main path"), page.locator(".task button", has_text="Second")
    first.click()
    assert name.evaluate("title => title === document.activeElement") and first.get_attribute("aria-current") == "true"
    assert page.locator("main button:visible").evaluate_all("buttons => Math.max(...buttons.map((button) => button.getBoundingClientRect().right))") <= panel.bounding_box()["x"]
    second.click()
    assert name.inner_text() == "Second"
    link = page.url
    page.go_back()
    panel.wait_for(state="hidden")
    assert page.url.endswith("#/build"), "one step back closes it, also after a second task"
    page.goto("about:blank")
    page.goto(link)
    panel.wait_for()
    assert name.inner_text() == "Second", "a link opens it"
    page.keyboard.press("Escape")
    assert not panel.is_visible() and second.evaluate("row => row === document.activeElement")
    page.keyboard.press("k")
    assert first.evaluate("row => row === document.activeElement")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    panel.wait_for()
    assert name.inner_text() == "Second"
    page.keyboard.press("c")
    field = page.get_by_label("What to do")
    field.wait_for()
    page.keyboard.type("jck")
    assert field.input_value() == "jck", "letters are letters in a field"
    page.keyboard.press("Escape")
    assert panel.is_visible()
    page.evaluate("() => { const next = structuredClone(plan); next.tasks = next.tasks.filter((task) => task.title !== 'Second'); showEverything(next); }")
    assert not panel.is_visible() and page.url.endswith("#/build"), "somebody else dropped it"


def test_an_agent_starts_on_the_task_that_is_open(project, worker, real_page):  # noqa: F811
    page = real_page
    page.go("build")
    page.locator(".task button", has_text="Main path").click()
    page.get_by_role("button", name="Start with Claude Code").click()
    page.wait_for_function("plan.tasks.some((task) => task.title === 'Main path' && task.person === 'me')")
    task_id = page.evaluate("plan.tasks.find((task) => task.title === 'Main path').id")
    assert worker.started == [["run", "--rounds", "1", "--mine", "--task", task_id, "--agents", "claude"]]


def test_a_long_list_opens_with_a_click_and_stays_open(real_page):  # noqa: F811
    page, count = real_page, 20

    def add_many(plan):
        plan["tasks"] = [{**plan["tasks"][0], "id": str(number), "title": f"Task {number}", "by_hand": False, "holder": ""} for number in range(count)]

    change_plan(page, add_many)
    page.go("build")
    page.get_by_role("button", name="Show 14 more").click()
    shown = page.locator(".task:visible")
    assert shown.count() == 20
    count = 21
    page.evaluate("refresh()")
    page.locator("#task-list .box", has_text="Next").locator(".count", has_text="21").wait_for()
    assert shown.count() == 21, "it stays open when a task is added"
    page.get_by_role("button", name="Show fewer").click()
    assert shown.count() == 6


def test_big_numbers_and_far_days_are_readable(project, worker, real_page):  # noqa: F811
    page = real_page
    page.go("tonight")
    page.get_by_role("button", name="More for this step").click()
    page.get_by_role("button", name="Autopilot settings").click()
    field, start = page.locator("#pilot-tokens"), page.get_by_role("button", name="Save and start Autopilot")
    field.wait_for()
    assert field.input_value() == "3,000,000"
    field.fill("5")
    start.click()
    assert field.evaluate("field => field.validationMessage") == "Write a number between 100,000 and 20,000,000." and worker.started is None
    field.fill("2500000")
    page.keyboard.press("Tab")
    assert field.input_value() == "2,500,000"
    start.click()
    page.locator("#toast", has_text="Autopilot is on").wait_for()
    assert read_settings(project)["autopilot"]["tokens"] == 2_500_000

    left = lambda days: page.evaluate("days => describeLeft(Date.now() / 1000 + days * 86400 + 30)", days)
    assert (left(0.5), left(5)) == ("12 h 0 min left", "5 days left")
    assert re.fullmatch(r"Until .*20\d\d.*", left(400)), "nobody can picture 400 days"


def test_a_tick_means_that_the_stage_is_done(real_page):  # noqa: F811
    """Submit had one without a video and with a broken check, and Proof with 1 of 2 claims verified."""
    page = real_page
    page.go("tonight")
    page.locator("#lid a").first.wait_for(state="attached")

    def look(name, step="done", part="done", **changes):
        return page.evaluate("""([name, changes]) => {
            showEverything({ ...structuredClone(plan), ...changes });
            return [describeStage(name)[0], document.querySelector(`#lid a[href="#/${name}"]`).textContent.includes("(done)")];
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


def test_a_new_project_asks_for_a_team_first(project, real_page):  # noqa: F811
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
    page.locator("#pilot-toggle").wait_for()

    def change(before, press, after, button):
        page.evaluate("(changes) => showEverything({ ...structuredClone(plan), ...changes })", before)
        page.evaluate(press)
        page.evaluate("(changes) => showEverything({ ...structuredClone(plan), ...changes })", after)
        answer(page, button)
        page.wait_for_timeout(50)
        return sent.pop()

    page.evaluate("showEverything({ ...structuredClone(plan), step: 'video', can_skip: true })")
    page.evaluate("skipStep()")
    page.locator("#toast button").click()  # it doesn't ask, because it can be taken back
    page.wait_for_timeout(100)
    assert sent == [{"step": "video"}, {"step": "video", "undo": True}]
    sent.clear()
    freed = change({"step": "video", "holder": "ravi/codex"}, "void takeOver()", {"step": "submit", "holder": "asha/claude"}, "Take over this step")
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
    page.get_by_role("button", name="Add a decision").click()
    field = page.get_by_label("What did you decide?")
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
    menu = page.get_by_role("button", name="More on the page Now")
    menu.click()
    page.get_by_role("button", name="When new features stop").click()
    window = page.get_by_role("dialog")
    assert "the video and the form come first" in window.inner_text()
    window.get_by_label("New features stop").select_option("No stop: build until the deadline")
    window.get_by_role("button", name="Save for the team").click()
    page.wait_for_function("plan.brief.freeze_time >= plan.brief.deadline_time")
    menu.click()
    assert "At the deadline" in page.get_by_role("button", name="When new features stop").inner_text()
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
    page.get_by_role("button", name="Describe your idea").click()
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
      document.querySelector("#mates .stopped > button").click();
    }""")
    assert "step 'fix'" not in page.locator("#mates").inner_text()
    said = answer(page, "Go on with it")
    assert "step 'fix'" not in said and "4 changed files" in said and "ravi's Codex stopped" in said and "your own files stay as they are" in said
    page.evaluate("() => showEverything({ ...structuredClone(plan), waiting: [{ page: 'agents', folder: 'C:/x/shop-ravi-7', text: \"You went on with ravi's work.\" }] })")
    page.locator("#waiting").get_by_role("button", name="Open it again").click()
    page.wait_for_timeout(100)
    assert [(item.get("continue_task"), item.get("folder")) for item in sent] == [("7", None), (None, "C:/x/shop-ravi-7")]


# ---------- What a tired student stumbled over ----------

def test_the_link_that_judges_open_is_asked_for_when_the_project_goes_online(project, real_page, monkeypatch):  # noqa: F811
    """The task was done, and nobody asked for the link that has to be handed in."""
    from allnighter import final_check

    trouble = "answers 404 to someone who isn't signed in"
    monkeypatch.setattr(final_check, "open_link", lambda link: trouble)
    save(project, "tasks", [{**TASK, "title": "Put the app online", "by_hand": True}])
    put(project, "demo", {"url": "http://localhost:3000", "steps": [{"click": "Go"}]})
    page = real_page
    page.go("check")
    page.get_by_text("Not online yet. So far it runs only on a laptop: http://localhost:3000").wait_for()
    page.go("tonight")
    page.locator("#waiting li", has_text="Put the app online").get_by_role("link").click()
    page.wait_for_function("document.activeElement.id === 'task-name' && document.activeElement.innerText === 'Put the app online'")  # the task itself is open, and not only its page
    done = page.get_by_role("button", name="Mark as done")

    def finish(link):
        done.click()
        page.get_by_label("The link", exact=True).fill(link)
        page.get_by_role("button", name="Finish the task").click()
        page.get_by_label("The link", exact=True).wait_for(state="hidden")

    finish("http://localhost:3000")
    page.get_by_text("Only this laptop can open this address.").wait_for()
    answer(page, "Close")
    finish("menu.example.app")
    assert "answers 404" in answer(page, "Close") and get(project, "online") == "https://menu.example.app"
    status = lambda: [task["status"] for task in read_tasks(read_board(project)).values() if task["title"] == "Put the app online"]
    assert status() == ["open"]
    trouble = ""
    done.click()  # the link is known now, so nobody is asked again
    page.wait_for_function("plan.tasks.find((task) => task.title === 'Put the app online').status === 'done'")
    page.go("check")
    page.locator("#online-text").get_by_role("link", name="https://menu.example.app").wait_for()


def test_nobody_confirms_what_they_cannot_see(project, real_page):  # noqa: F811
    """"docs/parents.jpg" was plain text, and one click made it "Verified"."""
    (project / "docs").mkdir()
    picture = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
    (project / "docs" / "parents.png").write_bytes(picture)
    (project / "docs" / "words.html").write_text("<script>parent.hacked = 1</script>")
    for number, proof in enumerate(["docs/parents.png", "docs/words.html", "docs/only-asha-has-it.jpg", "../secret.txt"]):
        put(project, f"evidence/e{number}", {"claim": f"Claim {number}", "proof": proof, "verified": False, "attached": True, "how": "the file exists", "time": time.time() + number})
    (project.parent / "secret.txt").write_text("secret")
    page = real_page
    page.go("proof")
    rows = page.locator("#evidence > li")
    rows.nth(3).wait_for()
    row = {number: rows.filter(has_text=f"Claim {number}") for number in range(4)}
    row[0].get_by_role("button", name="Confirm").click()
    page.wait_for_function("document.querySelector('.proof-picture img')?.naturalWidth === 1")
    assert page.get_by_role("button", name="Yes, it shows this").is_visible()
    answer(page, "Cancel")
    assert row[1].get_by_role("link", name="docs/words.html").count() == 1
    for number in (2, 3):
        assert row[number].get_by_role("button").count() == 0 and "isn't on this laptop yet" in row[number].inner_text()
    ask = lambda name: page.request.get(page.url.split("#")[0] + f"api/proof/{name}")
    assert ask("e1").headers["content-security-policy"] == "sandbox", "a teammate's file must not press our buttons"
    assert [ask(name).status for name in ("e2", "e3", "nothing")] == [404, 404, 404]


def test_our_agent_can_fit_our_change_in(real_page):  # noqa: F811
    """"ravi and you changed the same lines" had no button, and without an agent at work nobody heard it."""
    page, sent = real_page, []
    page.route("**/api/plan/talk", lambda route: sent.append(route.request.post_data_json) or route.fulfill(json={"saved": True, "said": ""}))
    add_teammates(page, "ravi and you changed the same lines of app.py: line 1.", "ravi and we changed the same lines of app.py. Change ours.")
    page.go("check")
    page.get_by_role("button", name="Let my agent fit it in").click()
    page.locator("#talk").wait_for(state="visible")
    assert sent == [{"text": "ravi and we changed the same lines of app.py. Change ours.", "page": "check", "agent": "claude"}]


def test_buttons_that_can_only_fail_are_off(project, real_page):  # noqa: F811
    page = real_page
    put(project, "rivals", [{"name": "a/b", "stars": 1, "pushed": "x", "sure": "listed"}])
    page.go("video")
    page.locator("#video-blank", has_text="finish the tasks first").wait_for()
    assert page.locator("#start-video").is_hidden()
    page.get_by_label("More on the page Video").click()
    assert not page.get_by_role("button", name="Make preview pictures").count()
    page.keyboard.press("Escape")
    page.go("rank")
    page.locator("#rank-blank", has_text="your project has none yet").wait_for()
    assert page.locator("#start-rank").is_hidden()
    (project / "README.md").write_text("# Menu Guard")
    folder = project / ".allnighter" / "video"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "story.json").write_text('{"scenes": [{"say": "Hello"}]}')
    page.evaluate("refresh()")
    page.locator("#start-rank").wait_for()
    assert page.locator("#start-rank").is_enabled()
    page.go("video")
    page.locator("#start-video").wait_for()
    assert page.locator("#start-video").is_enabled()
    page.get_by_label("More on the page Video").click()
    page.get_by_role("button", name="Make preview pictures").wait_for()


def test_the_next_task_has_a_name_and_says_what_a_teammate_left(project, real_page):  # noqa: F811
    page = real_page
    page.go("build")
    page.locator(".task", has_text="Main path").wait_for()

    def leave(plan):
        plan["together"]["teammates"] = [{
            "name": "meera", "state": "stopped", "text": "Claude Code stopped", "files": [], "more": 0, "by_hand": False, "task": "7", "agent": "claude", "goal": "Main path", "last": "",
            "saved": time.time() - 3000, "seen": time.time(), "shares": True, "planned": plan["next_task"]}]

    change_plan(page, leave)
    page.evaluate("refresh()")
    page.locator(".task", has_text="meera began this and stopped").get_by_role("button").click()
    row = page.locator("#task-panel", has_text="meera began this and stopped 50 min ago.")
    assert "Whoever takes it starts from that work." in row.inner_text()
    row.get_by_role("button", name="Go on with it").click()
    assert "Go on with meera's work: Main path?" in answer(page, "Cancel")


def test_the_keyboard_reaches_the_content_and_stays_there(worker, real_page):  # noqa: F811
    """"Skip to the content" led to the page Overview, and after a click on "Let Claude Code do it" the keyboard was nowhere."""
    page = real_page
    page.go("build")
    page.locator("#now-title", has_text="Build next").wait_for()
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "main" and page.url.endswith("#/build")
    worker.log.write_text("Round 1", encoding="utf-8")
    page.route("**/api/plan/start", lambda route: (setattr(worker, "job", {"name": "step", "step": "build", "started": time.time(), "ended": None, "result": ""}), route.fulfill(json={"saved": True, "said": ""})))
    page.get_by_role("button", name="More for this step").focus()
    page.keyboard.press("Enter")
    before = page.evaluate("scrollY")
    page.keyboard.press("Enter")  # the first row: only this step
    page.wait_for_function("document.activeElement.id === 'job'")
    assert page.evaluate("scrollY") == before, "the bar is always in view, so the page needn't move"
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id") == "job-watch"
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id") == "job-stop"


def test_a_closed_message_does_not_come_back(worker, real_page):  # noqa: F811
    page = real_page
    worker.log.write_text("Saved the brief.", encoding="utf-8")
    worker.job = {"name": "read", "step": "read", "started": time.time() - 20, "ended": time.time(), "result": "finished"}
    page.go("tonight")
    page.locator("#job-title", has_text="Reading the hackathon: finished after 20 s").wait_for()
    page.locator("#job-close").click()
    page.reload()
    page.locator("#now-title").wait_for()
    assert not page.locator("#job").is_visible()
    worker.job = {**worker.job, "started": time.time() - 1}
    page.evaluate("refresh()")
    page.locator("#job").wait_for(state="visible")


def test_whoever_wants_a_team_reads_what_comes_next(real_page):  # noqa: F811
    """The question "a team, or alone?" just stood there again, so the button seemed to do nothing."""
    page = real_page
    change_plan(page, lambda plan: plan.update(repository="", has_team=False))
    page.go("tonight")
    page.get_by_role("button", name="Play with a team").click()
    page.get_by_role("heading", name="Now put this project on GitHub").wait_for()
    assert page.url.endswith("#/team") and page.evaluate("document.activeElement.id") == "repository"
    assert not page.locator("#start-team").is_visible()


def test_on_a_phone_the_next_step_comes_first(real_page):  # noqa: F811
    page = real_page
    add_teammates(page, "asha and you changed the same lines of menu.py: line 5.")
    page.set_viewport_size({"width": 390, "height": 800})
    top = lambda name: page.locator(name).bounding_box()["y"]
    page.go("tonight")
    page.locator("#mates li").first.wait_for()
    assert top("#together") < top("#now") < top("#needs") < top("#mates-block") and top("#pilot-toggle") < 800


def test_the_page_says_when_everybody_can_join_and_what_research_still_needs(project, real_page):  # noqa: F811
    page = real_page
    for key in ("idea", "winners"):
        put(project, key, None)
    put(project, "handover", {"text": "An app that reads menus", "files": 0, "person": "krish"})
    put(project, "claim/adopt", "krish/claude")
    for key, value in (("rivals", [{"name": "a/b", "title": "B", "description": "", "stars": 0}]), ("hunt", {"learned": []}), ("claim/research", "krish/claude")):
        put(project, key, value)
    page.go("idea")
    page.get_by_text('krish said: "An app that reads menus"').wait_for()
    page.go("research")  # the card stands on the page of the step
    page.locator("#now-text", has_text="up to 3 of you can do that at the same time").wait_for()
    page.go("tonight")
    page.locator("#now").wait_for()


def test_what_a_person_knows_reaches_the_agents(project, real_page):  # noqa: F811
    page = real_page
    put(project, "idea", None)
    page.go("idea")
    page.get_by_role("button", name="More for this step").click()
    page.get_by_role("button", name="Tell the agents what you know").click()
    page.locator("#about").fill("We know <b>maps</b>")
    page.get_by_role("button", name="Save for the agents").click()
    page.locator("#toast", has_text="Saved. Every agent").wait_for()
    page.locator("#now-list", has_text="You: We know <b>maps</b>").wait_for()
    assert get(project, "about/me") == "We know <b>maps</b>"


def test_an_idea_can_be_corrected(project, real_page):  # noqa: F811
    page = real_page
    put(project, "idea", None)
    put(project, "handover", {"text": "An app that reads menus", "files": 0})
    page.go("idea")
    page.get_by_role("button", name="Change your idea").click()
    field = page.get_by_label("Your idea, in your own words")
    assert field.input_value() == "An app that reads menus" and field.evaluate("field => field === document.activeElement")
    field.fill("An app that reads menus aloud")
    page.get_by_role("button", name="Start from this").click()
    page.get_by_text('You said: "An app that reads menus aloud"').wait_for()
    assert not field.is_visible()
    page.go("tonight")
    page.locator("#now-list", has_text="An app that reads menus aloud").wait_for()


def test_the_judges_are_one_click_from_the_rules_and_named_beside_the_idea(project, real_page):  # noqa: F811
    page = real_page
    people = [{"who": "Dr. Nair", "work": "pediatrician", "cares": "whether a parent can use it alone at night.", "source": "https://example.com"}]
    put(project, "winners", {**(get(project, "winners") or {}), "judges": {"how": "They watch the video first.", "people": people, "notice": ["A clear first screen"]}})
    page.go("rules")
    page.get_by_role("link", name="Who judges, and what they care about").click()
    page.wait_for_function("document.activeElement.id === 'judges'")
    page.go("idea")
    page.locator("#chosen-more summary").click()
    page.locator("#chosen-facts", has_text="Dr. Nair cares about whether a parent can use it alone at night").wait_for()


def test_what_needs_a_person_has_one_button(project, real_page):  # noqa: F811
    page = real_page
    save(project, "tasks", [{**TASK, "title": "Ask a doctor", "by_hand": True}])
    add_teammates(page)
    page.go("tonight")
    row = page.locator("#waiting li.row", has_text="Ask a doctor")
    owner = lambda: next(task.get("person", "") for task in read_tasks(read_board(project)).values() if task["title"] == "Ask a doctor")
    row.get_by_role("button", name="I'll do it").click()
    row.get_by_role("button", name="Mark as done").wait_for()
    assert owner() == "me"
    page.locator("#toast button").click()
    row.get_by_role("button", name="I'll do it").wait_for()
    assert not owner()
    page.evaluate("() => { const next = structuredClone(plan); next.tasks.find((task) => task.title === 'Ask a doctor').person = 'ravi'; showEverything(next); }")
    page.get_by_text("Your teammates (1)").click()
    assert "Needs ravi" in row.inner_text() and row.get_by_role("button").count() == 0


def test_a_prepared_task_opens_before_anybody_marks_it_as_done(project, real_page):  # noqa: F811
    page = real_page
    save(project, "tasks", [{**TASK, "title": "Write to 5 doctors", "by_hand": True, "person": "me", "ready": "Dear doctor, would you try this for 5 minutes?"}])
    page.go("tonight")
    row = page.locator("#waiting li.row", has_text="Write to 5 doctors")
    row.get_by_role("button", name="Open", exact=True).click()
    page.get_by_text("Dear doctor, would you try this").wait_for()
    page.get_by_role("button", name="Mark as done").first.wait_for()


def test_somebody_silent_is_not_counted_as_working(real_page):  # noqa: F811
    page = real_page
    add_teammates(page)
    page.go("tonight")
    page.locator("#mates li", has_text="Claude Code: Read a photo of a menu, for").wait_for()
    page.evaluate("() => { const next = structuredClone(plan); next.together.teammates[0].state = 'no news'; showEverything(next); }")
    assert "No news for" in page.locator("#mates .words", has_text="asha").inner_text()


def test_every_page_says_that_nobody_handed_in_the_entry_until_somebody_did(project, real_page):
    page = real_page
    page.go("tonight")
    page.locator("#now-title").wait_for()
    assert page.locator("#hand-in").is_hidden(), "too early"

    put(project, "brief", {**get(project, "brief"), "deadline_time": time.time() + 1800, "started": time.time() - 10 * 3600})
    page.go("research")
    page.reload()
    page.locator("#hand-in").wait_for()
    assert re.match(r"Only \d+ min left, and nobody has said that the entry is submitted", page.locator("#hand-in").inner_text())
    page.get_by_role("link", name="I have submitted it").click()
    page.get_by_role("button", name="Yes, it's submitted").click()
    page.locator("#submitted-undo").wait_for()
    assert page.locator("#hand-in").is_hidden() and page.locator("#submitted-text").inner_text().startswith("You said so")
    page.locator("#submitted-undo").click()
    page.locator("#hand-in").wait_for()


def test_the_page_shows_what_the_organisers_changed(project, real_page):
    put(project, "rules_changed", {"new": ["Extended: submissions close <b>on Monday</b>"], "lost": ["the deadline"], "time": 1})
    page = real_page
    page.go("tonight")
    page.locator("#now-title", has_text="The organisers changed something").wait_for()
    assert "Extended: submissions close <b>on Monday</b>" in page.locator("#now-list").inner_text()


def test_before_the_start_a_person_can_say_that_code_is_allowed(project, real_page):
    brief = get(project, "brief")
    begins = datetime.fromtimestamp(time.time() + 50 * 3600, timezone.utc).isoformat()
    put(project, "brief", {**brief, "begins": begins, "deadline_time": time.time() + 90 * 3600, "team_size": [2, 4], "final": {"when": "x", "time": time.time() + 200 * 3600, "how": "10 minutes live"},
                           "hand_ins": [{"what": "Slides <b>for round 1</b>", "due": time.time() + 80 * 3600, "form": "pdf"}]})
    page = real_page
    page.go("tonight")
    page.locator("#now-title", has_text="The hackathon hasn't begun yet").wait_for()
    assert "It begins on" in page.locator("#now-text").inner_text()
    page.locator("#allow-early").click()
    page.get_by_role("button", name="Yes, start building").click()
    page.locator("#allow-early").wait_for(state="hidden")
    assert get(project, "early_allowed") is True and "Slides <b>for round 1</b>" in page.locator("body").inner_html().replace("&lt;", "<").replace("&gt;", ">")


def test_every_page_stays_dark_even_with_light_saved(real_page):
    page = real_page
    page.emulate_media(color_scheme="light")
    page.go("settings")
    page.evaluate('localStorage.setItem("theme", "light")')
    page.reload()
    scheme = "getComputedStyle(document.documentElement).colorScheme"
    assert page.evaluate(scheme) == "dark"
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    assert not page.locator("#themes").count()
