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
    answer(page, "Turn it on")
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
    page.get_by_role("heading", name="Autopilot is working").wait_for()
    assert "Try to break it" in page.locator("#pilot-text").inner_text() and "Edits <b>app.py</b>" in page.locator("#pilot-doings").inner_text(), "text, never HTML"
    assert page.locator("#job-title").inner_text().startswith("Autopilot: Try to break it") and page.locator("#job-last").inner_text() == "Runs the tests"
    assert not page.locator("#start-step").is_visible(), "nobody has to press anything"
    page.locator("#job-stop").click()
    page.get_by_label("Let the agent finish the step").uncheck()
    answer(page, "Turn it off")
    page.get_by_role("switch").click()
    answer(page, "Turn it off")
    page.wait_for_timeout(300)
    assert sent == [{"on": False, "finish": False}, {"on": False, "finish": True}]


def test_its_settings_stay_while_the_page_draws_itself_again(project, real_page):  # noqa: F811
    page = real_page
    page.go("tonight")
    page.get_by_role("button", name="Settings").click()
    page.get_by_label("My tasks").check()
    page.get_by_label("Save tokens").check()
    page.evaluate("refresh()")
    page.evaluate("showEverything(structuredClone(plan))")
    assert page.get_by_label("My tasks").is_checked()
    page.get_by_role("button", name="Save and turn on").click()
    page.locator("#toast", has_text="My tasks").wait_for()
    assert get(project, "pace") == "saver" and read_settings(project)["autopilot"]["scope"] == "mine"
    assert not page.locator("#pilot-form").is_visible() and "my tasks" in page.locator("#pilot-how").inner_text()


def test_the_first_steps_name_one_thing_to_do(project, real_page):  # noqa: F811
    page = real_page
    change_plan(page, lambda plan: plan.update(brief=None, idea=None, step="read", part="read", has_team=True))
    page.go("tonight")
    page.get_by_role("heading", name="Get started: 2 of 4 done").wait_for()
    assert page.locator("#setup-steps button").all_inner_texts() == ["Paste the link"] and not page.locator("#pilot").is_visible()
    page.get_by_role("button", name="Paste the link").click()
    assert page.evaluate("document.activeElement.id") == "links"
    page.get_by_role("button", name="Hide this").click()
    page.reload()
    page.locator("#now-title").wait_for()
    assert not page.locator("#setup").is_visible()


# ---------- The board ----------

def test_the_board_shows_who_does_what_and_only_mine_if_i_want(project, real_page):  # noqa: F811
    page = real_page
    save(project, "tasks", [{**TASK, "title": "Mine", "person": "me"}, {**TASK, "title": "Free"}, {**TASK, "title": "Ask a doctor", "by_hand": True}])
    add_teammates(page)
    page.go("build")
    page.get_by_role("heading", name="Needs a person (1)").wait_for()
    assert re.findall(r"(?:To do|In progress|Needs a person|Done) \(\d+\)", page.locator("#task-list").inner_text()) == ["To do (3)", "In progress (1)", "Needs a person (1)", "Done (0)"]
    card = page.locator(".task", has_text="Ask a doctor")
    assert card.get_by_label("Which agent").count() == 0, "no agent does it"
    page.get_by_role("button", name="My tasks (1)").click()
    assert page.locator(".task").count() == 1 and page.locator(".task", has_text="Mine").is_visible()
    page.reload()
    page.locator(".task").first.wait_for()
    assert page.locator(".task").count() == 1, "it remembers the choice"
    page.get_by_role("button", name="Let Autopilot do my task").click()
    assert "my tasks" in answer(page, "Turn it on")
    wait_for(lambda: is_on(project))
    assert read_settings(project)["autopilot"]["scope"] == "mine"


def test_a_task_comes_next_and_all_are_shared_out(project, real_page):  # noqa: F811
    page = real_page
    save(project, "tasks", [{**TASK, "title": f"Task {number}", "first": False} for number in range(4)])
    put(project, "person/asha", {"agents": ["claude"], "version": "9"})
    page.go("build")
    card = page.locator(".task", has_text="Task 3")
    menu = page.get_by_label('More for "Task 3"')
    menu.click()
    page.keyboard.press("Escape")
    assert not card.get_by_role("button", name="Drop").is_visible() and menu.evaluate("menu => menu === document.activeElement")
    menu.click()
    page.locator("h1:visible").click()
    assert not card.get_by_role("button", name="Drop").is_visible(), "a click anywhere else closes it"
    menu.click()
    card.get_by_role("button", name="Do this next").click()
    card.get_by_text("Next", exact=True).wait_for()
    assert "Task 3" in page.locator(".task").first.inner_text(), "the agent takes them in this order"

    page.get_by_role("button", name="Share out the tasks").click()
    answer(page, "Share them out")
    page.locator("#split-tasks").wait_for(state="hidden")
    people = [task.get("person") for task in read_tasks(read_board(project)).values() if task["title"].startswith("Task")]
    assert set(people) == {"asha", "me"}, "nobody is left out, and no task is"


# ---------- Activity ----------

def test_the_page_shows_where_the_tokens_went(project, real_page):  # noqa: F811
    page = real_page
    page.go("activity")
    page.get_by_text("No agent has worked here yet").wait_for()
    note_session(project, "build", "claude", 30_000, 4, "Main path", "It <b>works</b>")
    note_session(project, "test-user", "claude", 10_000, 0.4, "", "Nothing found", result="nothing")
    page.evaluate("refresh()")
    page.locator("#session-rows tr").nth(1).wait_for()
    assert "40k" in page.locator("#tiles").inner_text() and "25%" in page.locator("#tiles").inner_text()
    rows = page.locator("#session-rows").inner_text()
    assert "It <b>works</b>" in rows and "No change" in rows and "under 1 min" in rows and "test-user" not in rows
    page.locator("#days li").last.focus()
    assert "40,000 new tokens" in page.locator("#days").inner_text()
    assert json.loads(page.request.get(page.url.split("#")[0] + "api/sessions").text())["count"] == 2


def test_no_page_scrolls_sideways_on_a_phone(project, real_page):  # noqa: F811
    page = real_page
    note_session(project, "build", "claude", 30_000, 4, "Main path", "It works")
    page.set_viewport_size({"width": 390, "height": 844})
    for name in ("tonight", "build", "team", "agents", "activity"):
        page.go(name)
        page.wait_for_function("!document.body.classList.contains('loading')")
        page.wait_for_timeout(150)
        assert page.evaluate("document.documentElement.scrollWidth") <= 390, name
