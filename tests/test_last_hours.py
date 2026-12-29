"""Several laptops at once, and the last hours before the deadline."""
import time

from allnighter import autopilot, checks, locks
from allnighter.board import get, put, read_board
from allnighter.git_tools import git
from allnighter.hackathon import HOUR, choose_step, finish_task, list_due_steps, list_waiting, read_tasks, save
from allnighter.push import find_problem, push_work, take_stuck_push
from tests.helpers import run_git
from tests.test_dates import SLIDES, at, set_brief
from tests.test_evidence_and_checks import clock  # noqa: F401
from tests.test_hackathon import BRIEF, TASK, TESTED, prepare, project  # noqa: F401
from tests.test_locks import no_program_in_the_background, sync  # noqa: F401
from tests.test_push import commit, name_for_commits  # noqa: F401
from tests.test_team import api, both_in_team, no_background  # noqa: F401

OLD = "def price():\n    return 1\n"


def test_two_good_halves_that_break_together_never_reach_main(both_in_team, repositories, monkeypatch):  # noqa: F811
    krish, asha = both_in_team
    prepare(krish, TASK, {**TASK, "title": "Rename"})
    commit(krish, "shop.py", OLD)
    commit(krish, "test_shop.py", "import shop\n\n\ndef test_price():\n    assert shop.price() == 1\n")
    assert push_work(krish, "krish").startswith("Pushed")
    sync(krish, asha)
    git(asha, "pull", "-q", "origin", "main")
    ids = {task["title"]: name for name, task in read_tasks(read_board(krish)).items()}

    # Asha renames the function, and everything is green on her laptop
    commit(asha, "shop.py", OLD.replace("price", "get_price"))
    commit(asha, "test_shop.py", "import shop\n\n\ndef test_price():\n    assert shop.get_price() == 1\n")
    finish_task(asha, ids["Rename"], "renamed", "asha")
    assert not find_problem(asha) and push_work(asha, "asha").startswith("Pushed")
    # Krish has a new file that uses the old name, and everything is green on his laptop
    commit(krish, "cart.py", "import shop\n\n\ndef total():\n    return 2 * shop.price()\n")
    commit(krish, "test_cart.py", "import cart\n\n\ndef test_total():\n    assert cart.total() == 2\n")
    assert not find_problem(krish)
    sync(krish, asha)

    monkeypatch.setattr(autopilot, "fetch_everything", lambda _: None)
    monkeypatch.setattr(autopilot, "scan_if_old", lambda _: None)

    def agent(project, name, skip, step="", title=""):  # it looks around, and ends without a result
        commit(krish, "notes.md", "half of the work\n")
        return {"tokens": 1, "answer": "I need more time.", "out_of_usage": False}

    monkeypatch.setattr(autopilot, "run_agent", agent)
    put(krish, "check", {"code_version": "an hour ago", "problems": [], "passed": [], "skipped": [], "pictures": False, "time": time.time() - HOUR})
    autopilot.run(krish, ["claude"], "krish", 1, 1, 1000)
    git(asha, "fetch", "-q", "origin")
    git(asha, "reset", "-q", "--hard", "origin/main")
    problem = find_problem(asha)
    assert not problem, "main is broken for all three, and nobody has heard it"


def test_slides_show_the_product_of_the_end(project):  # noqa: F811
    prepare(project, TASK)
    set_brief(project, deadline=at(48), hand_ins=[{**SLIDES, "until": at(48)}])
    brief = get(project, "brief")
    put(project, "brief", {**brief, "started": time.time() - 39 * HOUR, "deadline_time": time.time() + 9 * HOUR, "hand_ins": [{**brief["hand_ins"][0], "due": time.time() + 9 * HOUR}]})
    put(project, "paper/slides-for-round-1", {"file": ".allnighter/hand-in/slides-for-round-1.pdf", "pages": 9, "time": time.time() - 7.5 * HOUR})
    [task_id] = [name for name, task in read_tasks(read_board(project)).items() if task["title"] == TASK["title"]]
    time.sleep(0.01)
    finish_task(project, task_id, "the product exists now")
    for key in ("video", "submission"):
        put(project, key, {"time": time.time() - 5 * HOUR, "must": {"public repository": "x"}, "text": ""})
    put(project, "brief", {**get(project, "brief"), "deadline_time": time.time() + 1.5 * HOUR, "hand_ins": [{**brief["hand_ins"][0], "due": time.time() + 1.5 * HOUR}]})
    steps = list(list_due_steps(read_board(project), "v"))
    assert "paper" in steps


def test_a_teammate_hears_on_whose_laptop_the_slides_are(both_in_team):  # noqa: F811
    krish, asha = both_in_team
    rule = "Project deck (PDF only, max 10 slides)"
    save(krish, "brief", {**BRIEF, "must": [rule], "hand_ins": [{**SLIDES, "until": at(5)}]})
    folder = krish / ".allnighter" / "hand-in"
    folder.mkdir(exist_ok=True)
    (folder / "slides.pdf").write_bytes(b"%PDF " + b"x" * 5000 + b"/Type /Page ")
    from allnighter.paper import save_paper
    from allnighter.paper import save_paper
    save_paper(krish, SLIDES["what"], ".allnighter/hand-in/slides.pdf", "krish")
    sync(krish, asha)
    said = next(item for item in list_waiting(read_board(asha), "v") if "ready" in item)
    there = asha / get(asha, "paper/slides-for-round-1")["file"]
    (asha / ".allnighter" / "submission.md").write_text("x")
    save(asha, "submission", {"must": {rule: ".allnighter/hand-in/slides-for-round-1.pdf"}})
    assert "on krish's laptop" in said and not there.is_file()
    assert get(asha, "submission")["must"][rule].endswith(".pdf"), "the form can be written on any laptop"


def test_ten_minutes_without_internet_do_not_cost_the_video(both_in_team, monkeypatch, clock):  # noqa: F811
    krish, _ = both_in_team
    prepare(krish, TASK)
    [task_id] = [name for name, task in read_tasks(read_board(krish)).items() if task["title"] == TASK["title"]]
    finish_task(krish, task_id, "works", "krish")
    commit(krish, "notes.md", "x\n")
    sync(krish)
    version = checks.get_code_version(krish)
    looks = {look: {"agent": "claude"} for look in TESTED["looks"]}
    for key, value in {"check": {"code_version": version, "problems": [], "passed": [], "skipped": [], "pictures": False, "time": time.time()}, "test": {**TESTED, "looks": looks, "time": time.time(), "begun": time.time()},
                       "ranking": {"time": time.time(), "rank": 1, "of": 9, "total": 90, "sure": True, "code_version": version, "gaps": [], "missing": []}, "history": []}.items():
        put(krish, key, value)
    begin, real = clock["now"], locks.fetch_team

    def fetch(*arguments, **options):
        if clock["now"] - begin < 10 * 60:
            raise ValueError("Could not resolve host: github.com")
        return real(*arguments, **options)

    monkeypatch.setattr(locks, "fetch_team", fetch)
    monkeypatch.setattr(autopilot, "scan_if_old", lambda _: None)
    monkeypatch.setattr(autopilot, "share_board", lambda _: None)
    monkeypatch.setattr(autopilot, "push_work", lambda *_: "")
    log = []

    def final(project):
        put(project, "final", {"code_version": checks.get_code_version(project), "problems": [], "repairable": [], "time": time.time()})
        return get(project, "final")

    def agent(project, name, skip, step="", title=""):
        clock["now"] += 60
        log.append((round((clock["now"] - begin) / 60), step))
        if clock["now"] - begin < 10 * 60:
            return {"tokens": 0, "answer": "connection error", "failed": True, "out_of_usage": False}
        put(project, {"submit": "submission"}.get(step, step), {"time": time.time(), "code_version": version, "serious": 0, "round": 1, "must": {"public repository": "x"}, "text": ""})
        return {"tokens": 1, "answer": "ok", "out_of_usage": False}

    monkeypatch.setattr(autopilot, "run_agent", agent)
    monkeypatch.setattr(autopilot, "run_final_check", final)
    autopilot.run(krish, ["claude"], "krish", 100, 8, 10 ** 8)
    assert get(krish, "video")


def test_a_merge_that_an_agent_left_open_does_not_stop_every_push(krish, asha, repositories, monkeypatch):  # noqa: F811
    prepare(krish, TASK)
    commit(asha, "app.py", "asha = 1\n")
    push_work(asha, "asha")
    commit(krish, "app.py", "krish = 1\n")
    push_work(krish, "krish")
    assert take_stuck_push(krish, "krish")  # the agent gets the step, begins the merge, and reaches its limit
    from allnighter.code_version import run_git as ask_git
    ask_git(krish, "merge", "origin/main")
    push_work(krish, "krish")
    from allnighter.hack_commands import make_step_text
    text = make_step_text(krish, "antigravity")
    assert "merge" in text.lower()


def test_people_hear_which_commit_still_worked(project):  # noqa: F811
    prepare(project, TASK)
    put(project, "good", "a" * 40)
    put(project, "brief", {**get(project, "brief"), "started": time.time() - 22 * HOUR, "deadline_time": time.time() + 1.5 * HOUR})
    put(project, "check", {"code_version": "v", "problems": ["Demo on a desktop: broken"], "tries": {"Demo on a desktop": 2}, "time": time.time()})
    waiting = list_waiting(read_board(project), "v")
    assert any("aaaaaaaaaaaa" in item for item in waiting)
    put(project, "check", {"code_version": "v", "problems": ["Missing license: add a file called LICENSE"], "tries": {"Missing license": 2}, "time": time.time()})
    assert not any("aaaaaaaaaaaa" in item for item in list_waiting(read_board(project), "v")), "nobody goes back because of a license"


def test_a_working_demo_is_remembered_although_the_license_is_missing(project, monkeypatch):  # noqa: F811
    run_git(project, "init", "-q")
    (project / ".gitignore").write_text(".allnighter/\n")
    (project / "test_app.py").write_text("def test():\n    assert True\n")
    run_git(project, "add", "-A")
    run_git(project, "commit", "-qm", "it works")
    prepare(project, TASK)
    put(project, "demo", {"url": "http://localhost:1", "steps": []})
    monkeypatch.setattr(checks, "check_demo", lambda *_: ([], [], []))
    result = checks.run_checks(project)
    assert get(project, "good")
