"""From a working name to the real one, on every laptop."""
import json

import pytest

from allnighter import github, naming, repository, team_sync
from allnighter.board import get, put, read_board
from allnighter.code_version import get_code_version
from allnighter.hackathon import choose_step, find_waiting, read_tasks, save
from allnighter.team_sync import allnighter_file, read_team, write_json
from tests.helpers import run_git
from tests.test_hackathon import TASK, prepare, project  # noqa: F401 (fixture)
from tests.test_locks import sync
from tests.test_repository import folder, hub  # noqa: F401 (fixtures)
from tests.test_team import api, both_in_team, no_background  # noqa: F401 (fixtures)

NAMES = [{"name": name, "why": "short"} for name in ("Safe Plate", "Menu Owl", "First Bite")]


def test_a_repository_without_an_idea_gets_a_real_name_later(folder, hub):
    repository.set_name(folder, "night owls")
    assert get(folder, "working_name") == "night-owls"
    prepare(folder, TASK)
    version = get_code_version(folder)
    assert choose_step(read_board(folder), version) == "name", "as soon as there is a plan"
    put(folder, "rivals", [{"name": "ravi/safe-plate"}])
    with pytest.raises(ValueError, match="at least 3 names that no rival has. These are taken: Safe Plate"):
        save(folder, "names", NAMES)
    put(folder, "rivals", [])
    save(folder, "names", NAMES)
    assert choose_step(read_board(folder), version) == "build"
    assert any("Agree on a name" in item["text"] for item in find_waiting(read_board(folder), version))


def test_a_project_that_has_an_idea_keeps_its_name(folder, hub):
    prepare(folder)
    repository.set_name(folder, "safeplate")
    assert get(folder, "working_name") is None


def test_the_name_counts_when_everybody_says_yes(both_in_team, monkeypatch):
    krish, asha = both_in_team
    renamed = []
    monkeypatch.setattr(naming, "rename", lambda folder, name: renamed.append((folder.name, name)) or "Renamed.")
    monkeypatch.setattr(naming, "get_own_name", lambda _: "krish/shop")
    for laptop in both_in_team:
        prepare(laptop, TASK)
        put(laptop, f"person/{laptop.name}", {"agents": [], "version": "0.7.0"})
    put(krish, "member/ravi", {"in": True})  # only invited, so nobody waits for ravi
    sync(krish, asha)
    assert "asha must say yes" in naming.vote(krish, "krish", "Safe Plate")
    sync(krish, asha)
    assert "The laptop that owns the repository" in naming.vote(asha, "asha", "safe plate"), "asha can't rename krish's repository"
    assert not renamed and naming.settle(asha, "asha") == ""
    sync(asha, krish)
    assert "The product is called" in naming.settle(krish, "krish") and renamed == [("krish", "Safe-Plate")]
    board = read_board(krish)
    assert board["title"] == "Safe Plate" and board["idea"]["name"] == "SafePlate", "tasks and results belong to the idea's name"
    assert [task["title"] for task in read_tasks(board).values() if "wherever a person reads" in task["title"]]
    assert naming.settle(krish, "krish") == "", "only once"


def test_a_repository_that_cannot_be_renamed_stops_nothing(project, monkeypatch):
    def refuse(*_):
        raise ValueError("Only ravi, who owns it, can change its name.")

    prepare(project, TASK)
    monkeypatch.setattr(naming, "rename", refuse)
    monkeypatch.setattr(naming, "get_own_name", lambda _: "ravi/shop")
    assert "keeps its old name: Only ravi" in naming.vote(project, "me", "Menu Owl")
    assert read_board(project)["title"] == "Menu Owl"
    with pytest.raises(ValueError, match="letters or digits"):
        naming.vote(project, "me", "!!!")


@pytest.fixture
def renamed_on_github(both_in_team, monkeypatch):
    """krish gave both repositories other names, and somebody else took the old ones."""
    krish, _ = both_in_team
    repositories = {
        "repositories/1": {"id": 1, "full_name": "krish/safeplate", "private": True}, "repositories/2": {"id": 2, "full_name": "krish/safeplate-allnighter", "private": True},
        "repos/krish/shop": {"id": 7, "full_name": "krish/shop", "private": True}, "repos/krish/shop-allnighter": {"id": 8, "full_name": "krish/shop-allnighter", "private": True},
    }
    monkeypatch.setattr(github, "run_gh", lambda project, *arguments, **_: json.dumps(repositories[arguments[1]]))
    run_git(krish, "remote", "set-url", "origin", "git@github.com:krish/shop.git")
    write_json(allnighter_file(krish, "team.json"), {**read_team(krish), "repository": "krish/shop-allnighter", "id": 2, "project_id": 1})
    return krish


def test_a_teammates_laptop_follows_by_number(renamed_on_github):
    naming.follow_repositories(renamed_on_github)
    team = read_team(renamed_on_github)
    assert (team["repository"], team["url"]) == ("krish/safeplate-allnighter", "https://github.com/krish/safeplate-allnighter.git")
    from allnighter.code_version import run_git as read_git

    assert read_git(renamed_on_github, "remote", "get-url", "origin").strip() == "git@github.com:krish/safeplate.git", "the kind of address stays"


def test_nothing_goes_to_a_stranger_that_took_the_old_name(renamed_on_github, monkeypatch):
    put(renamed_on_github, "idea", {"name": "secret plan"})
    monkeypatch.setattr(team_sync, "read_state", lambda _: {"sent": {}, "last_saved": None, "problem": "", "last_fetched": 0, "tried": 0})
    assert team_sync.save_for_team(renamed_on_github) is False
    assert "is another repository now" in json.dumps(json.loads(allnighter_file(renamed_on_github, "team-state.json").read_text())) if allnighter_file(renamed_on_github, "team-state.json").exists() else True
