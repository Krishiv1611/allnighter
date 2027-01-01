"""The search for the idea, taking over a project that exists already, and a context of its own for each hackathon."""
import json
import time
from types import SimpleNamespace

import pytest

from allnighter import autopilot, explore
from allnighter.adopt import describe_handover, hand_over
from allnighter.board import get, list_values, put, read_board
from allnighter.hack_commands import make_step_text
from allnighter.hackathon import HOUR, choose_idea, choose_step, follow_team, leave_hackathon, list_open_tasks, read_tasks, save, skip_step, take_next
from allnighter.settings import read_settings
from tests.helpers import run_git
from tests.test_hackathon import BRIEF, IDEA, PROPOSED, TASK, WINNERS, attack
from tests.test_plan_page import open_app
from tests.test_hackathon import project as project_with_code  # noqa: F401 (the fixture)

OURS = {
    "name": "MenuMate", "one_line": "Reads a menu and lists the dishes", "user": "A tourist who doesn't speak the language", "main_path": "photo, then the list",
    "features": ["Photo"], "frontend": False, "works": [{"what": "Reading a photo", "how": "I tried 3 menus"}], "missing": ["It shows no allergies"], "runs": False,
}
CARDS = [{"name": f"team{number}/app", "description": "Chat with a menu", "readme": "It uses Gemini", "limits": "No offline mode" if number == 1 else ""} for number in range(1, 5)]


@pytest.fixture
def project(project_with_code):
    (project_with_code / "app.py").unlink()
    return project_with_code


def step(project):
    return choose_step(read_board(project), "v1")


def finish_research(project):
    put(project, "rivals", [])
    save(project, "winners", WINNERS)


def judge(question):
    """Every idea gets the same points, and the team's own one a few more."""
    ideas = dict(line.removeprefix("Idea ").split(":", 1) for line in question.splitlines() if line.startswith("Idea "))
    return json.dumps({number: {"scores": {"Impact": 8 if "A tourist who" in idea else 5, "Quality": 5}, "loses": "too common", "test_first": "a menu"} for number, idea in ideas.items()})


# ---------- A project that exists already ----------

def test_code_in_the_folder_is_noticed(project):
    (project / "README.md").write_text("Notes")
    save(project, "brief", BRIEF)
    assert step(project) == "hunt"  # a README alone is no project
    put(project, "brief", None)
    (project / "app.py").write_text("print('menu')")
    save(project, "brief", BRIEF)
    assert step(project) == "adopt"
    text = make_step_text(project, "claude")
    assert "Take over what the team has" in text and "app.py" in text
    put(project, "handover", None)
    save(project, "brief", {**BRIEF, "must": ["public repository", "video"]})  # a correction, when the code may be ours
    assert step(project) == "hunt"


def test_the_facts_show_old_commits_and_what_the_team_said(project):
    (project / "app.py").write_text("print('menu')")
    run_git(project, "init", "-q")
    run_git(project, "add", "-A")
    run_git(project, "commit", "-qm", "first")
    hand_over(project, "An app that reads menus")
    begins = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + HOUR))
    save(project, "brief", {**BRIEF, "begins": begins, "old_code": "Only code from the weekend counts"})
    text = make_step_text(project, "claude")
    assert "The team says: An app that reads menus" in text
    assert "1 of them are older than the hackathon's start" in text and "Only code from the weekend counts" in text


def test_rivals_and_winners_are_studied_while_a_teammate_takes_the_project_over(project):
    """Three people waited for one agent that read the code, and the agent didn't hear what the others had written."""
    hand_over(project, "An app that reads menus", "krish")
    save(project, "brief", BRIEF)
    put(project, "about/asha", "Keep the photo part")
    assert take_next(project, "krish", "claude")[0] == "adopt"
    assert "asha also says: Keep the photo part" in describe_handover(project, read_board(project))
    assert take_next(project, "asha", "claude")[::2] == ("hunt", "")
    assert take_next(project, "ravi", "claude")[::2] == ("research", "")
    assert take_next(project, "me", "claude")[2]  # the ideas need what those three find


def test_a_stronger_version_must_beat_the_teams_own_idea(project):
    hand_over(project, "An app that reads menus")
    save(project, "brief", BRIEF)
    save(project, "ours", OURS)
    assert [task["title"] for task in read_tasks(read_board(project)).values() if task["status"] == "done"] == ["Reading a photo"]
    assert step(project) == "hunt"
    finish_research(project)
    put(project, "longlist", [])
    text = make_step_text(project, "claude")
    assert "One of your 3 must be MenuMate" in text and "It shows no allergies" in text
    with pytest.raises(ValueError, match="must be the team's own idea under its name, MenuMate"):
        save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other"}])
    mine = {**PROPOSED, "name": "MenuMate"}
    with pytest.raises(ValueError, match="Missing: changes"):
        save(project, "ideas", [PROPOSED, mine])
    save(project, "ideas", [{**PROPOSED, "changes": "keeps the photo part"}, {**mine, "changes": "nothing"}])
    attack(project, SafePlate=70, MenuMate=60)
    choose_idea(project, "SafePlate", "Asha")
    assert step(project) == "plan"  # what worked before is no plan
    text = make_step_text(project, "claude")
    assert "Plan only what is missing" in text and "Reading a photo" in text


def test_a_team_that_keeps_its_idea_goes_on_right_away(project):
    save(project, "brief", BRIEF)
    hand_over(project, "An app that reads menus")
    assert "The idea stays MenuMate" in save(project, "ours", {**OURS, "keep": True, "runs": True})
    finish_research(project)
    assert step(project) == "council", "nobody has looked yet why it could lose"
    put(project, "idea", {**get(project, "idea"), "council": IDEA["council"]})
    assert step(project) == "plan" and "keep" not in get(project, "idea")
    save(project, "tasks", [TASK])  # the main path works, so no task has to build it
    put(project, "proof_plan", {"seen": [], "chosen": [], "others": []})
    assert step(project) == "check"  # does it really work? That comes before new work
    assert len(list_open_tasks(read_board(project))) == 1


def test_near_the_deadline_the_idea_stays_and_the_rest_gets_finished(project):
    save(project, "brief", BRIEF)
    put(project, "brief", {**get(project, "brief"), "started": time.time() - 40 * HOUR, "deadline_time": time.time() + 2 * HOUR})
    assert step(project) == "adopt"
    assert "Little time is left" in make_step_text(project, "claude")
    assert "too little time is left for another one" in save(project, "ours", OURS)
    assert get(project, "idea")["name"] == "MenuMate" and step(project) == "check"


@pytest.mark.parametrize("change, words", [
    ({"runs": None}, "from start to end right now"), ({"works": ["Login"]}, "must be a list like this"), ({"works": [{"what": "Login"}]}, "Missing: how"),
    ({"runs": True, "frontend": True}, "save its demo steps first"), ({"user": "everyone"}, "one specific user"),
])
def test_a_vague_handover_is_refused(project, change, words):
    save(project, "brief", BRIEF)
    with pytest.raises(ValueError, match=words):
        save(project, "ours", {**OURS, **change})


def test_nothing_is_handed_over_twice(project):
    with pytest.raises(ValueError, match="There is no code in this folder yet"):
        hand_over(project)
    save(project, "brief", BRIEF)
    save(project, "idea", IDEA)
    with pytest.raises(ValueError, match="Allnighter knows your idea already: SafePlate"):
        hand_over(project, "Another one")


def test_the_night_goes_on_with_the_teams_own_idea(project, monkeypatch):
    save(project, "brief", BRIEF)
    save(project, "ours", OURS)
    finish_research(project)
    put(project, "longlist", [])
    save(project, "ideas", [{**PROPOSED, "changes": "all new"}, {**PROPOSED, "name": "MenuMate", "changes": "nothing"}])
    attack(project, SafePlate=71, MenuMate=60)
    put(project, "answered", 1)
    steps = []
    monkeypatch.setattr(autopilot, "run_agent", lambda *_: steps.append(step(project)) or {"tokens": 1, "answer": "ok", "failed": False, "out_of_usage": False})
    autopilot.run(project, ["claude"], "me", 2, 1, 1000)
    assert get(project, "idea")["name"] == "MenuMate" and steps[0] == "plan"
    assert any("The council prefers SafePlate (71 against 60 of 100)" in note["text"] for note in list_values(read_board(project), "note").values())


# ---------- The search for ideas ----------

@pytest.fixture
def agents(monkeypatch):
    """Agents that answer each kind of question. Returns what they were asked."""
    asked = []

    def answer(agent, question, **_):
        asked.append(question)
        if question.startswith("You help a hackathon team"):
            return json.dumps({"kinds": [{"what": "Chat", "projects": [1, 2, 3, 99]}, {"what": "Maps", "projects": [4]}], "gaps": [{"gap": "Nobody helps offline", "why": "1 admits it", "projects": [1]}],
                               "strongest": [{"project": 2, "strong": "fast", "lacks": "tests"}, {"project": 50, "strong": "x", "lacks": "y"}]})
        if question.startswith("You look for the idea"):
            words = [f"{'abcdefgh'[asked.index(question)] * 3}{letter * 3}" for letter in "xy"]  # nobody else has these
            return "Here they are: " + json.dumps([{"name": word, "one_line": f"{word} {word[::-1]}", "user": "a vet", "main_path": "a, b"} for word in words])
        return judge(question)

    monkeypatch.setattr("allnighter.agent_model.ask_agent", answer)
    monkeypatch.setattr(explore, "fetch_cards", lambda project, rivals: CARDS)
    return asked


def test_the_search_reads_the_rivals_and_ranks_many_ideas(project, agents):
    save(project, "brief", {**BRIEF, "sponsors": [{"tool": "Gemini API", "counts": "prize", "why": "Best use of Gemini"}]})
    finish_research(project)
    ideas = explore.explore(project, ["claude", "codex"])
    field = get(project, "field")
    assert [(item["what"], item["count"]) for item in field["kinds"]] == [("Chat", 3), ("Maps", 1)]  # Python counts, and project 99 doesn't exist
    assert field["strongest"] == [{"name": "team2/app", "strong": "fast", "lacks": "tests"}] and field["tools"] == {"Gemini API": 4}
    assert "ADMITS: No offline mode" in agents[0]
    assert len(ideas) == 10 and {idea["from"] for idea in ideas} == {"people", "gaps", "sponsors", "judges", "winners"}
    text = make_step_text(project, "claude")
    assert "Nobody helps offline" in text and "The best 8 of 10 ideas" in text


def test_whoever_ends_first_hears_that_the_ideas_are_saved(project, agents, capsys):
    """The page once showed only that the step was over, so it looked like a search without a result."""
    from allnighter.plan_page import describe_plan
    from allnighter.jobs import Worker

    save(project, "brief", BRIEF)
    finish_research(project)
    put(project, "claim/explore-1", "asha/allnighter")
    assert explore.explore(project, ["claude"]) is None
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last.startswith("Your 10 ideas are saved. asha is still at work on the ideas.") and "don't start it again" in last
    assert describe_plan(project, Worker(project))["found"] == [{"person": "me", "count": 10}]


def test_the_teams_own_idea_is_judged_like_all_the_others(project, agents):
    save(project, "brief", BRIEF)
    save(project, "ours", OURS)
    finish_research(project)
    ideas = explore.explore(project, ["claude"])
    assert ideas[0]["name"] == "MenuMate" and ideas[0]["total"] > ideas[1]["total"]
    assert {idea["from"] for idea in ideas} == {"team", "ours", "people", "gaps", "judges", "new"}
    assert not any("ours" in question for question in agents if question.startswith("Judge"))
    assert "The team's own idea, as it is today, is number 1 of 11" in explore.describe_longlist(read_board(project))


def test_sixty_ideas_have_names_that_an_agent_can_repeat(project):
    """They were letters once, and after Z came [ and a backslash."""
    from allnighter.council import make_council_question

    save(project, "brief", BRIEF)
    question, numbers = make_council_question({**read_board(project), "ideas": [{**PROPOSED, "name": f"Name {number}"} for number in range(60)]})
    assert [*numbers] == [str(number) for number in range(1, 61)] and len({*numbers.values()}) == 60
    assert all(f"\nIdea {number}: " in question for number in numbers)


def test_another_agent_answers_if_one_cannot(project, agents, monkeypatch):
    from allnighter import agent_model

    save(project, "brief", BRIEF)
    finish_research(project)
    works = agent_model.ask_agent

    def answer(agent, question, **options):
        if agent == "claude" and not question.startswith("Judge"):
            raise RuntimeError("Claude Code has reached its limit")
        return works(agent, question, **options)

    monkeypatch.setattr(agent_model, "ask_agent", answer)
    assert len(explore.explore(project, ["claude", "codex"])) == 10


def test_the_same_idea_is_kept_once_but_one_person_can_have_several():
    nurse = "A night nurse in a small hospital"
    ideas = [
        {"name": "NothingDropped", "one_line": "Checks a night nurse's spoken handover against the ward's written orders and names every pending task she left out.", "user": nurse},
        {"name": "HandoverCheck", "one_line": "Checks a nurse's spoken handover against written orders, and names each pending task that she left out.", "user": nurse},
        {"name": "ReadBack", "one_line": "Gives a night nurse a checked, doctor-confirmed record of medicine orders spoken over the phone.", "user": nurse},
        {"name": "readback", "one_line": "Something else entirely", "user": nurse},
    ]
    assert [idea["name"] for idea in explore.drop_twins(ideas)] == ["NothingDropped", "ReadBack"]


def test_each_quote_is_looked_up(monkeypatch):
    class Page:
        text = "<html><body><p>I read every  label twice, honestly.</p></body></html>"
        headers = {"content-type": "text/html"}

    def download(address):
        if "closed" in address:
            raise ValueError("doesn't let programs read it.")
        if "invented" in address:
            raise ValueError("answered 404. Check the link.")
        return Page()

    monkeypatch.setattr("allnighter.sources.download", download)
    monkeypatch.setattr("allnighter.sources.is_page", lambda answer: True)
    need = [{"quote": "I read every label twice", "source": "https://a.example"}, {"quote": "It never happens", "source": "https://a.example"}, {"quote": "x", "source": "https://closed.example"}, {"quote": "y", "source": "https://invented.example"}]
    ideas = explore.check_needs([{"name": "SafePlate", "need": need}])
    assert [item["seen"] for item in ideas[0]["need"]] == ["yes", "no", "closed", "gone"]
    said = explore.describe_needs(ideas)
    assert "It never happens" in said and "no program read it" in said and "doesn't open" in said and "label twice" not in said


@pytest.mark.parametrize("change, words", [
    ({"need": [{"quote": "one", "source": "https://a.example"}]}, "must quote 2 real people"), ({"tried": ""}, "try its riskiest part"),
    ({"payer": {}}, "find out who would pay"), ({"payer": {"who": "schools", "quote": "They would love it"}}, "say so honestly instead"), ({"payer": {"who": "schools", "none": "nothing found"}}, "say so honestly instead"),
])
def test_an_idea_needs_real_people_and_a_first_try(project, change, words):
    save(project, "brief", BRIEF)
    with pytest.raises(ValueError, match=words):
        save(project, "ideas", [{**PROPOSED, **change}, {**PROPOSED, "name": "Other"}])


def test_an_idea_names_its_closest_rival(project):
    save(project, "brief", BRIEF)
    put(project, "rivals", [{"name": "a/b", "description": "x"}])
    with pytest.raises(ValueError, match="closest rival"):
        save(project, "ideas", [{**PROPOSED, "rivals": []}, {**PROPOSED, "name": "Other"}])


def test_the_council_also_judges_an_idea_that_was_chosen_without_it(project, monkeypatch):
    """The team typed its own idea in and built it, and no agent had looked for what exists already."""
    from allnighter import council

    def ask_agent(agent, question, **_):
        points = 9 if agent == "claude" else 5
        return json.dumps({number: {"scores": {"Impact": points, "Quality": points}, "loses": "too late", "exists": "", "test_first": "the camera"} for number in ("1", "2")})

    monkeypatch.setattr("allnighter.agent_model.ask_agent", ask_agent)
    save(project, "brief", BRIEF)
    put(project, "ideas", [PROPOSED])
    put(project, "idea", {**IDEA, "name": "Typed in"})
    result = council.ask_council(project, ["claude", "antigravity"])
    assert {*result} == {"SafePlate", "Typed in"} and result["Typed in"]["total"] == 70
    assert [said["total"] for said in get(project, "idea")["council"]] == [90, 50], "a person sees how far the judges are apart"
    assert "less than 13 points apart" in council.describe_council(result) and "Antigravity, 50 points" in council.describe_council(result)


def test_the_council_judges_a_changed_idea_again(project):
    save(project, "brief", BRIEF)
    finish_research(project)
    put(project, "longlist", [])
    other = {**PROPOSED, "name": "Other"}
    save(project, "ideas", [PROPOSED, other])
    attack(project, SafePlate=50, Other=40)
    put(project, "answered", 1)
    assert step(project) == "choose"
    save(project, "ideas", [{**PROPOSED, "user": "A parent of a child with a nut allergy, on holiday"}, other])
    assert step(project) == "council" and [*get(project, "council")] == ["Other"]


# ---------- Each hackathon has its own context ----------

def test_another_hackathon_does_not_mix_with_this_one(project):
    save(project, "brief", BRIEF)
    with pytest.raises(ValueError, match="allnighter fresh"):
        save(project, "brief", {**BRIEF, "name": "Other Hack"})
    save(project, "brief", {**BRIEF, "name": "test-hack"})  # only written in another way
    save(project, "brief", {**BRIEF, "name": "Test Hack 2027"}, is_same=True)
    assert get(project, "brief")["name"] == "Test Hack 2027"


def test_the_next_hackathon_starts_with_an_empty_context(project):
    save(project, "brief", BRIEF)
    save(project, "idea", IDEA)
    put(project, "about/me", "I know maps")
    put(project, "rivals", [{"name": "a/b"}])
    home = project / ".allnighter"
    (home / "video").mkdir()
    (home / "video" / "story.json").write_text("{}")
    (home / "keep.txt").write_text("not ours to move")
    said = leave_hackathon(project)
    board = read_board(project)
    assert {*board} == {"about/me", "hackathon", "handover"} and "SafePlate" in board["handover"]["text"]
    assert step(project) == "read" and not (home / "video").exists() and (home / "keep.txt").exists()
    folder = project / said.split(" put away in ")[1].split(". The code")[0]
    assert json.loads((folder / "board.json").read_text(encoding="utf-8"))["rivals"] == [{"name": "a/b"}] and (folder / "video" / "story.json").exists()
    save(project, "brief", {**BRIEF, "name": "Other Hack"})
    assert step(project) == "adopt"  # the project itself goes on


def test_a_teammates_old_files_go_too(project):
    save(project, "brief", BRIEF)
    (project / ".allnighter" / "sources").mkdir()
    follow_team(project, read_board(project))
    assert (project / ".allnighter" / "sources").exists()
    put(project, "hackathon", "abcd")  # a teammate began another one
    follow_team(project, read_board(project))
    assert not (project / ".allnighter" / "sources").exists() and read_settings(project)["hackathon"] == "abcd"
    (project / ".allnighter" / "sources").mkdir()
    follow_team(project, read_board(project))
    assert (project / ".allnighter" / "sources").exists()


def test_a_file_that_is_in_use_waits_for_the_next_look(project):
    """The page tried it every 4 seconds. Each time it failed with an error, and copied what it couldn't move."""
    save(project, "brief", BRIEF)
    video = project / ".allnighter" / "video"
    video.mkdir()
    (video / "final.mp4").write_bytes(b"old")
    put(project, "hackathon", "abcd")
    page = open_app(project)
    with open(video / "final.mp4", "rb"):
        for _ in range(3):
            assert page.get("/api/plan").status_code == 200
        if (video / "final.mp4").exists():  # Windows doesn't move a file that is open
            assert not [*(project / ".allnighter" / "old").rglob("final.mp4")]
            assert len([*(project / ".allnighter" / "old").iterdir()]) <= 1
    page.get("/api/plan")
    assert not video.exists() and len([*(project / ".allnighter" / "old").rglob("final.mp4")]) == 1


# ---------- Models ----------

@pytest.mark.parametrize("agent, quick, careful", [
    ("claude", ["--model", "sonnet", "-p"], ["--effort", "high", "-p"]),
    ("codex", ["-c", "model_reasoning_effort=low", "exec"], ["-c", "model_reasoning_effort=high", "exec"]),
    ("antigravity", ["--effort", "low", "--settings"], ["--effort", "high", "--settings"]),
])
def test_the_idea_gets_the_best_model_and_small_questions_a_cheap_one(monkeypatch, agent, quick, careful):
    from allnighter import agent_model

    commands = []
    monkeypatch.setattr(agent_model.shutil, "which", lambda program: program)
    monkeypatch.setattr(autopilot.shutil, "which", lambda program: program)
    monkeypatch.setattr(agent_model, "run_program", lambda command, *_: commands.append(command[1:4]) or type("Result", (), {"stdout": "yes", "returncode": 0})())
    agent_model.ask_agent(agent, "Score this")
    agent_model.ask_agent(agent, "Find an idea", think=True)
    assert commands == [quick, careful]
    assert autopilot.make_command(agent, "go", "idea")[0][1:3] == careful[:2]
    assert careful[1] not in autopilot.make_command(agent, "go", "build")[0]


def test_a_link_of_googles_search_becomes_the_pages_own_address(monkeypatch):
    answers = {"a": "https://forum.example/1", "b": "javascript:alert(1)"}
    monkeypatch.setattr(explore.httpx, "head", lambda link, timeout: SimpleNamespace(headers={"location": answers[link[-1]]}))
    google = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/"
    assert explore.find_real_address(google + "a") == "https://forum.example/1"
    assert explore.find_real_address(google + "b") == google + "b", "only a web address may replace it"
    assert explore.find_real_address("https://forum.example/2") == "https://forum.example/2"


# ---------- The people who judge ----------

def test_research_finds_out_who_judges(project):
    """The criteria are filled in by people, and no step had asked who they are."""
    save(project, "brief", {**BRIEF, "judges": ["Asha Rao, teacher of the deaf"], "judging": "a table round, 4 minutes each"})
    put(project, "rivals", [])
    put(project, "hunt", {})
    skip_step(project, "adopt")
    text = make_step_text(project, "claude")
    assert "Who are they?" in text and "Asha Rao, teacher of the deaf" in text and "4 minutes each" in text
    for judges in (None, "nobody", {"how": "live"}, {**WINNERS["judges"], "people": []}, {**WINNERS["judges"], "people": [{"who": "x"}]}):
        with pytest.raises(ValueError):
            save(project, "winners", {**WINNERS, "judges": judges})
    save(project, "winners", WINNERS)


def test_every_step_that_shapes_what_judges_see_knows_them(project):
    from allnighter.hack_commands import FACTS

    save(project, "brief", {**BRIEF, "judging": "only the video"})
    put(project, "rivals", [])
    put(project, "idea", {**IDEA, "moment": "a photo turns red where the nuts are"})
    put(project, "check", {"problems": []})
    said = lambda step: FACTS[step](project, read_board(project))  # noqa: E731
    assert "only the video" in said("idea"), "before the research we know at least what the rules say"
    save(project, "winners", WINNERS)
    for step in ("idea", "plan", "improve", "video", "submit", "jury"):
        assert "A school's head, education: cares about children who can use it alone" in said(step), step
    for step in ("plan", "build", "improve", "video"):
        assert "turns red where the nuts are" in said(step), step


def test_the_search_and_the_council_think_of_the_people_who_judge(project, agents):
    save(project, "brief", BRIEF)
    finish_research(project)
    explore.explore(project, ["claude"])
    searches, council = [question for question in agents if "START HERE" in question], [question for question in agents if question.startswith("Judge")]
    assert any("START HERE: the people who judge" in question for question in searches)
    assert all("A school's head" in question and "strong twice" in question for question in searches)
    assert council and all("A school's head" in question and '"human"' in question for question in council)


def test_an_idea_that_people_remember_beats_one_that_only_fills_the_criteria(project, monkeypatch):
    from allnighter import council

    def ask_agent(agent, question, **_):
        ideas = dict(line.removeprefix("Idea ").split(":", 1) for line in question.splitlines() if line.startswith("Idea "))
        points = {number: (9, 2) if "Reads a menu" in idea else (7, "9/10") for number, idea in ideas.items()}
        return json.dumps({number: {"scores": {"Impact": rules, "Quality": rules}, "human": human, "retell": "the red menu", "doubt": "is it right?", "loses": "x"} for number, (rules, human) in points.items()})

    monkeypatch.setattr("allnighter.agent_model.ask_agent", ask_agent)
    save(project, "brief", BRIEF)
    put(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Correct", "one_line": "Reads a menu and lists it"}])
    result = council.ask_council(project, ["claude"])
    assert (result["SafePlate"]["total"], result["Correct"]["total"]) == (76, 69), "the criteria are 70% of it"
    assert (result["SafePlate"]["rules"], result["SafePlate"]["human"]) == (70, 90)
    said = council.describe_council(result)
    assert "a judge would tell the others: the red menu" in said and "a judge would doubt: is it right?" in said


def test_a_stranger_tells_us_what_people_will_remember(project, monkeypatch):
    from allnighter import evidence_plan, fresh_eyes
    from allnighter.hack_commands import FACTS

    save(project, "brief", BRIEF)
    finish_research(project)
    put(project, "idea", {**IDEA, "moment": "the photo turns red"})
    folder = project / ".allnighter" / "check"
    folder.mkdir()
    (folder / "desktop.png").write_bytes(b"")
    asked = []
    monkeypatch.setattr("allnighter.agent_model.ask_agent", lambda agent, question, *_, **__: asked.append(question) or json.dumps(
        {"what": "a form", "who": "unclear", "confused": "nothing", "retell": "another form for menus", "weaknesses": []}))
    assert "another judge an hour later: another form for menus" in fresh_eyes.describe_eyes(*fresh_eyes.look_with_fresh_eyes(project, "claude", "app"))
    board = read_board(project)
    assert "A school's head" in asked[0] and "A school's head" in evidence_plan.make_plan_question(project, board)
    improve = FACTS["improve"](project, board)
    assert "another form for menus" in improve and "the photo turns red" in improve


def test_an_idea_says_what_a_judge_sees_first(project):
    save(project, "brief", BRIEF)
    with pytest.raises(ValueError, match="moment"):
        save(project, "ideas", [PROPOSED, {**PROPOSED, "name": "Other", "moment": ""}])
