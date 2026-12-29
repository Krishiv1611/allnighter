"""A repository under any name, and another name later."""
import json

import pytest

from allnighter import github, people, repository, team
from allnighter.board import put, read_board
from allnighter.code_version import run_git as read_git
from allnighter.team_sync import allnighter_file, read_team, write_json
from tests.helpers import run_git


class Hub:
    """GitHub with one account. `repos` is {name: its details}."""
    def __init__(self, folder):
        self.repos, self.calls, self.folder, self.hub = {}, [], folder, folder / "hub.git"

    def answer(self, project, *arguments, **_):
        self.calls.append(" ".join(arguments))
        if arguments[:2] == ("api", "user"):
            return json.dumps({"login": "asha"})
        if arguments[0] == "api" and arguments[1].startswith("users/"):
            return json.dumps({"login": arguments[1].removeprefix("users/")})
        if arguments[0] == "api" and "/collaborators" in arguments[1]:
            return "" if "PUT" in arguments else json.dumps([{"login": "asha", "permissions": {"push": True}}])
        if arguments[0] == "api" and ("invitations" in arguments[1] or "actions" in arguments[1]):
            return "[]"
        if arguments[0] == "api":
            name = arguments[1].removeprefix("repos/")
            if name not in self.repos:
                raise ValueError("GitHub said: Not Found (HTTP 404)")
            return json.dumps(self.repos[name])
        if arguments[:2] == ("repo", "create"):
            self.add(arguments[2].removeprefix("asha/"))
            if arguments[2].endswith("-allnighter"):
                return ""
            run_git(self.folder, "init", "-q", "--bare", str(self.hub))
            run_git(project, "remote", "add", "origin", str(self.hub))
        if arguments[:2] == ("repo", "view"):
            return json.dumps({"nameWithOwner": "asha/night-owls"})
        return ""

    def add(self, name, is_owner=True):
        self.repos[f"asha/{name}"] = {"full_name": f"asha/{name}", "private": True, "permissions": {"admin": is_owner}}


@pytest.fixture
def hub(tmp_path, monkeypatch):
    fake = Hub(tmp_path)
    monkeypatch.setattr(github, "run_gh", fake.answer)
    return fake


@pytest.fixture
def folder(tmp_path):
    project = tmp_path / "night-owls"
    project.mkdir()
    run_git(project, "init", "-q", "-b", "main")
    run_git(project, "config", "user.name", "Asha")
    run_git(project, "config", "user.email", "asha@example.com")
    (project / "notes.txt").write_text("not ready yet")
    return project


@pytest.mark.parametrize("typed, name", [("Night Owls!", "Night-Owls"), (" ../shop.git ", "shop"), ("a.b_c-9", "a.b_c-9")])
def test_any_words_become_a_name_that_github_allows(typed, name):
    assert repository.read_name(typed) == name


def test_a_project_without_an_idea_gets_a_private_repository(folder, hub):
    assert "asha/night-owls is on GitHub now" in repository.set_name(folder, "night owls")
    assert "repo create night-owls --private --source . --remote origin" in hub.calls
    assert read_git(hub.hub, "log", "--format=%s", "main").strip() == "Start the project", "teammates must begin with the same commit"
    assert read_git(hub.hub, "ls-tree", "--name-only", "main").split() == ["README.md"], "nobody asked to publish the rest"


def test_every_new_repository_includes_the_usual_team(folder, hub, monkeypatch):
    monkeypatch.setattr(team, "start_saving", lambda project, now=False: None)
    monkeypatch.setattr(team, "fetch_team", lambda project, url: None)
    monkeypatch.setattr("allnighter.cli.connect_agents", lambda project: None)
    people.save_usual_team("ravi asha, meera ravi")
    assert people.read_usual_team() == ["ravi", "asha", "meera"]
    (folder / ".allnighter").mkdir()
    assert "GitHub invited ravi and meera" in repository.set_name(folder, "night-owls")
    invited = [call.split()[1] for call in hub.calls if "PUT -f permission=push" in call]
    assert invited == [f"repos/asha/{name}/collaborators/{person}" for name in ("night-owls", "night-owls-allnighter") for person in ("ravi", "meera")]
    assert hub.repos["asha/night-owls-allnighter"]["private"] and read_team(folder)["me"] == "asha"
    assert {key for key in read_board(folder) if key.startswith("member/")} == {"member/ravi", "member/meera", "member/asha"}


def test_the_team_is_invited_also_if_the_first_push_is_refused(folder, hub, monkeypatch):
    """A key in the code stopped the push, and then nobody was ever invited: the next try only said "It's called night-owls already"."""
    monkeypatch.setattr(team, "start_saving", lambda project, now=False: None)
    monkeypatch.setattr(team, "fetch_team", lambda project, url: None)
    monkeypatch.setattr("allnighter.cli.connect_agents", lambda project: None)
    monkeypatch.setattr(repository, "send", lambda project: (_ for _ in ()).throw(ValueError("app.py holds a key, so nothing was pushed.")))
    people.save_usual_team("ravi")
    (folder / ".allnighter").mkdir()
    with pytest.raises(ValueError, match="holds a key"):
        repository.set_name(folder, "night-owls")
    assert read_team(folder) and any("collaborators/ravi" in call for call in hub.calls)


def test_somebody_who_plays_solo_invites_nobody(folder, hub):
    people.save_usual_team("ravi")
    (folder / ".allnighter").mkdir()
    put(folder, "solo", "claude")
    assert "Only you" in repository.set_name(folder, "night-owls") and not any("collaborators" in call for call in hub.calls)


def test_a_name_that_is_taken_changes_nothing(folder, hub):
    hub.add("night-owls")
    with pytest.raises(ValueError, match="has a repository called night-owls on GitHub already"):
        repository.set_name(folder, "night-owls")
    with pytest.raises(ValueError, match="letters or digits"):
        repository.set_name(folder, "???")
    assert not (folder / "README.md").exists() and not any("create" in call for call in hub.calls)


def test_a_better_name_later_also_moves_the_teams_repository(folder, hub):
    hub.add("night-owls")
    run_git(folder, "remote", "add", "origin", "https://github.com/asha/night-owls.git")
    (folder / ".allnighter").mkdir()
    write_json(allnighter_file(folder, "team.json"), {"repository": "asha/night-owls-allnighter", "url": "x", "me": "asha"})
    hub.repos["asha/safeplate"] = {**hub.repos["asha/night-owls"]}  # GitHub leads from a name of the past to the one of today
    assert "asha/night-owls is called asha/safeplate now" in repository.set_name(folder, "safeplate")
    assert hub.calls[-2:] == ["repo rename safeplate-allnighter --repo asha/night-owls-allnighter --yes", "repo rename safeplate --yes"]  # late joiners look for the team by the new name
    assert read_team(folder) == {"repository": "asha/safeplate-allnighter", "url": "https://github.com/asha/safeplate-allnighter.git", "me": "asha"}


def test_only_the_owner_changes_the_name(folder, hub):
    hub.add("night-owls", is_owner=False)
    run_git(folder, "remote", "add", "origin", "https://github.com/asha/night-owls.git")
    with pytest.raises(ValueError, match="Only asha, who owns"):
        repository.set_name(folder, "safeplate")
    with pytest.raises(ValueError, match="called Night-Owls already"):
        repository.set_name(folder, "Night-Owls")


def test_a_new_git_learns_who_we_are(tmp_path, hub, monkeypatch):
    """Right after our own button had installed Git, the first commit failed with "Please tell me who you are", and so did every commit of the agents."""
    for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
        monkeypatch.setenv(name, str(tmp_path / "nothing"))
    project = tmp_path / "first"
    project.mkdir()
    run_git(project, "init", "-q", "-b", "main")
    assert "asha/first is on GitHub now" in repository.set_name(project, "first")
    assert read_git(project, "log", "--format=%an <%ae>").strip() == "asha <asha@users.noreply.github.com>"
    run_git(project, "config", "user.email", "own@example.com")
    repository.introduce_to_git(project)
    assert read_git(project, "config", "user.email").strip() == "own@example.com", "what the person chose stays"
