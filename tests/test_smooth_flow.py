"""The team came back with questions, prompts and repairs that were the app's own work. Each test here is one of those moments."""
import json
import time

import pytest

from allnighter import autopilot, questions, reminders
from allnighter.board import get, list_values, put, read_board
from allnighter.cli import main
from allnighter.hackathon import add_tasks, choose_step, edit_task, find_waiting, finish_task, list_open_tasks
from allnighter.notes import take_told
from tests.test_hackathon import BRIEF, TASK, prepare, project  # noqa: F401

HOUR = 3600
BIG_TEST = {**TASK, "title": "Compare us on 10 real examples", "kind": "evidence"}


def set_brief(project, gone):
    """gone: the share of the time that is over, in a hackathon of 20 days."""
    now, whole = time.time(), 20 * 24 * HOUR
    put(project, "brief", {**get(project, "brief"), "started": now - gone * whole, "begins": "", "deadline_time": now + (1 - gone) * whole})


# ---------- Tests help the building, and don't hold it up ----------

def test_features_come_before_big_tests_until_most_of_the_time_is_over(project):
    prepare(project)
    set_brief(project, 0.1)
    for key in [key for key in read_board(project) if key.startswith("task/")]:
        put(project, key, None)
    add_tasks(project, [BIG_TEST, {**TASK, "title": "A feature"}, {**BIG_TEST, "title": "Does anybody pay?", "settles": ["pays"]}])
    names = lambda: [task["title"] for task in list_open_tasks(read_board(project), "asha")]  # noqa: E731
    assert names() == ["Does anybody pay?", "A feature", BIG_TEST["title"]], "a doubt about the whole idea can't wait, a big test can"
    set_brief(project, 0.9)
    assert names().index(BIG_TEST["title"]) < names().index("A feature"), "nothing convinces judges like proof, so it doesn't wait for ever"


def test_bugs_are_looked_for_when_everything_is_built_and_before_it_is_measured(project):
    prepare(project)
    set_brief(project, 0.1)
    for key in [key for key in read_board(project) if key.startswith("task/")]:
        put(project, key, None)
    feature, _ = add_tasks(project, [{**TASK, "title": "A feature"}, BIG_TEST])
    put(project, "proof_plan", {"seen": [], "chosen": []})
    put(project, "check", {"code_version": "v1", "problems": ["Missing license"], "person": [], "time": time.time()})
    assert choose_step(read_board(project), "v1") == "build", "a missing license stops nobody"
    put(project, "check", {"code_version": "v1", "problems": ["The tests fail: 3 failed"], "person": [], "time": time.time()})
    assert choose_step(read_board(project), "v1") == "fix", "a broken product does"
    put(project, "check", {"code_version": "v1", "problems": [], "person": [], "time": time.time()})
    finish_task(project, feature, "It works, tried with three files")
    assert choose_step(read_board(project), "v1") == "test"
    put(project, "test", {"code_version": "v1", "looks": {name: {"time": time.time()} for name in ("user", "attacker", "code")}, "round": 1, "begun": 1, "time": time.time(), "serious": 0})
    assert choose_step(read_board(project), "v1") == "build" and [task["title"] for task in list_open_tasks(read_board(project))] == [BIG_TEST["title"]]


# ---------- The limit of a plan ----------

def say_limit(used, resets, status="allowed"):
    window = {"utilization": used, "resetsAt": resets, "status": status}
    return json.dumps({"type": "rate_limit_event", "rate_limit_info": {"status": status, "resetsAt": resets, "rateLimitType": "five_hour", "unifiedWindows": {"five_hour": window}}})


def test_an_agent_goes_on_when_its_limit_really_ends(project):
    soon = time.time() + 2 * HOUR
    autopilot.keep_limits(project, "claude", autopilot.read_limits(f'{say_limit(0.2, soon)}\nnot json "rate_limit_event"\n{say_limit(0.83, soon)}'))
    assert autopilot.load_limits(project)["claude"]["five_hour"]["used"] == 0.83 and not autopilot.find_reset(project, "claude")
    autopilot.keep_limits(project, "claude", autopilot.read_limits(say_limit(1, soon, "rejected")))
    assert autopilot.find_reset(project, "claude") == pytest.approx(soon + 60) and not autopilot.find_reset(project, "antigravity")
    autopilot.keep_limits(project, "claude", autopilot.read_limits(say_limit(1, time.time() - 5, "rejected")))
    assert autopilot.load_limits(project) == {}, "that window has ended"
    assert autopilot.read_limits('{"type": "rate_limit_event", "rate_limit_info": {"new": "words"}}') == {}


# ---------- An agent asks, and goes on ----------

def test_an_agent_asks_a_person_and_goes_on_meanwhile(project, monkeypatch):
    prepare(project)
    monkeypatch.chdir(project)
    monkeypatch.setenv("ALLNIGHTER_AGENT", "claude")
    ask = lambda text, **more: main(["ask", text, *(part for name, value in more.items() for part in (f"--{name}", value))])  # noqa: E731
    assert ask("Schools or hospitals first?") == 1, "it must say what it goes on with"
    assert ask("Schools or hospitals first?", options="Schools|Hospitals", meanwhile="I build it for schools first") == 0
    [question] = questions.list_open(read_board(project))
    item = find_waiting(read_board(project), "v1")[0]
    assert item["question"]["options"] == ["Schools", "Hospitals"] and item["first"], "it stands above everything else"
    assert "asked already" in questions.ask_person(project, "schools or hospitals first?", "I build it for schools first")

    assert questions.answer_question(project, question["id"], "Hospitals", "asha")
    assert questions.list_open(read_board(project)) == [] and "asha answered: Hospitals" in str(list_values(read_board(project), "note")), "every later agent knows it"
    assert "asha answered: Hospitals" in take_told(project), "and the one that works right now too"
    with pytest.raises(ValueError, match="asha has answered"):
        questions.answer_question(project, question["id"], "Schools", "me")
    assert "answered already: Hospitals" in questions.ask_person(project, "Schools or hospitals first?", "I build it for schools first")


def test_nobody_gets_more_than_three_questions_at_once(project):
    for number in range(3):
        questions.ask_person(project, f"Question {number}?", "I take the simplest way")
    with pytest.raises(ValueError, match="Decide this one yourself"):
        questions.ask_person(project, "One more?", "I take the simplest way")


# ---------- A person hears at once what can't wait ----------

def test_a_question_and_a_stopped_agent_are_told_at_once_and_only_once(project):
    prepare(project)
    day, sent = time.mktime((2027, 1, 4, 14, 0, 0, 0, 0, -1)), []
    notify = lambda *words: sent.append(words) or True  # noqa: E731
    task_id = add_tasks(project, [{**TASK, "title": "Sign in to Vercel"}])[0]
    questions.ask_person(project, "Schools or hospitals first?", "I build it for schools first")
    look = lambda job=None, since=0: reminders.list_alerts(read_board(project), "asha", job, None, since)  # noqa: E731
    assert reminders.alert(project, look(), day, notifier=notify) and sent[-1][:2] == ("An agent asks you", "Schools or hospitals first?")
    assert not reminders.alert(project, look(), day, notifier=notify), "once is enough"
    job = {"ended": 100, "result": "failed", "lines": ["Claude Code didn't finish: it isn't signed in", ""]}
    assert not reminders.alert(project, look(job, since=200), day, notifier=notify), "what happened before the app was opened stands on the page"
    edit_task(project, task_id, by_hand=True)
    assert not reminders.alert(project, look(job), day.__class__(time.mktime((2027, 1, 4, 3, 0, 0, 0, 0, -1))), notifier=notify), "at night it waits"
    assert reminders.alert(project, look(job), day, notifier=notify)
    assert sent[-1][0] == "2 things need you" and "isn't signed in" in sent[-1][1] and "Sign in to Vercel" in sent[-1][1]


# ---------- Agents put the project online ----------

def test_one_yes_is_enough_to_go_online(project, monkeypatch):
    from allnighter import hosting
    from allnighter.hosting import allow_online, update_online

    put_online = []
    monkeypatch.setattr(hosting, "is_part", lambda project, commit, of: commit == "abc")
    monkeypatch.setattr(hosting, "put_online", lambda project, person, commit: put_online.append(person) or "It is online")
    prepare(project)
    put(project, "good", "abc")
    assert update_online(project, "asha") == "" and not put_online, "nobody has said yes"
    allow_online(project, "asha")
    assert update_online(project, "ravi") == "", "only from the laptop of the person who said yes, because it is their account"
    assert update_online(project, "asha") == "It is online" and put_online == ["asha"]
    put(project, "good", "theirs")
    assert update_online(project, "asha") == "", "a teammate's version that isn't here yet"


def test_a_host_that_needs_a_person_says_so_once(project, monkeypatch):
    from allnighter import hosting

    def refuse(project, person, commit):
        raise ValueError("Nobody is signed in to Vercel on this laptop any more.")

    monkeypatch.setattr(hosting, "is_part", lambda project, commit, of: of == "HEAD")
    monkeypatch.setattr(hosting, "put_online", refuse)
    prepare(project)
    put(project, "good", "abc")
    hosting.allow_online(project, "asha")
    assert "signed in" in hosting.update_online(project, "asha")
    assert hosting.update_online(project, "asha") == "", "the same version isn't tried again and again"
    assert "signed in" in get(project, "hosting")["problem"]


# ---------- Equal shares ----------

def test_open_tasks_are_dealt_out_again_but_not_those_at_work(project):
    from allnighter.hackathon import read_tasks, share_out_tasks

    prepare(project)
    for key in [key for key in read_board(project) if key.startswith("task/")]:
        put(project, key, None)
    add_tasks(project, [{**TASK, "title": f"Feature {number}", "person": "asha"} for number in range(6)])
    held = next(task_id for task_id, task in read_tasks(read_board(project)).items() if task["title"] == "Feature 5")
    put(project, f"claim/{held}", "asha/claude")
    assert share_out_tasks(project, ["asha", "ravi"]) == 0
    share_out_tasks(project, ["asha", "ravi"], again=True)
    tasks = read_tasks(read_board(project))
    assert sorted(task["person"] for task in tasks.values()) == ["asha"] * 3 + ["ravi"] * 3 and tasks[held]["person"] == "asha"


# ---------- What happens right now ----------

@pytest.mark.parametrize("text, is_status", [
    ("what is happening", True), ("now whats running", True), ("is anthing running", True), ("autopilot is stuck on roiund 4 build", True), ("what is antigravity doing", True), ("whats next", True),
    ("what does autopilot do", False), ("what is the best idea for the video", False), ("how long will it take", False), ("is the login safe?", False), ("make the page blue", False),
])
def test_which_questions_need_no_agent(text, is_status):
    from allnighter.now import is_asking

    assert is_asking(text) is is_status


def test_what_is_happening_is_answered_at_once_and_free(project, monkeypatch):
    from allnighter import hack_commands, talk

    monkeypatch.setattr(hack_commands, "list_installed_agents", lambda: ["claude"])
    monkeypatch.setattr(talk, "list_agents", lambda project: ["claude"])
    prepare(project, TASK)
    asked = talk.say(project, "what is happening?")
    assert talk.answer_at_once(project, asked)
    message = talk.list_messages(project)[-1]
    assert "**Right now:** No agent of yours works" in message["answer"] and TASK["title"] in message["answer"] and message["tokens"] == 0
    wish = talk.say(project, "Make the button blue")
    assert not talk.answer_at_once(project, wish)
    assert "NOW, as Allnighter sees it" in talk.make_talk_text(project, wish), "an agent needn't find it out again"


# ---------- Lessons of a real hackathon ----------

def finish(project, titles, time):
    from allnighter.hackathon import read_tasks

    for task_id, task in read_tasks(read_board(project)).items():
        if task["title"] in titles:
            put(project, f"result/{task_id}", {"status": "done", "result": "it works, I tried it", "time": time})


def test_rivals_are_compared_while_we_build_and_not_only_after_the_last_task(project):
    """After 26 hours and 20 finished tasks, a team still didn't know its place."""
    import time

    from allnighter.hackathon import COMPARE_AFTER

    prepare(project)
    put(project, "rivals", [{"name": "ann/menus"}])
    put(project, "proof_plan", {"seen": [], "chosen": [], "others": []})
    add_tasks(project, [{**TASK, "title": "Main path", "first": True}, *({**TASK, "title": f"Feature {number}"} for number in range(20))])
    good = {"code_version": "v1", "problems": [], "time": time.time()}
    put(project, "check", good)
    assert choose_step(read_board(project), "v1") == "build", "first the main path"
    finish(project, ["Main path"], time.time())
    put(project, "check", {**good, "problems": ["Missing install steps: the README needs the commands to start it"]})
    assert choose_step(read_board(project), "v1") == "build", "without a README there is nothing to compare"
    put(project, "check", {**good, "problems": ["The tests failed: 2 failed"]})
    assert choose_step(read_board(project), "v1") == "fix"
    put(project, "check", good)
    assert choose_step(read_board(project), "v1") == "rank"

    compared = time.time()
    put(project, "ranking", {"time": compared, "code_version": "v1", "rank": 9, "of": 30, "total": 50, "table": [], "gaps": [], "missing": [], "judges_said": [], "leaders": []})
    assert choose_step(read_board(project), "v1") == "improve", "what the strongest rivals have becomes tasks at once"
    put(project, "improved", compared + 1)
    finish(project, [f"Feature {number}" for number in range(COMPARE_AFTER - 1)], compared + 2)
    assert choose_step(read_board(project), "v1") == "build"
    finish(project, [f"Feature {COMPARE_AFTER}"], compared + 2)
    assert choose_step(read_board(project), "v1") == "rank"


def test_teammates_go_on_building_while_one_compares(project):
    from allnighter.hackathon import BESIDE

    assert "build" in BESIDE["rank"] and "build" in BESIDE["improve"]


def test_the_same_request_never_runs_twice_at_once(project, monkeypatch):
    """Three agents once prepared the same task at the same time, for 230,000 tokens."""
    from allnighter import plan_page, talk

    started = []

    class FakeWorker:
        def __init__(self, *args, **more):
            self.job = {"ended": None, "lines": []}

        def start(self, *args):
            started.append(args)

        def describe(self):
            return self.job

    monkeypatch.setattr(plan_page, "Worker", FakeWorker)
    monkeypatch.setattr(talk, "list_agents", lambda project: ["claude"])
    prepare(project)
    worker, talks, asked = FakeWorker(), {}, {"text": "Prepare the task", "agent": "claude"}
    plan_page.start_talk(project, worker, talks, asked)
    with pytest.raises(ValueError, match="exactly this already"):
        plan_page.start_talk(project, worker, talks, asked)
    next(iter(talks.values())).job["ended"] = 1.0
    plan_page.start_talk(project, worker, talks, asked)
    assert len(started) == 2


def test_an_agent_hears_first_about_files_that_hold_two_versions(project, monkeypatch):
    """A person pressed Stop while an agent joined two versions. Nobody told the next one."""
    import subprocess

    from allnighter import autopilot

    def git(*args):
        return subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b.c", *args], cwd=project, capture_output=True, text=True)

    asked = []
    git("init")
    monkeypatch.setattr(autopilot, "run_prompt", lambda project, agent, prompt, *args: asked.append(prompt))
    for text, message in (("one", "first"), ("two", "second")):
        (project / "shared.py").write_text(f"x = '{text}'\n")
        git("add", "-A")
        git("commit", "-m", message)
    autopilot.run_agent(project, "claude", set(), "fix", "Fix it")
    (project / "shared.py").write_text("x = 'mine'\n")
    git("stash")
    (project / "shared.py").write_text("x = 'theirs'\n")
    git("commit", "-am", "theirs")
    git("stash", "pop")
    autopilot.run_agent(project, "claude", set(), "fix", "Fix it")
    assert "First of all" not in asked[0]
    assert "still hold both: shared.py" in asked[1] and asked[1].endswith("Fix it")


def test_an_error_is_no_proof_and_the_same_proof_appears_once(project):
    """A page for judges once said "Confirmed: AttributeError: 'Menu' object has no attribute 'dishes'"."""
    import sys

    from allnighter.board import list_values
    from allnighter.evidence import measure

    program = project / "measure.py"
    program.write_text("print('5 of 5 menus were read right')\nprint(\"AttributeError: 'Menu' object has no attribute 'dishes'\")\n")
    with pytest.raises(ValueError, match="ended with an error"):
        measure(project, "5 of 5 menus were read right", [sys.executable, "measure.py"])
    program.write_text("print('5 of 5 menus were read right, and 0 errors')\n")
    for _ in range(2):
        measure(project, "5 of 5 menus were read right", [sys.executable, "measure.py"])
    (proof,) = list_values(read_board(project), "evidence").values()
    assert proof["verified"] and "5 of 5" in proof["how"]


def test_a_proxy_is_never_asked_for_this_laptop(monkeypatch):
    from allnighter import own_app

    asked = []
    monkeypatch.setattr(own_app.httpx, "get", lambda address, **options: asked.append(options["trust_env"]))
    assert own_app.answers("http://127.0.0.1:8000") and own_app.answers("https://example.org")
    assert asked == [False, True]
