"""The switch Autopilot, the first steps, the board of tasks and the page Activity, as a person sees them in the browser."""
import json
import re
import time

from allnighter.board import get, put, read_board
from allnighter.hackathon import read_tasks, save
from allnighter.sessions import note_session
from allnighter.settings import read_settings
from tests.test_hackathon import TASK
from tests.test_page_details import change_plan
from tests.test_plan_page import add_teammates, answer, project, real_page, wait_for, worker  # noqa: F401 (fixtures)


def is_on(project):  # noqa: F811
    return bool(read_settings(project)["autopilot"].get("on"))


def test_one_switch_on_every_page_turns_it_on_and_off(project, worker, real_page):  # noqa: F811
    page = real_page
    page.go("rules")
    switch = page.get_by_role("switch", name="Autopilot")
    assert switch.get_attribute("aria-checked") == "false"
    switch.click()
    said = answer(page, "Cancel")
    assert "At most 3,000,000 new tokens a day" in said and "never submits or posts anything" in said and not is_on(project)
    switch.click()
    answer(page, "Start it")
    page.locator("#toast", has_text="Autopilot is on").wait_for()
    assert switch.get_attribute("aria-checked") == "true" and is_on(project)
    switch.click()  # nothing runs, so nothing can be lost
    page.locator("#pilot-word", has_text="Off").wait_for()
    assert not is_on(project)
    switch.click()
    wait_for(lambda: is_on(project)), "the second time it doesn't ask again"


def test_whoever_turns_it_off_decides_about_the_step_that_runs(project, worker, real_page):  # noqa: F811
    page, sent = real_page, []
    page.route("**/api/plan/autopilot", lambda route: sent.append(route.request.post_data_json) or route.fulfill(json={"saved": True, "said": ""}))

    def work(plan):
        plan["autopilot"].update(on=True, state="working", since=1, doings=["Runs the tests", "Edits <b>app.py</b>"])
        plan["job"] = {"name": "autopilot", "step": "fix", "started": time.time() - 90, "ended": None, "result": "", "lines": ["  > pytest"], "doing": "Runs the tests", "can_ask": False}
        plan["people"][0]["work"] = [{"agent": "claude", "step": "test-user", "title": "", "what": "", "since": time.time() - 60, "beside": False}]

    change_plan(page, work)
    page.go("tonight")
    page.locator("#now-state", has_text="Autopilot is working").wait_for()
    assert "Try to break it" in page.locator("#now-title").inner_text() and "Edits <b>app.py</b>" in page.locator("#pilot-doings").inner_text(), "text, never HTML"
    assert not page.locator("#pilot-toggle").is_visible(), "nobody has to press anything"
    page.go("rules")  # the Overview says it in its card, the other pages in the bar
    page.locator("#job-stop").wait_for()
    assert page.locator("#job-title").inner_text().startswith("Autopilot: Try to break it") and page.locator("#job-last").inner_text() == "Runs the tests"
    page.locator("#job-stop").click()
    page.get_by_label("Let the agent finish the step").uncheck()
    answer(page, "Turn it off")
    page.get_by_role("switch").click()
    answer(page, "Turn it off")
    page.go("tonight")
    page.get_by_role("button", name="Stop after this step").click()  # nothing gets lost, so it doesn't ask
    page.wait_for_timeout(300)
    assert sent == [{"on": False, "finish": False}, {"on": False, "finish": True}, {"on": False, "finish": True}]


def test_the_card_has_one_main_button_that_fits(project, worker, real_page):  # noqa: F811
    page = real_page
    page.go("tonight")
    page.locator("#now-title").wait_for()
    look = lambda changes, pilot={}: page.evaluate("""([changes, pilot]) => {
        window.before ??= structuredClone(plan);
        const next = structuredClone(window.before);
        showEverything({ ...next, ...changes, autopilot: { ...next.autopilot, ...pilot } });
        return [...document.querySelectorAll("#now .main")].filter((button) => button.offsetParent).map((button) => button.textContent);
    }""", [changes, pilot])
    limit = {"on": True, "state": "limit", "text": "Today's limit of 3,000,000 new tokens is used."}
    choose = {"step": "choose", "part": "idea", "idea": None}
    assert look({}) == ["Start Autopilot"] and look(choose) == ["Open Idea"]
    assert look({}, limit) == ["Change the limit"] and "Today's limit" in page.locator("#now-text").inner_text()
    assert look({}, {"on": True, "state": "paused", "text": "It tries again at 14:30."}) == ["Try it now"]
    failed = {"name": "step", "step": "", "started": 1, "ended": 2, "result": "failed", "lines": ["You've hit your session limit."], "doing": "", "can_ask": False}
    for available, advice in ((["claude"], "Try again when"), (["claude", "antigravity"], "Choose another agent")):
        agents = page.evaluate("ids => before.agents.map(agent => ({...agent, here: ids.includes(agent.id)}))", available)
        assert look({"job": failed, "agents": agents}) == ["Start Autopilot"]
        assert f"session limit. {advice}" in page.locator("#now-text").inner_text()


def test_only_this_step_stands_in_the_menu(project, worker, real_page):  # noqa: F811
    page, sent = real_page, []
    page.route("**/api/plan/start", lambda route: sent.append(route.request.post_data_json) or route.fulfill(json={"saved": True, "said": ""}))
    page.go("tonight")
    page.get_by_role("button", name="More for this step").click()
    page.get_by_role("button", name="Only this step").click()
    page.wait_for_timeout(300)
    assert sent == [{"what": "step", "agent": "claude"}]

    change_plan(page, lambda plan: plan.update(job={"name": "test", "started": time.time(), "ended": None, "result": "", "lines": [], "doing": "", "can_ask": False}))
    page.reload()
    page.locator("#job-stop").wait_for()
    page.get_by_role("button", name="More for this step").click()
    page.get_by_role("button", name="Queue the next step").click()
    wait_for(lambda: len(sent) == 2)
    assert sent[1] == sent[0]


def test_its_settings_stay_while_the_page_draws_itself_again(project, real_page):  # noqa: F811
    page = real_page
    page.go("tonight")
    page.get_by_role("button", name="More for this step").click()
    page.get_by_role("button", name="Autopilot settings").click()
    page.get_by_label("My tasks").check()
    page.get_by_label("Save tokens").check()
    page.evaluate("refresh()")
    page.evaluate("showEverything(structuredClone(plan))")
    assert page.get_by_label("My tasks").is_checked()
    page.get_by_role("button", name="Save and start Autopilot").click()
    page.locator("#toast", has_text="My tasks").wait_for()
    assert get(project, "pace") == "saver" and read_settings(project)["autopilot"]["scope"] == "mine"
    assert not page.locator("#pilot-form").is_visible()


def test_the_first_steps_name_one_thing_to_do(project, real_page):  # noqa: F811
    page = real_page
    change_plan(page, lambda plan: plan.update(brief=None, idea=None, step="read", part="read", has_team=True))
    page.go("tonight")
    page.get_by_role("heading", name="Which hackathon is it?").wait_for()
    assert page.locator("#setup-steps .current").inner_text().endswith("2. Read the rules") and page.locator("#setup-steps .done").count() == 2
    assert page.locator("#page-tonight button.main:visible").all_inner_texts() == ["Read the rules"]
    page.unroute("**/api/plan")
    page.evaluate("refresh()")
    page.locator("#setup").wait_for(state="hidden")


# ---------- The list of tasks ----------

def test_the_list_shows_who_does_what_and_only_mine_if_i_want(project, real_page):  # noqa: F811
    page = real_page
    save(project, "tasks", [{**TASK, "title": "Mine", "person": "me"}, {**TASK, "title": "Free"}, {**TASK, "title": "Ask a doctor", "by_hand": True}])
    add_teammates(page)
    page.go("build")
    page.locator(".task").first.wait_for()
    assert re.findall(r"(To do|In progress|Needs you|Done)\s+(\d+)", page.locator("#task-list").inner_text()) == [("Needs you", "1"), ("In progress", "1"), ("To do", "3")]
    page.locator(".task button", has_text="Ask a doctor").click()
    assert page.locator("#task-owner").is_visible() and not page.locator("#task-agent").is_visible(), "no agent does it"
    page.get_by_role("button", name="I'll do it").click()
    page.get_by_role("button", name="Mark as done").wait_for()
    page.get_by_role("button", name="Undo").click()
    page.get_by_role("button", name="I'll do it").wait_for()
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Mine", exact=True).click()
    assert page.locator(".task").count() == 1 and page.locator(".task", has_text="Mine").is_visible()
    page.reload()
    page.locator(".task").first.wait_for()
    assert page.locator(".task").count() == 1, "it remembers the choice"
    page.get_by_label("More on the page Tasks").click()
    page.get_by_role("button", name="Start Autopilot on my tasks").click()
    assert "my tasks" in answer(page, "Start it")
    wait_for(lambda: is_on(project))
    assert read_settings(project)["autopilot"]["scope"] == "mine"


def test_a_task_comes_next_and_all_are_shared_out(project, real_page):  # noqa: F811
    page = real_page
    save(project, "tasks", [{**TASK, "title": f"Task {number}", "first": False} for number in range(4)])
    put(project, "person/asha", {"agents": ["claude"], "version": "9"})
    page.go("build")
    page.set_viewport_size({"width": 1280, "height": 800})
    card = page.locator(".task", has_text="Task 3")
    card.locator("button.row").click()
    menu, drop = page.get_by_label("More about this task"), page.get_by_role("button", name="Drop", exact=True)
    menu.click()
    page.keyboard.press("Escape")
    assert not drop.is_visible() and menu.evaluate("menu => menu === document.activeElement") and page.locator("#task-panel").is_visible()
    menu.click()
    page.locator("h1:visible").click()
    assert not drop.is_visible(), "a click anywhere else closes it"
    menu.click()
    page.get_by_role("button", name="Do this next").click()
    card.get_by_text("Next", exact=True).wait_for()
    assert "Task 3" in page.locator("#task-list .box", has_text="To do").locator(".task").first.inner_text(), "the agent takes them in this order"

    page.get_by_label("More on the page Tasks").click()
    page.get_by_role("button", name="Share out the tasks").click()
    answer(page, "Share them out")
    page.locator("#toast", has_text="a person now").wait_for()
    people = [task.get("person") for task in read_tasks(read_board(project)).values() if task["title"].startswith("Task")]
    assert set(people) == {"asha", "me"}, "nobody is left out, and no task is"


# ---------- Activity ----------

def test_the_page_shows_where_the_tokens_went(project, real_page):  # noqa: F811
    page = real_page
    page.go("activity")
    page.locator("#tokens-today .number").first.wait_for()
    assert not page.locator("#days li").count()
    note_session(project, "build", "claude", 30_000, 4, "Main path", "It <b>works</b>")
    note_session(project, "test-user", "claude", 10_000, 0.4, "", "Nothing found", result="nothing")
    page.evaluate("refresh()")
    page.locator("#feed li", has_text="No change").wait_for()
    assert "40k" in page.locator("#days").inner_text() and "25%" in page.locator("#days").inner_text()
    rows = page.locator("#feed").inner_text()
    assert "It <b>works</b>" in rows and "No change" in rows and "under 1 min" in rows and "test-user" not in rows
    page.locator("#days li").last.focus()
    assert "40,000 new tokens" in page.locator("#days").inner_text()
    assert json.loads(page.request.get(page.url.split("#")[0] + "api/sessions").text())["count"] == 2


def test_no_page_scrolls_sideways_on_a_phone(project, real_page):  # noqa: F811
    page = real_page
    note_session(project, "build", "claude", 30_000, 4, "Main path", "It works")
    page.set_viewport_size({"width": 390, "height": 844})
    long_idea = "A" * 1000 + " at the end"
    change_plan(page, lambda plan: plan["idea"].update(one_line=long_idea))
    for name in ("tonight", "build", "team", "agents", "activity"):
        page.go(name)
        page.wait_for_function("!document.body.classList.contains('loading')")
        page.wait_for_timeout(150)
        assert page.evaluate("document.documentElement.scrollWidth") <= 390, name
        if name == "tonight":
            assert page.locator("#now-title").bounding_box()["y"] < 844
            page.get_by_role("link", name="Read the idea").click()
            page.locator("#page-idea .lead", has_text=long_idea).wait_for()
