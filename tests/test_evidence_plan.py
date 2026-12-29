"""Which proof the project should collect: what rivals show, what an agent suggests, and what Python decides."""
import json
import sys
import time

import pytest

from allnighter import evidence, evidence_plan
from allnighter.board import get, list_values, put, read_board
from allnighter.cli import main
from allnighter.code_version import get_code_version
from allnighter.competitors import make_card
from allnighter.hackathon import choose_step, finish_task, list_open_tasks, list_waiting, read_tasks
from allnighter.proof_kinds import find_proof, get_kind
from tests.test_hackathon import TASK, prepare, project  # noqa: F401 (a fixture)

SECOND = 1 / 3600  # in hours


def suggest(kind="benchmark", **changes):
    return {
        "kind": kind, "claim": f"N of 20 real menus right ({kind})", "how": "Label 20 menus first.", "criteria": ["Impact"], "hours": 2, "minutes": 0,
        "chance": 80, "outsider": False, "repeatable": True, "compared": True, "doubt": "a small sample", **changes,
    }


@pytest.fixture
def ask(project, monkeypatch):
    """Set ask["answer"] to the agent's suggestions. ask["questions"] shows what it was asked."""
    calls = {"answer": [suggest()], "questions": []}

    def ask_agent(agent, question, **_):
        calls["questions"].append(question)
        return calls["answer"] if isinstance(calls["answer"], str) else json.dumps(calls["answer"])

    monkeypatch.setattr("allnighter.agent_model.ask_agent", ask_agent)
    prepare(project, TASK)
    put(project, "proof_plan", None)
    return calls


# ---------- What rivals show ----------

@pytest.mark.parametrize("line, kind", [
    ("We tested it with 12 real nurses and patients, and used by 40 students since May.", "users"),
    ("500+ installs on Google Play", "users"),
    ("The answers were reviewed by two paediatric doctors.", "expert"),
    ("13 merged pull requests in other people's projects", "merged"),
    ("One run went 30 days unattended.", "run"),
    ("Accuracy | 94.2% | baseline 71%", "benchmark"),
    ("Finds bugs 2x faster than grep", "benchmark"),
    ("194 tests pass (172 Rust, 12 SDK).", "tests"),
])
def test_proof_is_found_in_a_readme(line, kind):
    assert list(find_proof(f"# App\nSome words.\n- {line}", [])) == [kind]


@pytest.mark.parametrize("line", [
    "Next steps: test it with 50 users", "It will reach 95% accuracy", "Supports up to 10,000 users", "Free tier: 5 active users per month, 50 GB",
    "Alerts run every 4 hours", "Merged to `main` via PR #6", "Built in 36 hours without sleep", "acme/tool (github.com/acme/tool) - 90% accuracy", "Accuracy matters to us",
])
def test_plans_prices_and_other_projects_are_no_proof(line):
    assert find_proof(line, []) == {}


def test_a_folder_full_of_tests_or_benchmarks_counts_too():
    assert find_proof("", [f"tests/test_{number}.py" for number in range(12)] + ["evals/run.py"]) == {"tests": "12 test files", "benchmark": "a folder with benchmarks"}
    assert find_proof("", ["tests/test_app.py"]) == {}  # every template has one


def test_a_judge_sees_results_that_stand_far_down():
    card = make_card("a/b", "word " * 1800 + "\n\n94% accuracy on 200 menus.", ["a"])
    assert "[further down] 94% accuracy on 200 menus." in card["readme"] and card["proof"] == {"benchmark": "94% accuracy on 200 menus."}


def test_two_rivals_or_one_leader_make_a_kind_of_proof_strong(project):
    cards = [{"name": "a", "proof": {"tests": "9 tests", "run": "6 hours"}}, {"name": "b", "proof": {"tests": "80 tests"}}]
    assert evidence_plan.save_rival_proof(project, cards)["strong"] == ["tests"]
    saved = evidence_plan.save_rival_proof(project, cards, ["b", "a"])
    assert saved["strong"] == ["tests", "run"] and saved["kinds"]["tests"]["examples"][0]["name"] == "b"


# ---------- The choice ----------

def test_the_chosen_proof_becomes_tasks(project, ask):
    ask["answer"] = [suggest(), suggest("users", minutes=60, criteria=["impact", "Quality", "Fame"]), suggest("run", hours=10**7), suggest("tests", chance=10), suggest("nonsense"), {"kind": "run"}]
    plan = evidence_plan.plan_proof(project, "claude")
    assert [proof["kind"] for proof in plan["chosen"]] == ["users", "benchmark", "tests"]
    assert "Helps Impact (60% of the points) and Quality (40% of the points)" in plan["chosen"][0]["why"]
    assert "only" in next(proof["why_not"] for proof in plan["others"] if proof["kind"] == "run")
    tasks = read_tasks(read_board(project))
    assert [tasks[proof["task"]]["by_hand"] for proof in plan["chosen"]] == [True, False, False]
    assert any("N of 20 real menus right (users)" in item and "60 minutes" in item for item in list_waiting(read_board(project), "v"))
    assert choose_step(read_board(project), "v") == "build"
    assert "a person" in evidence_plan.describe_proof_plan(project)


def test_some_proof_comes_even_if_nobody_has_time(project, ask):
    ask["answer"] = [suggest("users", minutes=20), suggest("expert", minutes=20), suggest("merged", minutes=20), suggest("tests", chance=30)]
    chosen = evidence_plan.plan_proof(project, "claude")["chosen"]
    assert len(chosen) == 3 and not chosen[-1]["by_hand"]


def test_proof_never_needs_more_of_a_persons_time_than_they_have(project, ask):
    ask["answer"] = [suggest("users", minutes=80), suggest("expert", minutes=80), suggest("tests")]
    assert [proof["kind"] for proof in evidence_plan.plan_proof(project, "claude")["chosen"]] == ["users", "tests"]


def test_when_rivals_collect_new_proof_the_choice_is_made_again(project, ask):
    evidence_plan.plan_proof(project, "claude")
    assert choose_step(read_board(project), "v") == "build"
    evidence_plan.save_rival_proof(project, [{"name": "a", "proof": {"users": "Tested with 40 nurses", "benchmark": "94%"}}], ["a"])
    assert choose_step(read_board(project), "v") == "evidence"
    ask["answer"] = [suggest("users", minutes=30), suggest("run")]
    plan = evidence_plan.plan_proof(project, "claude")
    assert "Strong rivals now show this, and we don't: users." in ask["questions"][-1] and "Tested with 40 nurses" in ask["questions"][-1]
    assert [proof["kind"] for proof in plan["chosen"]] == ["benchmark", "users"]  # the old choice stays
    assert choose_step(read_board(project), "v") == "build"


def test_nobody_is_asked_if_we_have_what_the_rivals_show(project, ask):
    evidence_plan.plan_proof(project, "claude")
    evidence_plan.save_rival_proof(project, [{"name": "a", "proof": {"benchmark": "94%"}}], ["a"])
    evidence_plan.plan_proof(project, "claude")
    assert len(ask["questions"]) == 1 and choose_step(read_board(project), "v") == "build"


def test_an_answer_without_usable_proof_is_an_error_and_not_a_guess(project, ask):
    ask["answer"] = "I would test it."
    with pytest.raises(ValueError, match="no usable proof"):
        evidence_plan.plan_proof(project, "claude")
    assert len(ask["questions"]) == 2 and get(project, "proof_plan") is None


# ---------- Recording it ----------

def test_proof_that_is_planned_already_is_not_suggested_again(project, ask):
    from allnighter.hackathon import add_tasks

    add_tasks(project, [{**TASK, "title": "Let 5 signers try it", "kind": "evidence", "proof_kind": "users"}])
    evidence_plan.plan_proof(project, "claude")
    assert "suggest something else: Let 5 signers try it (it works)" in ask["questions"][0]
    with pytest.raises(ValueError, match="one of: users, expert"):
        add_tasks(project, [{**TASK, "kind": "evidence", "proof_kind": "votes"}])


def test_the_next_agent_is_asked_if_the_first_one_reached_its_limit(project, ask, monkeypatch):
    asked = []

    def ask_agent(agent, question, **_):
        asked.append(agent)
        if len(asked) == 1:
            raise RuntimeError("You've hit your session limit")
        return "Here it is: " + json.dumps([suggest(criteria="Impact (30%)")]) + " Sources: [1]"  # almost the form that we asked for

    monkeypatch.setattr("allnighter.agent_model.ask_agent", ask_agent)
    monkeypatch.setattr("allnighter.hack_commands.list_agents", lambda project: ["claude", "antigravity"])
    monkeypatch.chdir(project)
    assert main(["evidence", "plan"]) == 0
    assert len({*asked}) == 2 and [proof["criteria"] for proof in get(project, "proof_plan")["chosen"]] == [["Impact"]]


def plan_task(project):
    evidence_plan.plan_proof(project, "claude")
    return get(project, "proof_plan")["chosen"][0]["task"]


def write_program(project, code):
    """A measurement is a program in the project, and no line that somebody typed."""
    (project / "measure.py").write_text(code)
    return [sys.executable, "measure.py"]


def test_a_proof_task_ends_only_with_a_recorded_result(project, ask):
    task_id = plan_task(project)
    with pytest.raises(ValueError, match="can't see this proof yet"):
        finish_task(project, task_id, "17 of 20")
    evidence.measure(project, "17 of 20 menus right", write_program(project, "print('17 of 20 right, baseline 9')"), task_id)
    assert read_tasks(read_board(project))[task_id]["status"] == "done"
    item = next(iter(list_values(read_board(project), "evidence").values()))
    assert item["verified"] and get_kind(item) == "benchmark" and "baseline 9" in (project / item["proof"]).read_text()
    assert [row["ours"] for row in evidence_plan.compare_proof(read_board(project)) if row["kind"] == "benchmark"] == ["proven"]


def test_a_claim_may_only_use_numbers_that_were_measured(project):
    with pytest.raises(ValueError, match="19, but the program didn't print that"):
        evidence.measure(project, "19 of 20 menus right", write_program(project, "print('17 of 20')"))
    with pytest.raises(ValueError, match="exit code 1"):
        evidence.measure(project, "works", write_program(project, "raise SystemExit(1)"))
    assert not list_values(read_board(project), "evidence")


def test_a_report_can_be_opened_by_judges_and_does_not_make_the_code_look_new(project):
    before = get_code_version(project)
    evidence.run_long(project, "Runs on", [sys.executable, "-c", "print('sk-abcdefghijklmnopqrstuvwxyz')"], SECOND, 0.1)
    item = next(iter(list_values(read_board(project), "evidence").values()))
    assert item["proof"].startswith("evidence/runs-on-") and "sk-abc" not in (project / item["proof"]).read_text()
    assert get_code_version(project) == before


def test_a_long_run_that_fails_becomes_a_task(project):
    for _ in range(3):
        evidence.run_long(project, "Runs on", [sys.executable, "-c", "raise SystemExit('no key')"], 5 * SECOND)  # a busy laptop needs a moment to start it
    tasks = [task for task in read_tasks(read_board(project)).values() if task["kind"] == "fix"]
    assert [task["by_hand"] for task in sorted(tasks, key=lambda task: task["order"])] == [False, False, True] and "no key" in tasks[0]["notes"]


def test_a_run_in_the_background_can_be_stopped(project, ask, monkeypatch, capsys):
    monkeypatch.chdir(project)
    task_id = plan_task(project)
    assert main(["evidence", "run", "Runs on", "--background", "--hours", "1", "--every", "0.2", "--task", task_id, "--", sys.executable, "-c", "pass"]) == 0
    evidence_id = capsys.readouterr().out.split("Evidence ")[1].split(":")[0]

    def item():
        return get(project, f"evidence/{evidence_id}") or {}

    give_up = time.time() + 20
    while not item() and time.time() < give_up:
        time.sleep(0.1)
    while read_tasks(read_board(project))[task_id]["status"] != "done" and time.time() < give_up:
        time.sleep(0.1)
    assert read_tasks(read_board(project))[task_id]["status"] == "done"
    evidence.stop_run(project, evidence_id)
    while item()["running"] and time.time() < give_up:
        time.sleep(0.1)
    assert not item()["running"] and not item()["verified"] and item()["run"]["stopped"]
    assert not [task for task in list_open_tasks(read_board(project)) if task["kind"] == "fix"]  # stopping isn't failing


def test_a_run_on_a_laptop_that_was_switched_off_is_not_running():
    assert evidence.is_running({"running": True, "time": time.time()})
    assert not evidence.is_running({"running": True, "time": time.time() - 3600})
