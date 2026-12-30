"""Who speaks in the video: the menu of voices, our own recordings, and what the video forgets to say."""
import base64
import json
import shutil
import subprocess
import threading

import pytest
import uvicorn

from allnighter import video, voices, web
from allnighter.board import get, put, read_board
from allnighter.hack_commands import describe_video
from allnighter.hackathon import find_waiting
from allnighter.look import look_folder, start_look
from tests.test_evidence_and_checks import LOOK, filmed, find_problems, make_story  # noqa: F401 (filmed is a fixture)
from tests.test_hackathon import BRIEF, prepare, project  # noqa: F401 (a fixture)
from tests.test_plan_page import open_app, press, wait_for

AVA, NEERJA = "en-US-AvaNeural", "en-IN-NeerjaNeural"


def write_story(project, scenes, **story):
    path = project / ".allnighter" / "video" / "story.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"scenes": scenes, **story}), encoding="utf-8")


def make_sound(folder, spoken=2.0, volume=1.0):
    """A sound with one second of silence before and after it, as a browser would send it."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("needs ffmpeg")
    path = folder / "sound.webm"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=300:duration={spoken}", "-af", f"volume={volume},adelay=1000,apad=pad_dur=1", str(path)], check=True)
    return "data:audio/webm;codecs=opus;base64," + base64.b64encode(path.read_bytes()).decode()


# ---------- The menu ----------

def test_the_menu_has_only_the_female_voices():
    assert len(voices.VOICES) > 100 and voices.VOICE in voices.VOICES
    for name in ("en-US-AndrewNeural", "en-US-GuyNeural", "en-IN-PrabhatNeural", "en-GB-RyanNeural"):
        assert name not in voices.VOICES


def test_a_voice_outside_the_menu_is_refused_and_the_teams_choice_wins(project):
    prepare(project)
    assert "no voice en-US-AndrewNeural" in find_problems(project, make_story(), voice="en-US-AndrewNeural", on_purpose="because")
    app = open_app(project)
    assert "from the menu" in press(app, "voice", expect=400, voice="en-US-AndrewNeural")["detail"]
    press(app, "voice", voice=AVA)
    assert app.get("/api/plan").json()["voice"] == AVA and app.get("/static/voices.json").json()[AVA]["name"] == "Ava"
    assert find_problems(project, make_story(), voice="en-US-AndrewNeural") == ""  # the agent's choice doesn't count any more
    assert "the team chose Ava (United States)" in describe_video(project, read_board(project))
    press(app, "voice", voice="")
    assert AVA in describe_video(project, read_board(project))  # the agent gets the list


def test_two_projects_in_a_row_need_different_voices(project, tmp_path_factory):
    prepare(project)
    voices.remember_voice(project, AVA)
    assert find_problems(project, make_story(), voice=AVA) == ""  # this project may be filmed again
    voices.remember_voice(tmp_path_factory.mktemp("other"), NEERJA)
    assert "same voice, Neerja" in find_problems(project, make_story(), voice=NEERJA)
    assert f"Not {NEERJA}" in describe_video(project, read_board(project))
    put(project, "voice", NEERJA)
    assert find_problems(project, make_story()) == ""  # the team wants it


# ---------- What the video forgets ----------

def test_criteria_and_sponsor_tools_that_nobody_mentions(project):
    prepare(project)
    board = read_board(project)
    board["brief"] = {**board["brief"], "criteria": [{"name": "Innovation"}, {"name": "Technical implementation"}, {"name": "Impact"}], "ai_judges": "yes", "sponsor_tools": ["Azure AI Search", "Gemini API (any model)", "Cosmos DB"]}
    scenes = make_story()
    scenes[0]["say"] = "An innovative menu reader, implemented with Gemini."
    scenes[1].update(headline="Azure Search", covers=["Impact", "Cosmos DB"])  # nobody hears or sees "covers"
    assert video.find_unsaid({"scenes": scenes}, board) == ["Impact (a criterion)", "Cosmos DB (a sponsor's tool)"]
    board["brief"]["ai_judges"] = "unknown"
    assert video.find_unsaid({"scenes": scenes}, board) == ["Cosmos DB (a sponsor's tool)"], "people don't want to hear their own score sheet"
    assert video.find_unsaid({"scenes": scenes, "on_purpose": "a silent film"}, board) == []
    put(project, "video", {"time": 1, "code_version": "x", "unsaid": ["Impact (a criterion)"]})
    assert any("never mentions: Impact" in item["text"] for item in find_waiting(read_board(project), "x"))


# ---------- Our own voice ----------

def test_a_recording_belongs_to_its_words(project, tmp_path_factory):
    prepare(project)
    write_story(project, [{"say": "Two allergens today."}, {"say": "SafePlate."}, {"seconds": 2}])
    app, folder = open_app(project), tmp_path_factory.mktemp("sound")
    first, second = app.get("/api/plan").json()["scenes"]
    press(app, "recording", id=first["id"], sound=make_sound(folder))
    assert app.get(f"/api/file/voice-{first['id']}").content[:4] == b"RIFF"
    assert 1.9 < voices.get_seconds(voices.find_recording(project, "Two  allergens today.")) < 2.3  # without the silence around it
    write_story(project, [{"say": "SafePlate."}, {"say": "Two allergens today."}])  # another order
    assert [bool(scene["recorded"]) for scene in voices.list_scenes(project)] == [False, True]
    write_story(project, [{"say": "Three allergens today."}])
    assert not voices.list_scenes(project)[0]["recorded"]
    assert "other words now" in press(app, "recording", expect=400, id=first["id"], sound="")["detail"]
    write_story(project, [{"say": "Two allergens today."}])
    press(app, "recording", id=first["id"])  # deletes it
    assert app.get(f"/api/file/voice-{first['id']}").status_code == 404


def test_bad_recordings_are_explained_and_keep_the_old_one(project, tmp_path_factory):
    prepare(project)
    write_story(project, [{"say": "SafePlate."}])
    app, folder, mark = open_app(project), tmp_path_factory.mktemp("sound"), voices.get_mark("SafePlate.")
    press(app, "recording", id=mark, sound=make_sound(folder))
    before = voices.get_recording(project, mark).read_bytes()
    assert "no sound that ffmpeg can read" in press(app, "recording", expect=400, id=mark, sound="data:audio/mp3;base64," + base64.b64encode(b"not a sound").decode())["detail"]
    assert "can't hear anything" in press(app, "recording", expect=400, id=mark, sound=make_sound(folder, volume=0))["detail"]
    assert "other words now" in press(app, "recording", expect=400, id="../../settings", sound="x")["detail"]
    assert [path.name for path in voices.get_recording(project, mark).parent.iterdir()] == [f"{mark}.wav"]
    assert voices.get_recording(project, mark).read_bytes() == before


def test_a_story_that_is_half_written_doesnt_break_the_page(project):
    prepare(project)
    write_story(project, ["text", None])
    assert open_app(project).get("/api/plan").json()["scenes"] == []
    (project / ".allnighter" / "video" / "story.json").write_text('{"scenes": [')
    assert open_app(project).get("/api/plan").json()["scenes"] == []


def test_a_video_with_our_own_voice_and_one_scene_by_the_computer(filmed, tmp_path_factory, monkeypatch):
    project, story = filmed
    start_look(project, different=False)
    (look_folder(project) / "index.html").write_text(LOOK)
    write_story(project, story["scenes"])
    sound, asked = make_sound(tmp_path_factory.mktemp("sound"), spoken=1.5), []
    for scene in story["scenes"][:3]:
        voices.save_recording(project, voices.get_mark(scene["say"]), sound)

    def speak_all(jobs, story):
        for job in jobs:
            asked.append((job["scene"]["say"], job["scene"]["voice"]))
            shutil.copy(voices.find_recording(project, story["scenes"][2]["say"]), job["folder"] / "voice.mp3")
            job["words"] = video.guess_words(job["scene"]["say"])

    monkeypatch.setattr(video, "speak_all", speak_all)
    put(project, "voice", AVA)
    file, seconds = video.make_video(project, {**story, "size": [540, 960]})
    assert asked == [("SafePlate.", AVA)] and voices.read_last_voices() == {str(project.resolve()): AVA}
    assert get(project, "video")["voice"] == "your own recordings and Ava (United States)"
    assert "Paste the menu, and see" in (file.parent / "captions.srt").read_text()
    loud = subprocess.run(["ffmpeg", "-t", "1.5", "-i", str(file), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    assert float(loud.split("mean_volume: ")[1].split(" dB")[0]) > -30  # the first scene has our recording
    voices.save_recording(project, voices.get_mark(story["scenes"][0]["say"]), "")
    video.make_video(project, {**story, "size": [540, 960]})
    assert len(asked) == 2 and asked[1][0] == story["scenes"][0]["say"]  # only this scene is made again


@pytest.mark.parametrize("failures, words", [(2, ""), (3, "didn't answer"), ("NoAudioReceived", "can't read these words")])
def test_a_dropped_connection_is_tried_again(tmp_path, monkeypatch, failures, words):
    tries = []

    async def speak_one(*_):
        tries.append(1)
        if failures == "NoAudioReceived":
            raise type("NoAudioReceived", (Exception,), {})
        if len(tries) <= failures:
            raise ConnectionError
        return [(0, 1, "SafePlate")]

    async def no_wait(_):
        return None

    monkeypatch.setattr(video, "speak_one", speak_one)
    monkeypatch.setattr(video.asyncio, "sleep", no_wait)
    job = {"scene": {"say": "SafePlate.", "voice": AVA}, "folder": tmp_path}
    if words:
        with pytest.raises(ValueError, match=words):
            video.speak_all([job], {})
        assert len(tries) == (1 if failures == "NoAudioReceived" else 3)
    else:
        video.speak_all([job], {})
        assert job["words"] == [(0, 1, "SafePlate.")]


def test_captions_share_the_time_of_a_recording():
    words = voices.spread_words("Hi. Allergens are dangerous, always!", 10)
    assert words[0][0] == 0 and words[-1][1] == pytest.approx(10)
    assert all(first[1] == second[0] for first, second in zip(words, words[1:]))
    assert words[1][1] - words[1][0] > words[2][1] - words[2][0]  # a long word takes longer


def test_a_person_chooses_a_voice_and_reads_a_scene_aloud(project):
    sync_api = pytest.importorskip("playwright.sync_api")
    if shutil.which("ffmpeg") is None:
        pytest.skip("needs ffmpeg")
    prepare(project)
    write_story(project, [{"say": "<img src=x onerror=alert(1)> SafePlate."}, {"say": "One more."}])
    port = web.find_free_port(9280)
    server = uvicorn.Server(uvicorn.Config(web.create_app(project), port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    wait_for(lambda: server.started)
    try:
        with sync_api.sync_playwright() as playwright:
            browser = open_with_a_microphone(playwright)
            page, errors = browser.new_page(), []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{port}/#/video")
            page.get_by_label("More on the page Video").click()
            page.get_by_role("button", name="Choose a voice").click()
            page.locator("#voice").select_option(AVA)
            wait_for(lambda: get(project, "voice") == AVA)
            page.get_by_text("Use your own voice instead").click()
            page.get_by_text("<img src=x onerror=alert(1)> SafePlate.").wait_for()  # shown as text, never run
            page.get_by_role("button", name="Record").first.click()
            page.wait_for_timeout(2500)  # the browser's test microphone beeps once a second
            page.get_by_role("button", name="Stop", exact=True).click()
            page.get_by_role("button", name="Record again").wait_for()
            assert page.get_by_label("Your recording").count() == 1
            assert page.get_by_role("button", name="Record", exact=True).is_enabled()  # the other scene
            page.reload()
            page.get_by_label("More on the page Video").click()
            page.get_by_role("button", name="Choose a voice").click()
            page.locator("#voice optgroup").first.wait_for(state="attached")
            wait_for(lambda: page.locator("#voice").input_value() == AVA)
            assert errors == []
            browser.close()
    finally:
        server.should_exit = True
    assert [bool(scene["recorded"]) for scene in voices.list_scenes(project)] == [True, False]


def open_with_a_microphone(playwright):
    for channel in ("chrome", "msedge"):
        try:
            return playwright.chromium.launch(channel=channel, args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
        except Exception:  # this browser isn't installed
            continue
    pytest.skip("needs Chrome or Edge")
