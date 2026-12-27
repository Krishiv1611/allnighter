"""Evidence, checks, the story of the video and the automatic loop."""
import json
import re
import shutil
import subprocess
import sys

import pytest

from allnighter import autopilot, checks, evidence, video
from allnighter.board import claim, get, list_values, put, read_board
from allnighter.browser import make_address
from allnighter.cli import main
from allnighter.hackathon import choose_idea, save, take_next
from allnighter.look import look_folder, pick_directions, start_look
from allnighter.music import play, read_chord
from allnighter.settings import set_role
from allnighter.proof import is_test_command, result_is_clear
from allnighter.settings import find_test_commands
from tests.test_hackathon import BRIEF, IDEA, TASK, prepare, project  # noqa: F401 (a fixture)

SECOND = 1 / 3600  # in hours


# ---------- Evidence ----------

@pytest.mark.parametrize("pull, verified, words", [
    ({"merged": True, "merged_by": {"login": "maintainer"}}, True, "maintainer merged krish's"),
    ({"merged": True, "merged_by": {"login": "krish"}}, True, "its own author"),
    ({"merged": False, "merged_by": None}, False, "open, not merged"),
])
def test_a_pull_request_counts_only_when_merged(project, monkeypatch, pull, verified, words):
    monkeypatch.setattr(evidence, "ask", lambda *_: {"user": {"login": "krish"}, "state": "open", "merged_at": "2026-01-01T00:00:00Z", **pull})
    _, result, how = evidence.add(project, "merged", "https://github.com/a/b/pull/7")
    assert result is verified and words in how


def test_a_file_is_only_proof_that_it_exists(project):
    assert evidence.check_proof(project, "app.py")[0] is True
    assert "not what it says" in evidence.check_proof(project, "app.py")[1]
    assert evidence.check_proof(project, "missing.md")[0] is False


@pytest.mark.parametrize("code, every, verified, words", [
    ("import time; time.sleep(60)", 0, True, "without stopping"),
    ("import sys; sys.exit(3)", 0, False, "exit code 3"),
    ("pass", 0.1, True, "runs passed"),
    ("import sys; sys.exit(1)", 0.1, False, "0 of"),
])
def test_a_long_run_records_what_really_happened(project, code, every, verified, words):
    evidence_id, how = evidence.run_long(project, "runs", [sys.executable, "-c", code], 1.5 * SECOND, every)
    saved = get(project, f"evidence/{evidence_id}")
    assert saved["verified"] is verified and words in how, how


def test_a_run_that_was_stopped_early_is_not_proof(project, monkeypatch):
    def press_ctrl_c(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(evidence.time, "sleep", press_ctrl_c)
    with pytest.raises(KeyboardInterrupt):
        evidence.run_long(project, "runs", [sys.executable, "-c", "import time; time.sleep(60)"], 1)
    assert [item["verified"] for item in list_values(read_board(project), "evidence").values()] == [False]


def test_the_command_after_two_dashes_is_run(project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    assert main(["evidence", "run", "works", "--hours", str(SECOND), "--every", "0.1", "--", sys.executable, "-c", "pass"]) == 0
    assert "runs passed" in capsys.readouterr().out


# ---------- Tests in every part of a project ----------

def test_tests_in_subfolders_and_other_tools_are_found(tmp_path):
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "package.json").write_text('{"scripts": {"test": "vitest"}, "devDependencies": {"vitest": "1"}}')
    (tmp_path / "backend" / "tests").mkdir(parents=True)
    (tmp_path / "backend" / "tests" / "test_a.py").write_text("")
    commands = find_test_commands(tmp_path)
    for command in ("cd frontend && npm test", "pnpm --filter web test", "npx vitest run", "yarn run test", "npm --prefix frontend test", "cd backend && pytest -q"):
        assert is_test_command(command, commands) and result_is_clear(command, commands), command
    for command in ("npx vitest list", "npm run build", "pnpm install", "npx vitest --help"):
        assert not is_test_command(command, commands), command


# ---------- Checks ----------

def test_checks_find_broken_tests_and_leaked_keys(project):
    (project / "tests").mkdir()
    (project / "tests" / "test_app.py").write_text("def test_app():\n    assert 1 == 2\n")
    (project / "config.py").write_text("KEY = 'sk-abcdefghijklmnopqrstuvwxyz'\n")
    result = checks.run_checks(project)
    text = checks.describe_checks(result)
    assert "assert 1 == 2" in text and "config.py contains a secret" in text and "Missing: license" in text
    assert "sk-abc" not in text
    assert sum("pytest" in problem for problem in result["problems"]) == 1  # the tests folder isn't its own project


def test_build_and_test_use_the_projects_package_manager(project):
    (project / "web").mkdir()
    (project / "pnpm-lock.yaml").write_text("")
    (project / "web" / "package.json").write_text('{"scripts": {"build": "x", "test": "y"}}')
    (project / "package.json").write_text('{"scripts": {"test": "echo \\"Error: no test specified\\" && exit 1"}}')
    assert checks.find_commands(project) == [(project / "web", ["pnpm", "run", "build"]), (project / "web", ["pnpm", "run", "test"])]


@pytest.mark.parametrize("place, expected", [
    ("/", "https://us.github.io/app"), ("/help", "https://us.github.io/app/help"), ("https://x.example/a", "https://x.example/a"),
])
def test_a_demo_inside_a_folder_stays_there(place, expected):
    assert make_address("https://us.github.io/app", place) == expected


# ---------- The story ----------

def scene(part, say, show="card", **details):
    return {"part": part, "say": say, "show": show, "headline": "x", **details}


def make_story():
    return [
        scene("hook", "Your daughter is allergic and the menu is silent."),
        scene("demo", "Paste the menu and see at once which dishes to avoid tonight. " * 3, "demo", steps=[{"wait": 1}], covers=["menu check"]),
        scene("limits", "Two allergens today, more next."),
        scene("close", "SafePlate."),
    ]


def find_problems(project, scenes, **story):
    return " ".join(video.check_story(project, {"scenes": scenes, **story}, read_board(project)))


def test_a_good_story_passes(project):
    prepare(project)
    assert find_problems(project, make_story()) == ""


STYLE = [
    (lambda scenes: scenes.pop(1), "Show the real product"),
    (lambda scenes: scenes.pop(2), "exactly one limits scene"),
    (lambda scenes: scenes[1].update(covers=[]), "No scene covers: Menu check"),
    (lambda scenes: scenes[0].update(say="word " * 30), "hook of at most 22 words"),
]


@pytest.mark.parametrize("change, words", STYLE)
def test_weak_storytelling_needs_a_reason(project, change, words):
    prepare(project)
    scenes = make_story()
    change(scenes)
    assert words in find_problems(project, scenes)
    assert find_problems(project, scenes, on_purpose="a silent film") == ""


@pytest.mark.parametrize("change, words", [
    (lambda scenes: scenes[1].update(say="word " * 600), "are allowed"),
    (lambda scenes: scenes.insert(2, scene("feature", "It ran.", number="6 h", evidence="nope")), "isn't verified"),
    (lambda scenes: scenes.insert(2, scene("feature", "It ran.", number="6 h")), "shows a result"),
    (lambda scenes: scenes.insert(2, scene("evidence", "It ran.")), "shows a result"),
    (lambda scenes: scenes.insert(2, scene("feature", "See.", "image", file="missing.png")), "there is no file missing.png"),
    (lambda scenes: scenes[1].pop("steps"), 'needs "steps"'),
])
def test_no_reason_excuses_a_false_claim(project, change, words):
    prepare(project)
    scenes = make_story()
    change(scenes)
    assert words in find_problems(project, scenes, on_purpose="because")


def test_captions_follow_sentences_and_keep_punctuation():
    words = [(0, 1, "Skip"), (1, 2, "it"), (2, 3, "Eat"), (3, 4, "fish"), (4, 5, "or"), (5, 6, "rice"), (6, 7, "today"), (7, 8, "ok")]
    captions = video.make_captions(video.add_punctuation(words, "Skip it. Eat fish, or rice today ok!"))
    assert [" ".join(word for _, word in caption["words"]) for caption in captions] == ["Skip it.", "Eat fish, or rice today", "ok!"]
    assert (captions[0]["start"], captions[0]["end"]) == (0, 2) and captions[-1]["end"] == pytest.approx(8.2)


# ---------- The look ----------

LOOK = """<!doctype html><link rel="stylesheet" href="design.css"><body style="margin:0;background:var(--accent)"><script>
window.draw = (scene) => {
  if (scene.show === "demo") { document.body.innerHTML = '<img data-product style="width:50vw">'; return; }
  if (scene.show !== "card") throw new Error("unknown kind " + scene.show);
  const text = document.createElement("p");
  text.textContent = scene.headline;
  document.body.append(text);
};
window.frame = (time) => { document.body.style.opacity = Math.min(1, 0.5 + time); };
</script></body>"""


@pytest.fixture
def filmed(project):
    """A project with a page to record, a look of its own and a short story."""
    pytest.importorskip("playwright")
    if shutil.which("ffmpeg") is None:
        pytest.skip("needs ffmpeg")
    prepare(project)
    page = project / "index.html"
    page.write_text('<style>body{background:#f3f8f4;color:#222}button{background:#12663b;color:#fff;border-radius:7px;padding:20px 60px}</style>'
                    '<label>Menu <input></label><button onclick="document.body.append(\'Avoid it\')">Check</button>')
    save(project, "demo", {"url": page.as_uri(), "steps": [{"wait": 0}]})
    scenes = make_story()
    scenes[1].update(say="Paste the menu, and see what to avoid.", steps=[{"type": "Pad thai", "into": "Menu"}, {"click": "Check"}, {"see": "Avoid it"}])
    scenes[2]["say"] = "More next."
    return project, {"scenes": scenes}


def test_the_look_takes_the_projects_own_design(filmed):
    project, _ = filmed
    text = start_look(project, different=False)
    design = (look_folder(project) / "design.css").read_text()
    assert "--accent: #12663b" in design and "--background: #f3f8f4" in design and "--radius: 7px" in design
    assert "feel like a part of the product" in text
    (look_folder(project) / "index.html").write_text("mine")
    start_look(project, different=True)
    assert (look_folder(project) / "index.html").read_text() == "mine"  # an agent's design is never replaced


def test_different_directions_have_nothing_in_common():
    directions = pick_directions()
    for part in ("world", "layout", "motion", "captions"):
        assert len({direction[part] for direction in directions}) == 3


def test_a_whole_video_is_built_with_its_own_look_and_size(filmed):
    project, story = filmed
    start_look(project, different=False)
    (look_folder(project) / "index.html").write_text(LOOK)
    file, seconds = video.make_video(project, {**story, "size": [540, 960], "music": {"tempo": 120}}, silent=True)
    assert file.stat().st_size > 10_000 and 8 < seconds < 40
    shape = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(file)], capture_output=True, text=True)
    assert shape.stdout.strip().strip(",") == "540,960"
    assert "Paste the menu, and see" in (file.parent / "captions.srt").read_text()
    assert get(project, "video")["silent"] is True and "free to use" in get(project, "video")["music"]
    volume = subprocess.run(["ffmpeg", "-i", str(file), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    assert -40 < float(re.search(r"mean_volume: (\S+) dB", volume)[1]) < -10  # there is music, and it isn't too loud


def test_the_preview_finds_text_that_is_cut_off(filmed):
    project, story = filmed
    look_folder(project).mkdir(parents=True)
    (look_folder(project) / "index.html").write_text(LOOK.replace('document.createElement("p")', 'Object.assign(document.createElement("p"), {style: "position:absolute;left:95vw;white-space:nowrap;font-size:90px"})'))
    story["scenes"][0]["headline"] = "a very long headline"
    picture, hints = video.make_preview(project, story)
    assert picture.exists() and hints == ['Scene 1: "a very long headline" is cut off by the edge']


def test_a_mistake_in_the_look_is_explained(filmed):
    project, story = filmed
    with pytest.raises(ValueError, match="allnighter look"):
        video.make_preview(project, story)
    look_folder(project).mkdir(parents=True)
    (look_folder(project) / "index.html").write_text(LOOK)
    story["scenes"][0]["show"] = "hologram"
    with pytest.raises(ValueError, match="unknown kind hologram"):
        video.make_preview(project, story)


# ---------- Music ----------

@pytest.mark.parametrize("music, words", [
    ({"chords": ["H"]}, "isn't a chord"), ({"tempo": 500}, "from 40 to 180"), ({"sounds": ["kazoo"]}, "Unknown sounds: kazoo"),
    ({"file": "song.mp3"}, "There is no music file"), ({"file": "app.py"}, "Say why we may use this music"), ("jazz", "Write the music as"),
])
def test_wrong_music_is_explained(project, music, words):
    (project / "app.py").write_text("x = 1")
    prepare(project)
    assert words in find_problems(project, make_story(), music=music)


def test_two_projects_do_not_sound_the_same(tmp_path):
    first, again, other = [play(tmp_path / f"{number}.wav", {}, seed).read_bytes() for number, seed in enumerate(["SafePlate", "SafePlate", "Orbit"])]
    assert first == again and first != other
    assert len(first) > 32_000


def test_chords_become_notes():
    assert read_chord("C") == [48, 52, 55] and read_chord("F#m7") == [54, 57, 61, 64] and read_chord("Bb") == [58, 62, 65]


# ---------- The automatic loop ----------

@pytest.mark.parametrize("output, expected", [
    ('{"result": "done", "usage": {"input_tokens": 10, "cache_creation_input_tokens": 5, "cache_read_input_tokens": 900, "output_tokens": 2}}', (17, "done")),
    ('{"type":"thread.started"}\n{"type":"item.completed","item":{"type":"agent_message","text":"done"}}\n'
     '{"type":"turn.completed","usage":{"input_tokens":24763,"cached_input_tokens":24448,"output_tokens":122}}', (437, "done")),
    ('{"status": "SUCCESS", "response": "done", "usage": {"input_tokens": 10415, "output_tokens": 657, "cache_read_tokens": 8113}}', (2959, "done")),
    ("no json at all", (0, "")),
])
def test_the_tokens_of_all_three_agents_are_counted(output, expected):
    assert autopilot.read_result(output) == expected


@pytest.fixture
def loop(project, monkeypatch):
    """A project with one task. Set loop["agent"] to what an agent does."""
    prepare(project, TASK)
    calls = {"names": [], "agent": lambda name: {"tokens": 10, "answer": "ok", "out_of_usage": False}}

    def run_agent(_, name):
        calls["names"].append(name)
        return calls["agent"](name)

    monkeypatch.setattr(autopilot, "run_agent", run_agent)
    monkeypatch.setattr(autopilot, "run_checks", lambda project: put(project, "check", {"code_version": "never", "problems": []}) or {"passed": [], "problems": [], "skipped": []})
    calls["run"] = lambda **changes: autopilot.run(project, ["claude", "codex"], "me", **{"rounds": 10, "hours": 1, "max_tokens": 1000, **changes})
    return calls


def test_the_loop_stops_when_nothing_changes(loop):
    assert "changed nothing" in loop["run"]()
    assert loop["names"] == ["claude", "codex"]


def test_the_loop_stops_at_the_token_limit(project, loop):
    loop["agent"] = lambda name: put(project, "note/x", name) or {"tokens": 600, "answer": "ok", "out_of_usage": False}
    assert "token limit" in loop["run"]()
    assert get(project, "usage/me/claude") == 600


def test_an_agent_that_reached_its_limit_rests(project, loop):
    loop["agent"] = lambda name: {"tokens": 0, "answer": "usage limit", "out_of_usage": True} if name == "claude" else (
        put(project, "note/x", len(loop["names"])) or {"tokens": 1, "answer": "ok", "out_of_usage": False})
    loop["run"](rounds=4)
    assert loop["names"] == ["claude", "codex", "codex", "codex"]


def test_a_step_is_free_again_when_its_agent_ends(project, loop):
    claim(project, "claim/other", "krish/codex", 60)
    loop["agent"] = lambda name: take_next(project, "me", name) and {"tokens": 1, "answer": "ok", "out_of_usage": False}
    loop["run"](rounds=1)
    claims = {key: value for key, value in read_board(project).items() if key.startswith("claim/")}
    assert len(claims) == 2 and claims.pop("claim/other") == "krish/codex" and set(claims.values()) == {""}
    assert take_next(project, "krish", "codex")[1]["title"] == TASK["title"]


def test_an_agent_that_may_not_edit_gets_no_steps(project, loop):
    set_role(project, "claude", "reviewer")
    loop["run"]()
    assert set(loop["names"]) == {"codex"}
    set_role(project, "codex", "reviewer")
    with pytest.raises(ValueError, match="none of these agents may edit"):
        loop["run"]()


def test_an_agent_reads_the_hackathon_once_its_page_is_saved(project, monkeypatch):
    calls = []
    monkeypatch.setattr(autopilot, "run_agent", lambda project, agent: calls.append(agent) or save(project, "brief", BRIEF) and {"tokens": 1, "answer": "ok", "out_of_usage": False})
    assert "Give me the hackathon's page" in autopilot.run(project, ["claude"], "me", 1, 1, 1000) and calls == []
    (project / ".allnighter" / "sources").mkdir()
    (project / ".allnighter" / "sources" / "page.txt").write_text("rules")
    autopilot.run(project, ["claude"], "me", 1, 1, 1000)
    assert calls == ["claude"]


def test_a_person_chooses_the_idea(project, monkeypatch):
    save(project, "brief", BRIEF)
    put(project, "rivals", [])
    save(project, "winners", {"projects": ["a"], "lessons": ["b"]})
    save(project, "ideas", [IDEA, {**IDEA, "name": "Other"}])
    monkeypatch.setattr(autopilot, "run_agent", lambda *_: pytest.fail("no agent may choose the idea"))
    assert "your decision" in autopilot.run(project, ["claude"], "me", 5, 1, 1000)
    assert "idea" not in read_board(project)
    choose_idea(project, "other", "Asha")
    assert get(project, "idea")["name"] == "Other" and get(project, "idea")["approved_by"] == "Asha"
