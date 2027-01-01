"""Laptops for the team tests. A bare Git repository stands in for GitHub."""
import shutil
import subprocess

import pytest

from allnighter import autopilot, browser, lessons, models, people, setup_project, trouble
from allnighter.setup_project import turn_on
from tests.helpers import run_git


@pytest.fixture(autouse=True)
def home_of_this_test(tmp_path_factory, monkeypatch):
    """Lessons, chosen models and the list of projects live in the home folder. No test may read or change the real ones."""
    home = tmp_path_factory.mktemp("home") / ".allnighter"
    monkeypatch.setattr(lessons, "lessons_path", lambda: home / "lessons.json")
    monkeypatch.setattr(models, "models_path", lambda: home / "models.json")
    monkeypatch.setattr(people, "usual_team_path", lambda: home / "usual_team.json")
    monkeypatch.setattr(setup_project, "projects_path", lambda: home / "projects.json")


@pytest.fixture(autouse=True)
def no_question_to_a_real_agent(monkeypatch):
    """The night asks an agent that fails if it's still there, and the lead agent looks at results. In a test that would start a real one."""
    monkeypatch.setattr(autopilot, "can_answer", lambda _: False)
    real, make_command = autopilot.run_session, autopilot.make_command

    def run_session(*args, **more):
        if autopilot.make_command is make_command:
            raise RuntimeError("No test starts a real agent.")
        return real(*args, **more)
    monkeypatch.setattr(autopilot, "run_session", run_session)


@pytest.fixture(autouse=True)
def online(monkeypatch):
    """No test asks the real internet whether it is there."""
    monkeypatch.setattr(trouble, "has_internet", lambda: True)


@pytest.fixture(autouse=True)
def impatient(monkeypatch):
    """Tests also try demos that never answer."""
    monkeypatch.setattr(browser, "SLOW_ANSWER", 12_000)


@pytest.fixture(scope="session")
def team_template(tmp_path_factory):
    """Build everything once. Each test then gets its own copy, which is much faster."""
    folder = tmp_path_factory.mktemp("team")
    for name in ("project.git", "team.git"):
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(folder / name)], check=True)

    krish = folder / "krish"
    run_git(folder, "clone", "-q", "project.git", "krish")
    run_git(krish, "switch", "-q", "-c", "main")
    (krish / "app.py").write_text("def login():\n    return None\n")
    (krish / "old.py").write_text("x = 1\n")
    (krish / ".gitignore").write_text("ignored.txt\n")
    run_git(krish, "add", "-A")
    run_git(krish, "commit", "-qm", "first")
    run_git(krish, "push", "-q", "-u", "origin", "main")
    run_git(folder, "clone", "-q", "project.git", "asha")
    for person in ("krish", "asha"):
        turn_on(folder / person, ["pytest"], [])
    return folder


@pytest.fixture
def repositories(tmp_path, team_template):
    """The project's repository and the team's private one, plus both laptops."""
    shutil.copytree(team_template, tmp_path, dirs_exist_ok=True)
    for person in ("krish", "asha"):
        run_git(tmp_path / person, "remote", "set-url", "origin", str(tmp_path / "project.git"))
    return {"project": str(tmp_path / "project.git"), "team": str(tmp_path / "team.git")}


@pytest.fixture
def krish(tmp_path, repositories):
    return tmp_path / "krish"


@pytest.fixture
def asha(tmp_path, repositories):
    return tmp_path / "asha"
