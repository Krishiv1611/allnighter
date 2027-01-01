"""One evening the disk was full, the internet slow, Antigravity said "not logged in", and the person found out by accident."""
import json
import sys
import time

import pytest

from allnighter import autopilot, people, trouble
from allnighter.agents import AGENTS
from allnighter.board import get, put, read_board
from allnighter.settings import read_settings, write_file
from allnighter.storage import read_actions, save_event
from allnighter.agents import make_event
from allnighter.tasks import RUN_PROMPT, TALK_PROMPT
from tests.test_hackathon import prepare, project  # noqa: F401

NAMES = {"claude": "Claude Code", "antigravity": "Antigravity"}
SIGNED_OUT = """Error: authentication required. Run 'agy.EXE login' or 'agy.EXE' to log in, then retry.
error: authentication failed or timed out
{"conversation_id":"","status":"ERROR","response":"","error":"authentication failed or timed out","duration_seconds":14.8,"num_turns":0}"""
NO_EFFORT = """error: invalid model selection (--model "gemini-helium" --effort "xhigh"): --effort is not supported for model "gemini-helium"
{"conversation_id":"","status":"ERROR","response":"","error":"invalid model selection (--model \\"gemini-helium\\" --effort \\"xhigh\\")","num_turns":0}"""


@pytest.mark.parametrize("output, online, kind", [
    (SIGNED_OUT, True, "sign_in"), (SIGNED_OUT, False, "network"), (NO_EFFORT, True, "model"),
    ("You've hit your 5-hour limit · resets 6:30pm (Asia/Kolkata)", True, "limit"), ("write failed: No space left on device", True, "disk"),
    ('Post "https://oauth2.googleapis.com/token": net/http: TLS handshake timeout', True, "network"), ("Traceback: KeyError 'name'", True, ""),
])
def test_why_an_agent_ended(monkeypatch, output, online, kind):
    monkeypatch.setattr(trouble, "has_internet", lambda: online)
    assert trouble.find_trouble(output) == kind
    assert bool(trouble.say_trouble(kind, "Antigravity")) == bool(kind)


def test_a_person_is_asked_to_sign_in_only_when_it_stays(project, monkeypatch):
    monkeypatch.setattr(trouble, "measure_disk", lambda project: 50)
    for _ in range(trouble.STAYS - 1):
        trouble.note_trouble(project, "antigravity", "sign_in")
        assert trouble.find_blockers(project, NAMES) == [], "a server that was slow for a moment says the same"
    trouble.note_trouble(project, "antigravity", "sign_in")
    [blocker] = trouble.find_blockers(project, NAMES)
    assert blocker["text"] == "Sign in to Antigravity again" and blocker["agent"] == "antigravity" and blocker["urgent"]
    assert trouble.find_blockers(project, {"claude": "Claude Code"}) == [], "it is turned off here, so nobody needs it"
    trouble.note_trouble(project, "antigravity", "")
    assert trouble.find_blockers(project, NAMES) == [] and trouble.read_troubles(project) == {}


def test_a_full_disk_is_said_at_once_and_nothing_new_begins(project, monkeypatch, capsys):
    monkeypatch.setattr(trouble, "measure_disk", lambda project: 0.1)
    [blocker] = trouble.find_blockers(project, NAMES)
    assert "only 0.1 GB are free" in blocker["text"] and "wait" in blocker["more"]
    monkeypatch.setattr(autopilot, "measure_disk", lambda project: 0.1)
    monkeypatch.setattr(autopilot, "run_agent", lambda *_: pytest.fail("no agent may start"))
    prepare(project)
    assert "Make room" in autopilot.run(project, ["claude"], "asha", 1, 1, 10 ** 6)


def test_a_full_disk_leaves_no_empty_files(tmp_path, monkeypatch):
    from pathlib import Path

    def is_full(self, *_, **__):
        self.touch()
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Path, "write_text", is_full)
    with pytest.raises(OSError):
        write_file(tmp_path / "settings.json", "{}")
    assert list(tmp_path.iterdir()) == []


# ---------- One session ----------

def make_agent(tmp_path, monkeypatch, code):
    """A small program instead of Antigravity."""
    path = tmp_path / "agent.py"
    path.write_text(code, encoding="utf-8")
    monkeypatch.setattr(autopilot, "make_command", lambda agent, prompt, step, *_, **__: ([sys.executable, str(path), "--model", "best", "--effort", "xhigh"], ""))


def test_an_effort_that_is_refused_is_left_out_and_the_work_goes_on(project, tmp_path, monkeypatch, capsys):
    make_agent(tmp_path, monkeypatch, f"""import sys
if "--effort" in sys.argv:
    print('''{NO_EFFORT}''')
    sys.exit(1)
assert sys.argv[1:] == ["--model", "best"]
print('{{"response": "Done", "usage": {{"input_tokens": 5}}}}')""")
    result = autopilot.run_prompt(project, "antigravity", "", "build", lambda: False)
    assert not result["failed"] and result["answer"] == "Done" and "usual one" in capsys.readouterr().out
    assert trouble.read_troubles(project) == {}


def test_a_person_reads_a_sentence_and_no_json(project, tmp_path, monkeypatch):
    monkeypatch.setattr(trouble, "has_internet", lambda: True)
    make_agent(tmp_path, monkeypatch, f"print('''{SIGNED_OUT}'''); raise SystemExit(1)")
    result = autopilot.run_prompt(project, "antigravity", "", "build", lambda: False)
    assert result["answer"] == "Antigravity says that nobody is signed in." and not result["out_of_usage"]
    assert trouble.read_troubles(project)["antigravity"]["tries"] == 1
    assert autopilot.find_reason('{"status": "ERROR", "response": "", "error": "the model is asleep"}') == "the model is asleep"


def test_a_command_in_the_background_that_never_ends_is_noticed_sooner(tmp_path):
    path = tmp_path / "output"
    path.write_bytes(b"something")
    with open(path, "rb") as reader:
        reader.read()
        assert autopilot.find_patience("antigravity", reader) == autopilot.SILENT
        path.write_bytes(b"something\nroot agent idle; waiting for 1 background task(s) to finish\n")
        reader.read()
        place = reader.tell()
        assert autopilot.find_patience("antigravity", reader) == autopilot.ONLY_WAITS < autopilot.SILENT
        assert reader.tell() == place, "otherwise the same lines would be read twice"


def test_the_page_says_what_antigravity_does_right_now(project, capsys):
    """It prints nothing before its end, so people thought that it was stuck."""
    _, start = read_actions(project, "antigravity")
    for session, prompt in (("run", RUN_PROMPT), ("chat", TALK_PROMPT)):
        save_event(project, make_event("antigravity", session, "prompt", prompt))
        save_event(project, make_event("antigravity", session, "command", f"pytest -q {session}"))
    last = autopilot.show_actions(project, "antigravity", start)
    assert capsys.readouterr().out == "  > pytest -q run\n"
    assert autopilot.show_actions(project, "antigravity", last) == last and capsys.readouterr().out == ""


# ---------- Which agents work here ----------

def test_agents_are_turned_on_and_off_in_a_team_too(project, monkeypatch):
    from allnighter import hack_commands

    monkeypatch.setattr(hack_commands, "list_installed_agents", lambda: ["claude", "antigravity"])
    assert "Antigravity works here" in people.use_agents(project, ["antigravity"])
    assert hack_commands.list_agents(project) == ["antigravity"]
    with pytest.raises(ValueError, match="At least one"):
        people.use_agent(project, "antigravity", False)
    people.use_agent(project, "claude", True)
    assert read_settings(project)["agents"] == [] and hack_commands.list_agents(project) == ["claude", "antigravity"], "all of them is the usual state, so a new one works too"
    with pytest.raises(ValueError, match="Not installed"):
        people.use_agents(project, ["codex"])


def test_autopilot_hears_that_an_agent_was_turned_on(project, monkeypatch):
    prepare(project)
    used = []
    monkeypatch.setattr(autopilot, "list_agents", lambda project: ["claude"])
    monkeypatch.setattr(autopilot, "read_settings", lambda project: {**read_settings(project), "autopilot": {"on": True}})
    monkeypatch.setattr(autopilot, "pick_agent", lambda project, agents, *_: used.append(list(agents)))
    monkeypatch.setattr(autopilot, "pause", lambda *_: None)
    night = autopilot.SimpleNamespace(
        builders=["antigravity"], person="asha", rounds=5, give_up=time.time() + 3600, hours=1, max_tokens=10 ** 9, used=0, number=0, crashes=0, waiting_for="", last_step="", same_check=0,
        resting={"claude": 0}, failures={}, rounds_done={}, tries={}, idle={}, skip=set(), left_out=set(), goal=0, again=False, quick={}, working="", watched=0, before=0, auto=True, mine=False)
    autopilot.do_round(project, night)
    assert night.builders == ["claude"] and used == [["claude"]]
