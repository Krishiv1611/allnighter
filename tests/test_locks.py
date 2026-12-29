"""One member at a time: two laptops, one Git repository between them, and no luck involved."""
import json
import threading
import time
from contextlib import closing

import pytest

from allnighter import locks
from allnighter.board import claim, open_board, put, read_board, read_rows, release
from allnighter.hackathon import take_next
from allnighter.locks import find_holder, hold, notice_locks, set_free, take
from allnighter.team_sync import fetch_everything, read_team, save_for_team
from tests.helpers import run_hook
from tests.test_team import api, both_in_team, no_background  # noqa: F401 (fixtures)


@pytest.fixture(autouse=True)
def no_program_in_the_background(monkeypatch):
    """It would ask the real GitHub about these made-up projects."""
    monkeypatch.setattr("allnighter.team_sync.start_saving", lambda project, now=False: None)


def sync(*laptops):
    for project in laptops:
        assert save_for_team(project)
    for project in laptops:
        fetch_everything(project)


def ask(project, name="rank", agent="claude", **options):
    person = read_team(project)["me"]
    return take(project, read_team(project), name, f"{person}/{agent}", **options)


def test_two_laptops_that_ask_in_the_same_second_get_it_once(both_in_team):
    krish, asha = both_in_team
    start, got = threading.Barrier(2), {}

    def race(project):
        start.wait()
        got[project.name] = ask(project)

    for _ in range(3):
        runs = [threading.Thread(target=race, args=[project]) for project in both_in_team]
        [run.start() for run in runs], [run.join() for run in runs]
        assert got["krish"] == got["asha"] in ("krish/claude", "asha/claude"), "both must name the same holder"
        winner = krish if got["krish"] == "krish/claude" else asha
        release(winner, got["krish"])
        sync(krish, asha)


def test_the_board_does_not_have_to_arrive_first(both_in_team):
    krish, asha = both_in_team
    assert ask(krish) == "krish/claude"  # and krish's laptop sends nothing else
    assert ask(asha) == "krish/claude"
    assert ask(asha, "video") == "asha/claude", "another step is free"
    assert ask(krish, agent="codex") == "krish/claude", "the same on one laptop"


def test_whoever_finishes_frees_it_together_with_the_result(both_in_team):
    krish, asha = both_in_team
    ask(krish)
    put(krish, "ranking", {"rank": 1})
    release(krish, "krish/claude")
    assert ask(asha) == "krish/claude", "nobody has told GitHub yet"
    save_for_team(krish)
    assert ask(asha) == "asha/claude" and read_board(asha)["ranking"] == {"rank": 1}, "a free step always comes with its result"
    save_for_team(krish)  # an old laptop has nothing more to say about it
    assert ask(krish) == "asha/claude"


@pytest.mark.parametrize("minutes_off", [-10, 10])
def test_clocks_that_differ_give_nobody_a_lock_that_is_taken(both_in_team, monkeypatch, minutes_off):
    krish, asha = both_in_team
    ask(asha)
    release(asha, "asha/claude")
    sync(krish, asha)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + minutes_off * 60)
    assert ask(krish) == "krish/claude"
    save_for_team(krish)
    monkeypatch.setattr(time, "time", real)
    assert ask(asha) == "krish/claude"


def test_a_laptop_that_was_closed_blocks_nobody_for_long(both_in_team, monkeypatch):
    krish, asha = both_in_team
    ask(krish)
    fetch_everything(asha)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + locks.WORK_LASTS - 60)
    assert ask(asha) == "krish/claude"
    monkeypatch.setattr(time, "time", lambda: real() + locks.WORK_LASTS + 60)
    assert ask(asha) == "asha/claude"
    save_for_team(asha)
    fetch_everything(krish)  # its owner opens the laptop again
    assert locks.is_lost(krish, "rank")
    save_for_team(krish)
    assert notice_locks(krish)["rank"]["holder"] == "asha/claude", "waking up takes nothing back"


def test_a_long_step_stays_ours_with_signs_of_life(both_in_team, monkeypatch):
    krish, asha = both_in_team
    ask(krish)
    real = time.time
    for minutes in (30, 60):
        monkeypatch.setattr(time, "time", lambda: real() + minutes * 60)
        locks.put(krish, "claim/rank", "krish/claude")  # what the hook and the loop do
        save_for_team(krish)
        assert ask(asha) == "krish/claude"


def test_without_github_nobody_starts_what_only_one_may_do(both_in_team, monkeypatch):
    krish, _ = both_in_team

    def fail(*_, **__):
        raise ValueError("could not resolve host")

    monkeypatch.setattr(locks, "fetch_team", fail)
    with pytest.raises(ValueError, match="Only one member at a time"):
        ask(krish, "video")
    assert ask(krish, "a1b2c3") == "krish/claude", "a task can go on"
    assert ask(krish, "video", anyway=True) == "krish/claude", "a person can insist"


def test_a_teammate_with_an_older_version_is_respected(both_in_team):
    krish, asha = both_in_team
    claim(asha, "claim/hunt", "asha/claude", 60)  # it only writes on the board
    sync(krish, asha)
    assert ask(krish, "hunt") == "asha/claude"


def test_hold_lets_only_one_person_rank(both_in_team):
    krish, asha = both_in_team
    with hold(krish, "rank"):
        with hold(krish, "rank"):
            pass  # the step of our own agent runs the same command
        assert find_holder(read_rows(krish), "rank") == "krish/allnighter"
        with pytest.raises(ValueError, match="krish is doing this right now"):
            with hold(asha, "rank"):
                pass
    save_for_team(krish)
    with hold(asha, "rank"):
        pass


def test_teammates_see_at_once_what_python_does_itself(both_in_team, monkeypatch):
    saves = []
    monkeypatch.setattr("allnighter.team_sync.start_saving", lambda project, now=False: saves.append(now))
    with hold(both_in_team[0], "council"):
        assert saves == [True]


def test_a_step_that_a_teammate_has_just_finished_is_not_done_twice(both_in_team):
    from tests.test_hackathon import BRIEF
    from allnighter.hackathon import save, skip_step

    krish, asha = both_in_team
    save(krish, "brief", BRIEF)
    skip_step(krish, "adopt")
    sync(krish, asha)
    assert take_next(krish, "krish", "claude")[0] == "hunt"
    assert take_next(asha, "asha", "claude")[0] == "research", "it doesn't need the rivals"
    put(krish, "hunt", {"learned": "x"})
    release(krish, "krish/claude")
    save_for_team(krish)
    release(asha, "asha/claude")
    assert take_next(asha, "asha", "codex")[0] == "research", "her board didn't know that the hunt is over, but the lock did"


def test_a_ranking_that_takes_very_long_keeps_its_lock(both_in_team, monkeypatch):
    krish, asha = both_in_team
    monkeypatch.setattr(locks, "RENEW_AFTER", 0.1)
    with hold(krish, "rank"):
        before = read_rows(krish)["claim/rank"]["time"]
        give_up = time.time() + 10
        while read_rows(krish)["claim/rank"]["time"] == before and time.time() < give_up:
            time.sleep(0.05)
        assert read_rows(krish)["claim/rank"]["time"] > before
    time.sleep(0.3)
    assert not find_holder(read_rows(krish), "rank"), "and nothing takes it back afterwards"


def test_a_ranking_does_not_take_its_lock_back_from_a_teammate(both_in_team, monkeypatch):
    """The laptop slept, asha took over, and after waking up both believed that they were the only one."""
    krish, asha = both_in_team
    monkeypatch.setattr(locks, "RENEW_AFTER", 0.2)
    with hold(krish, "rank"):
        with closing(open_board(krish)) as connection:  # what arrives when asha has taken it
            connection.execute("UPDATE board SET value = ?, person = 'asha', time = ? WHERE key = 'claim/rank'", (json.dumps("asha/claude"), time.time()))
            connection.commit()
        time.sleep(0.6)
        assert find_holder(read_rows(krish), "rank") == "asha/claude"
    assert find_holder(read_rows(krish), "rank") == "asha/claude"


def send_command(project, session, command):
    run_hook(project, "claude", "PostToolUse", {"session_id": session, "tool_name": "Bash", "tool_input": {"command": command}, "tool_response": {}})


def test_an_agent_that_waits_for_its_person_does_not_block_the_search_for_rivals(both_in_team):
    """It took the step, said what it would do, and asked for a yes. Nobody could look for rivals for 45 minutes."""
    krish, asha = both_in_team
    for name in ("hunt", "video", "task-1"):
        assert ask(krish, name) == "krish/claude"
    send_command(krish, "s1", '& "C:\\Apps\\allnighter.exe" next claude')
    send_command(krish, "s2", "git status")
    run_hook(krish, "claude", "Stop", {"session_id": "s2", "last_assistant_message": "Nothing changed."})
    save_for_team(krish)
    assert ask(asha, "hunt") == "krish/claude", "another window with the same agent says nothing about the step"

    run_hook(krish, "claude", "Stop", {"session_id": "s1", "last_assistant_message": "Shall I start?"})
    save_for_team(krish)
    assert ask(asha, "hunt") == "asha/claude"
    assert ask(asha, "video") == ask(asha, "task-1") == "krish/claude", "what it began there would be lost"
    with pytest.raises(ValueError, match="asha is doing this right now"):
        with hold(krish, "hunt"):  # the person says yes after all
            pass


def test_a_person_can_free_what_a_teammates_agent_holds(both_in_team):
    krish, asha = both_in_team
    assert ask(krish, "video") == "krish/claude"
    sync(krish, asha)
    set_free(asha, read_team(asha), "asha", "video")
    save_for_team(asha)
    assert ask(asha, "video") == "asha/claude", "its lock on GitHub has to go too"
    release(asha, "asha/claude")
    sync(asha, krish)
    assert find_holder(read_rows(krish), "video") == ""
    assert ask(krish, "video", "codex") == "krish/codex", "it is free for everybody, not only for the one who pressed"


def test_a_laptop_that_slept_does_not_free_what_a_teammate_does_now(both_in_team, monkeypatch):
    """It gave back the lock that it had an hour ago, and then a third agent could begin the same step."""
    krish, asha = both_in_team
    ask(krish)
    fetch_everything(asha)
    now = time.time
    monkeypatch.setattr(time, "time", lambda: now() + 61 * 60)
    assert ask(asha) == "asha/claude"
    sync(asha)
    fetch_everything(krish)
    put(krish, "note/9", {"text": "awake again", "time": 1})
    assert save_for_team(krish)
    fetch_everything(asha)
    assert locks.read_locks(asha)["rank"]["holder"] == "asha/claude"


def test_a_lock_that_did_not_reach_github_is_sent_again(both_in_team, monkeypatch):
    """The internet broke between the board and the lock. We believed that the step was free, and nobody else could take it for 45 minutes."""
    krish, asha = both_in_team
    ask(krish)
    release(krish, "krish/claude")
    real = locks.git

    def break_off(project, *arguments, **options):
        if "push" in arguments and any("allnighter-locks" in word for word in arguments):
            raise ValueError("fatal: unable to access: Could not resolve host: github.com")
        return real(project, *arguments, **options)

    monkeypatch.setattr(locks, "git", break_off)
    assert not save_for_team(krish)
    monkeypatch.setattr(locks, "git", real)
    assert save_for_team(krish)
    assert ask(asha) == "asha/claude"
