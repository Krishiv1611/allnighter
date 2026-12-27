import json

import pytest

from allnighter import room_commands
from allnighter.cli import main
from allnighter.room_commands import clean_name, prepare_room
from allnighter.room_client import read_room_settings, save_room_settings


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    main(["on", "--test", "pytest"])
    return tmp_path


def test_a_new_room_makes_you_the_host(project):
    code = prepare_room(project, "Aman", 8766)
    settings = read_room_settings(project)
    assert len(code) == 9
    assert settings["name"] == "Aman"
    assert settings["address"] == "http://127.0.0.1:8766"


def test_opening_the_room_again_keeps_the_people_but_changes_the_code(project):
    first_code = prepare_room(project, "Aman", 8766)
    key = read_room_settings(project)["key"]
    second_code = prepare_room(project, "Aman", 9000)

    assert second_code != first_code
    assert read_room_settings(project) == {"address": "http://127.0.0.1:9000", "key": key, "name": "Aman"}


def test_hosting_does_not_replace_a_room_you_joined(project):
    save_room_settings(project, "http://192.168.1.5:8766", "key", "Riya")
    with pytest.raises(ValueError, match="allnighter room leave"):
        prepare_room(project, "Riya", 8766)


@pytest.mark.parametrize("name, expected", [("Aman Kumar", "Aman Kumar"), ("a<b>@c", "abc"), ("???", "Guest")])
def test_names_are_made_safe(name, expected):
    assert clean_name(name) == expected


def test_room_commands_explain_when_you_are_not_in_a_room(project, capsys):
    assert main(["room", "list"]) == 1
    assert "You aren't in a room" in capsys.readouterr().out


def test_sharing_asks_first_and_no_means_no(project, capsys, monkeypatch):
    prepare_room(project, "Aman", 9)
    monkeypatch.setattr("builtins.input", lambda question: "n")
    shared = []
    monkeypatch.setattr(room_commands, "share_handoff", shared.append)
    from allnighter.storage import save_event
    save_event(project, {"agent": "claude", "session_id": "s", "kind": "prompt", "text": "Add login",
                         "output": "", "passed": None, "code_version": ""})

    assert main(["room", "share"]) == 0

    output = capsys.readouterr().out
    assert "Add login" in output  # you see exactly what would be sent
    assert "Nothing was shared" in output
    assert shared == []


def test_leaving_the_room(project, capsys):
    prepare_room(project, "Aman", 8766)
    assert main(["room", "leave"]) == 0
    assert not (project / ".allnighter" / "room.json").exists()
