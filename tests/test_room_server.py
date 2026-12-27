import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from allnighter.room_server import CODE_LIFETIME, MAX_WRONG_CODES, create_room, create_room_app

HANDOFF = {"goal": "Add login", "text": "GOAL\n  Add login", "agent": "claude", "branch": "login", "code_version": "abc"}


class Person:
    """One computer talking to the room."""

    def __init__(self, client, key=""):
        self.client = client
        self.headers = {"Authorization": f"Bearer {key}"}

    def get(self, path):
        return self.client.get(path, headers=self.headers)

    def post(self, path, data=None):
        return self.client.post(path, json=data or {}, headers=self.headers)


@pytest.fixture
def room(tmp_path):
    database = tmp_path / "room.db"
    code, host_key = create_room(database, "Aman")
    client = TestClient(create_room_app(database))
    return {"database": database, "code": code, "client": client, "host": Person(client, host_key)}


def ask_to_join(room, name="Riya", code=None):
    return room["client"].post("/join", json={"code": code or room["code"], "name": name})


def add_friend(room, name="Riya"):
    answer = ask_to_join(room, name).json()
    room["host"].post("/approve", {"number": answer["number"]})
    return Person(room["client"], answer["key"])


def test_a_code_is_easy_to_type(room):
    first, second = room["code"].split("-")
    assert len(first) == len(second) == 4
    assert not set("01OIL") & set(room["code"])  # letters and numbers that look alike


def test_a_friend_must_wait_for_the_host(room):
    answer = ask_to_join(room).json()
    friend = Person(room["client"], answer["key"])

    assert len(answer["number"]) == 4
    assert friend.get("/me").json()["status"] == "waiting"
    assert friend.get("/room").status_code == 403

    assert room["host"].post("/approve", {"number": answer["number"]}).json()["name"] == "Riya"
    assert friend.get("/me").json()["status"] == "approved"
    assert friend.get("/room").status_code == 200


def test_the_code_works_in_small_letters_and_without_the_dash(room):
    assert ask_to_join(room, code=room["code"].lower().replace("-", "")).status_code == 200


def test_a_wrong_code_is_refused(room):
    assert ask_to_join(room, code="AAAA-AAAA").status_code == 403


def test_too_many_wrong_codes_lock_the_door(room):
    for _ in range(MAX_WRONG_CODES):
        ask_to_join(room, code="AAAA-AAAA")
    assert ask_to_join(room).status_code == 429  # even the right code must now wait


def test_an_old_code_is_refused(room, monkeypatch):
    tomorrow = time.time() + CODE_LIFETIME + 1
    monkeypatch.setattr("allnighter.room_server.time.time", lambda: tomorrow)
    assert ask_to_join(room).status_code == 403


def test_two_people_cannot_have_the_same_name(room):
    ask_to_join(room, "Riya")
    assert ask_to_join(room, "riya").status_code == 409


def test_only_the_host_can_approve_and_remove(room):
    friend = add_friend(room)
    waiting = ask_to_join(room, "Sam").json()

    assert friend.post("/approve", {"number": waiting["number"]}).status_code == 403
    assert friend.post("/remove", {"name": "Aman"}).status_code == 403


def test_a_removed_friend_loses_access_at_once(room):
    friend = add_friend(room)
    friend.post("/handoffs", HANDOFF)

    assert room["host"].post("/remove", {"name": "Riya"}).status_code == 200

    assert friend.get("/room").status_code == 401
    assert room["host"].get("/room").json()["handoffs"][0]["from"] == "Riya"  # the work stays


def test_the_host_cannot_be_removed(room):
    assert room["host"].post("/remove", {"name": "Aman"}).status_code == 400


def test_a_stranger_sees_nothing(room):
    stranger = Person(room["client"], "wrong-key")
    for path in ["/me", "/room", "/handoffs/1"]:
        assert stranger.get(path).status_code == 401


def test_a_handoff_reaches_the_other_person(room):
    friend = add_friend(room)
    number = friend.post("/handoffs", HANDOFF).json()["id"]

    in_list = room["host"].get("/room").json()["handoffs"][0]
    assert (in_list["from"], in_list["goal"], in_list["branch"]) == ("Riya", "Add login", "login")
    assert "text" not in in_list  # the list stays small

    assert room["host"].get(f"/handoffs/{number}").json()["text"] == HANDOFF["text"]
    assert room["host"].get("/handoffs/999").status_code == 404


def test_everyone_sees_who_is_changing_what(room):
    friend = add_friend(room)
    friend.post("/activity", {"branch": "login", "files": ["app.py"]})

    members = {member["name"]: member for member in room["host"].get("/room").json()["members"]}
    assert members["Riya"]["files"] == ["app.py"]
    assert members["Riya"]["branch"] == "login"
    assert members["Riya"]["active"] is True
    assert members["Aman"]["active"] is False  # hasn't told the room anything yet
    assert members["Aman"]["is_host"] is True


def test_only_the_host_sees_join_requests(room):
    friend = add_friend(room)
    waiting = ask_to_join(room, "Sam").json()

    assert room["host"].get("/room").json()["requests"] == [{"name": "Sam", "number": waiting["number"]}]
    assert friend.get("/room").json()["requests"] == []


def test_very_large_messages_are_refused(room):
    assert room["host"].post("/handoffs", {**HANDOFF, "text": "x" * 60_000}).status_code == 422


def test_access_keys_are_not_stored(room):
    key = ask_to_join(room).json()["key"]
    connection = sqlite3.connect(room["database"])
    stored = str(connection.execute("SELECT * FROM members").fetchall())
    connection.close()
    assert key not in stored
