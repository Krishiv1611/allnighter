"""`allnighter video`: turn a story into a finished video with a voice, captions and a real recording.

An agent writes the story (what is said and shown) and the look (how it is drawn, see
look.py). Python checks the facts, records the real product and moves the time. So
every video can look completely different, and only scenes that changed are made again.
"""
import asyncio
import base64
import hashlib
import json
import math
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path

from allnighter.board import list_values, put, read_board
from allnighter.browser import INSTALL, do_step, open_browser
from allnighter.evidence import find_unproven_numbers
from allnighter.checks import CLIPS
from allnighter.code_version import get_code_version
from allnighter.locks import only_one_member
from allnighter.look import LOOKS, look_folder
from allnighter.music import find_problems as find_music_problems, make_filter, make_music
from allnighter.own_app import running
from allnighter.sponsors import mentions
from allnighter.voices import describe_voice, find_last_voice, find_recording, find_voice_errors, get_seconds, get_voice, remember_voice, spread_words

SIZE = [1920, 1080]
FPS = 30
WORDS_PER_SECOND = 2.6
PAUSE = 0.35  # seconds of quiet after each scene
FASTEST = 1.6  # a recording may play at most this much faster to fit its words
LONG_SILENCE = 3  # seconds
PARTS = ("hook", "demo", "feature", "evidence", "limits", "close")
REAL = {"demo": "steps", "clip": "file", "image": "file"}  # scenes with something real, and what each needs


# ---------- Checking the story ----------

def count_words(scenes):
    return sum(len(scene.get("say", "").split()) for scene in scenes)


def estimate_seconds(scene):
    return max(count_words([scene]) / WORDS_PER_SECOND + PAUSE, scene.get("seconds", 0))


def get_length(project, scene):
    recording = find_recording(project, scene.get("say", ""))
    return max(get_seconds(recording) + PAUSE, scene.get("seconds", 0)) if recording else estimate_seconds(scene)


def find_errors(project, story, board):
    """What can never be right: missing parts, a video that is too long, and claims without proof."""
    errors, scenes, evidence = [], story["scenes"], list_values(board, "evidence")
    for number, scene in enumerate(scenes, 1):
        if not scene.get("show") or not (scene.get("say") or scene.get("seconds")):
            errors.append(f'Scene {number} needs "show", and "say" or "seconds".')
        if scene.get("part") not in PARTS:
            errors.append(f"Scene {number}: part is one of {', '.join(PARTS)}.")
        needed = REAL.get(scene.get("show"))
        if needed and not scene.get(needed):
            errors.append(f'Scene {number} needs "{needed}".')
        if scene.get("file") and not (Path(project) / scene["file"]).is_file():
            errors.append(f"Scene {number}: there is no file {scene['file']}.")
        proof = scene.get("evidence")
        if (scene.get("number") or scene.get("part") == "evidence") and not proof:
            errors.append(f'Scene {number} shows a result, so it needs "evidence": "<id>". See: allnighter evidence list')
        if proof and not (evidence.get(proof, {}).get("verified") or evidence.get(proof, {}).get("attached")):
            errors.append(f"Scene {number}: evidence {proof} isn't verified. See: allnighter evidence list")
    errors += find_voice_errors(story, board)
    if "music" in story:
        errors += find_music_problems(project, story["music"])
    limit = (board.get("brief") or {}).get("video_seconds") or 180
    seconds = sum(get_length(project, scene) for scene in scenes)
    if seconds > limit:
        errors.append(f"About {seconds:.0f} seconds, but only {limit} are allowed. Cut {(seconds - limit) * WORDS_PER_SECOND:.0f} words.")
    least = (board.get("brief") or {}).get("video_seconds_min") or 0
    if seconds < least:
        errors.append(f"About {seconds:.0f} seconds, but the rules want at least {least}. Show more of the product.")
    return errors


def find_weak_points(project, story, board):
    """What usually costs points. A story may do it anyway if it says why in "on_purpose"."""
    weak, scenes = [], story["scenes"]
    if story.get("look") == "plain":
        weak.append("The plain look is the same for every team. Start your own with: allnighter look")
    if not board.get("voice") and get_voice(story, board) == find_last_voice(project):
        weak.append(f"Your last video had the same voice, {describe_voice(get_voice(story, board))}. Choose another one that fits this story.")
    if scenes[0]["part"] != "hook" or count_words(scenes[:1]) > 22:
        weak.append("Start with a hook of at most 22 words: a real person's moment and what changes.")
    if scenes[-1]["part"] != "close":
        weak.append('End with a scene whose part is "close".')
    first_real = next((number for number, scene in enumerate(scenes) if scene["show"] in REAL), None)
    if first_real is None or count_words(scenes[:first_real]) > 25:
        weak.append("Show the real product (demo, clip or image) within the first 25 words.")
    working = sum(estimate_seconds(scene) for scene in scenes if scene["show"] in ("demo", "clip"))
    if working < 0.4 * sum(estimate_seconds(scene) for scene in scenes):
        weak.append("Show the product working (demo or clip) for at least 40% of the time.")
    limits = [scene for scene in scenes if scene["part"] == "limits"]
    if len(limits) != 1 or count_words(limits) > 0.12 * count_words(scenes):
        weak.append("Use exactly one limits scene with at most 12% of all words: one honest limit and what comes next.")
    covered = {name.lower() for scene in scenes for name in scene.get("covers", [])}
    forgotten = [name for name in (board.get("idea") or {}).get("features", []) if name.lower() not in covered]
    if forgotten:
        weak.append(f'No scene covers: {", ".join(forgotten)}. List them in a scene as "covers": ["..."]')
    has_proof = any(item["verified"] for item in list_values(board, "evidence").values())  # one that nobody confirmed is no must
    if has_proof and not any(scene.get("evidence") for scene in scenes):
        weak.append('There is verified evidence, but no scene shows it. Add "evidence": "<id>" to one.')
    return weak


def check_story(project, story, board):
    """Return every problem at once, so that the agent can fix them in one go."""
    if not story.get("scenes"):
        return ["The story has no scenes."]
    errors = find_errors(project, story, board)
    if errors:
        return errors
    is_real = any(scene["show"] in REAL for scene in story["scenes"])  # no reason makes up for a video without the product
    missing = [] if is_real else [f'No scene shows the real product. Record it with a "demo", or ask the user to film it, and use the "clip". Look in the folder {CLIPS} first.']
    return missing + ([] if story.get("on_purpose") else find_weak_points(project, story, board))


def find_unsaid(story, board):
    """Sponsor's tools that no scene says or shows, and the criteria if an AI judges. A person who hears their own score sheet read aloud only gets bored."""
    if story.get("on_purpose"):
        return []
    brief, hidden = board.get("brief") or {}, ("part", "show", "covers", "steps", "file", "voice", "evidence")
    text = " ".join(str(value) for scene in story["scenes"] for name, value in scene.items() if name not in hidden)

    return [
        *(f"{item['name']} (a criterion)" for item in brief.get("criteria", []) if str(brief.get("ai_judges")).lower().startswith("yes") and not mentions(text, item["name"], share=0)),
        *(f"{tool} (a sponsor's tool)" for tool in map(str, brief.get("sponsor_tools", [])) if not mentions(text, tool)),
    ]


# ---------- Voice and captions ----------

async def speak_one(text, voice, rate, path):
    """Save the voice. Returns when each word is said: [(start, end, word)]."""
    import edge_tts

    words = []
    with open(path, "wb") as file:
        async for part in edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary").stream():
            if part["type"] == "audio":
                file.write(part["data"])
            else:
                start = part["offset"] / 10_000_000
                words.append((start, start + part["duration"] / 10_000_000, part["text"]))
    return words


async def speak_patiently(*details):
    """The service sometimes closes the line before it says a word. A moment later it works."""
    for tries_left in (2, 1, 0):
        try:
            return await speak_one(*details)
        except Exception as error:
            if not tries_left or isinstance(error, ImportError) or type(error).__name__ == "NoAudioReceived":
                raise
            await asyncio.sleep(1)


def guess_words(text):
    """Word times for a video without a voice."""
    step = 1 / WORDS_PER_SECOND
    return [(number * step, (number + 1) * step, word) for number, word in enumerate(text.split())]


def add_punctuation(words, text):
    """The voice service names only the words, so take commas and full stops from the story."""
    position, complete = 0, []
    for start, end, word in words:
        found = text.find(word, position)
        if found >= 0:
            position = found + len(word)
            word += re.match(r"[^\w\s]*", text[position:])[0]
        complete.append((start, end, word))
    return complete


def make_captions(words, size=5):
    """Group words into short captions: [{"start", "end", "words": [[start, word]]}]. Each stays until the next one."""
    groups = []
    for word in words:
        if not groups or len(groups[-1]) == size or groups[-1][-1][2].endswith((".", "!", "?")):
            groups.append([])
        groups[-1].append(word)
    starts = [group[0][0] for group in groups] + [words[-1][1] + 0.2] if words else []
    return [
        {"start": starts[number], "end": starts[number + 1], "words": [[start, word] for start, _, word in group]}
        for number, group in enumerate(groups)
    ]


def clock(seconds):
    """00:00:01,500 for .srt files."""
    whole = int(seconds)
    return f"{whole // 3600:02}:{whole // 60 % 60:02}:{whole % 60:02},{int(seconds % 1 * 1000):03}"


# ---------- Drawing ----------

def find_look(project, story):
    """The page that draws this video."""
    if story.get("look") == "plain":
        return LOOKS / "plain.html"
    path = Path(project) / story["look"] if story.get("look") else look_folder(project) / "index.html"
    if not path.is_file():
        raise ValueError('This video has no look yet. Start one with: allnighter look, or write "look": "plain" in the story')
    return path


def describe_error(error):
    return re.sub(r"^.*?Error: ", "", str(error).splitlines()[0])[:300]


def open_look(browser, look, job, size, project):
    """Let the look draw one scene. Returns the page and the moments when something changes."""
    scene = dict(job["scene"])
    if scene["show"] == "image":
        scene["picture"] = (Path(project) / scene["file"]).resolve().as_uri()
    page = browser.new_page(viewport={"width": size[0], "height": size[1]})
    problems = []
    page.on("pageerror", lambda error: problems.append(describe_error(error)))
    page.goto(look.resolve().as_uri(), wait_until="networkidle")
    page.add_script_tag(path=LOOKS / "engine.js")
    try:
        changes = page.evaluate("args => prepare(...args)", [scene, job["seconds"], make_captions(job["words"]), job["product"]])
    except Exception as error:  # a mistake in the look's own code
        problems.append(describe_error(error))
    if problems:
        raise ValueError(f"The look failed at \"{scene.get('say', '')[:40] or scene['show']}\": {'; '.join(dict.fromkeys(problems))}")
    return page, changes


def draw(browser, look, job, size, project):
    """Take a picture for every moment that looks different. Returns [[file, seconds]]."""
    page, changes = open_look(browser, look, job, size, project)
    new = {0} | {math.ceil(moment * FPS - 0.01) for moment in changes["moments"]}
    for start, end in changes["moving"]:
        new.update(range(int(start * FPS), int(end * FPS) + 2))
    frames = []
    for number in range(round(job["seconds"] * FPS)):
        if number in new or changes["always"]:
            page.evaluate("time => seek(time)", number / FPS)
            frames.append([f"{number:05}.jpg", 0])
            page.screenshot(path=job["folder"] / frames[-1][0], type="jpeg", quality=92)
        frames[-1][1] += 1 / FPS
    page.close()
    return frames


# ---------- Recording the product ----------

# A pointer that people can follow. It stays when the page changes.
POINTER = """
window.movePointer = (x, y) => {
  let pointer = document.getElementById("allnighter-pointer");
  if (!pointer) {
    pointer = document.createElement("div");
    pointer.id = "allnighter-pointer";
    pointer.setAttribute("aria-hidden", "true");
    Object.assign(pointer.style, {position: "fixed", left: "0", top: "0", width: "26px", height: "26px", borderRadius: "50%",
      background: "COLOUR", border: "3px solid white", boxShadow: "0 0 0 2px black", zIndex: 2147483647, pointerEvents: "none",
      transition: "transform .45s cubic-bezier(.3,.7,.2,1)", transform: "translate(640px, 420px)"});
    document.documentElement.append(pointer);
    pointer.getBoundingClientRect();
  }
  pointer.style.transform = `translate(${x - 13}px, ${y - 13}px)`;
};
// Red lines under typed words would look like mistakes.
addEventListener("DOMContentLoaded", () => { document.documentElement.spellcheck = false; });
"""


def record_demo(browser, address, scene, folder, pointer):
    """Use the real product and keep every picture that the browser draws: [{"file", "start"}], and the length."""
    width, height = scene.get("viewport") or (1280, 720)
    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=min(3, 1920 / width), is_mobile=width < 600)
    context.add_init_script(POINTER.replace("COLOUR", pointer))
    page = context.new_page()
    do_step(page, address, {"go": "/"})  # loading isn't part of the video
    frames = []
    session = context.new_cdp_session(page)

    def keep(event):
        path = folder / f"product-{len(frames):05}.jpg"
        path.write_bytes(base64.b64decode(event["data"]))
        frames.append({"file": path.as_uri(), "start": event["metadata"]["timestamp"]})
        session.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

    def point_at(target):
        target.scroll_into_view_if_needed(timeout=15_000)
        box = target.bounding_box()
        if box:
            page.evaluate("([x, y]) => movePointer(x, y)", [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
            page.wait_for_timeout(600)

    session.on("Page.screencastFrame", keep)
    session.send("Page.startScreencast", {"format": "jpeg", "quality": 92})
    page.wait_for_timeout(400)
    for step in scene["steps"]:
        try:
            do_step(page, address, step, point_at, typing_delay=45)
        except Exception as error:
            raise ValueError(f"The recording stopped at {json.dumps(step)}: {str(error).splitlines()[0]}")
        page.wait_for_timeout(500)
    session.send("Page.stopScreencast")
    context.close()
    if not frames:
        raise ValueError("The browser sent no pictures. Add a step to this demo scene.")
    first = frames[0]["start"]
    frames = [{**frame, "start": frame["start"] - first} for frame in frames]
    return frames, frames[-1]["start"] + 0.5


def add_recording(job, frames, length):
    """Fit a recording to the words: a little faster if it is longer, and the scene waits if that isn't enough."""
    speed = min(FASTEST, max(1, length / job["seconds"]))
    if (quiet := length / speed - job["seconds"]) > LONG_SILENCE:
        print(f"  This scene is silent for {quiet:.0f} seconds at its end, because the product needs that long: \"{job['scene'].get('say', '')[:60]}\". Say more in it, or show less.", flush=True)
    job["product"] = [{**frame, "start": frame["start"] / speed} for frame in frames]
    job["seconds"] = max(job["seconds"], length / speed)


def read_clip(job, file):
    """Turn a video file into pictures, so that the look can place it like a recording."""
    run_ffmpeg(job["folder"], "-i", str(Path(file).resolve()), "-t", f"{job['seconds']:.2f}", "-vf", f"fps={FPS}", "-q:v", "3", "product-%05d.jpg")
    files = sorted(job["folder"].glob("product-*.jpg"))
    job["product"] = [{"file": path.as_uri(), "start": number / FPS} for number, path in enumerate(files)]


# ---------- Putting it together ----------

def run_ffmpeg(folder, *arguments):
    program = shutil.which("ffmpeg")
    if program is None:
        raise ValueError("This needs ffmpeg. Install it from https://ffmpeg.org")
    result = subprocess.run([program, "-y", "-v", "error", *arguments], cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise ValueError(f"ffmpeg stopped: {result.stderr.strip()[-500:]}")


def write_frames(folder, frames):
    lines = [f"file '{name}'\nduration {duration:.4f}" for name, duration in frames]
    (folder / "frames.txt").write_text("\n".join(lines) + f"\nfile '{frames[-1][0]}'\n", encoding="utf-8")


def encode_scene(folder, seconds, size):
    """Pictures and voice become one part of the video. All parts have the same format."""
    file = next(folder.glob("voice.*"), None)  # .wav if we recorded it
    voice = ["-i", file.name] if file else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    run_ffmpeg(
        folder, "-f", "concat", "-safe", "0", "-i", "frames.txt", *voice, "-map", "0:v", "-map", "1:a",
        "-vf", f"scale={size[0]}:{size[1]},setsar=1,fps={FPS},tpad=stop=-1:stop_mode=clone,format=yuv420p", "-af", "apad", "-t", f"{seconds:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-ar", "48000", "-ac", "2", "part.mp4",
    )


def join_scenes(folder, parts, has_voice, seconds, music=None, volume=0.5):
    (folder / "parts.txt").write_text("".join(f"file '{part.relative_to(folder).as_posix()}'\n" for part in parts), encoding="utf-8")
    if music:
        sound = ["-stream_loop", "-1", "-i", str(music), "-filter_complex", make_filter(seconds, has_voice, volume), "-map", "0:v", "-map", "[sound]", "-t", f"{seconds:.3f}"]
    else:
        sound = ["-af", "loudnorm=I=-16:TP=-1.5"] if has_voice else []
    run_ffmpeg(folder, "-f", "concat", "-safe", "0", "-i", "parts.txt", *sound, "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", "final.mp4")


def make_overview(folder, count, columns):
    """One picture with every scene, so an agent can check the video by looking once."""
    run_ffmpeg(folder, "-i", "shot%02d.png", "-frames:v", "1", "-vf", f"scale={1920 // columns}:-1,tile={columns}x{-(-count // columns)}:padding=8", "overview.png")
    for shot in folder.glob("shot*.png"):
        shot.unlink()


def make_mark(project, scene, story, look, address, silent, recording):
    """A scene is made again only if this changes. A demo also depends on the code."""
    details = {name: value for name, value in story.items() if name not in ("scenes", "on_purpose", "music", "voice")}
    # A look can use every file next to it.
    files = [path for path in sorted(look.parent.rglob("*")) if path.is_file()] + ([Path(project) / scene["file"]] if scene.get("file") else []) + ([recording] if recording else [])
    contents = [hashlib.sha256(path.read_bytes()).hexdigest() for path in files]
    code = get_code_version(project) if scene["show"] == "demo" else ""
    return hashlib.sha256(json.dumps([scene, details, contents, address, silent, code], sort_keys=True).encode()).hexdigest()[:16]


def prepare_jobs(project, story, board):
    """Check everything, and return (the scenes as jobs, the look, the size, the address)."""
    problems = check_story(project, story, board)
    if problems:
        raise ValueError("Fix the story first:\n- " + "\n- ".join(problems) + '\nIf a point about style is on purpose, say why: "on_purpose": "..."')
    size = story.get("size") or SIZE
    if len(size) != 2 or any(not isinstance(side, int) or side % 2 or not 320 <= side <= 3840 for side in size):
        raise ValueError("Write the size as two even numbers, for example [1920, 1080] or [1080, 1920].")
    address = (board.get("demo") or {}).get("url", "")
    if any(scene["show"] == "demo" for scene in story["scenes"]) and not address:
        raise ValueError("Demo scenes need the project's address. Save it with: allnighter save demo <file>")
    evidence = list_values(board, "evidence")
    jobs = []
    for scene in story["scenes"]:
        proof = {"proof": evidence[scene["evidence"]]["how"]} if scene.get("evidence") else {}
        jobs.append({"scene": {**scene, **proof}, "words": [], "product": []})
    return jobs, find_look(project, story), size, address


def make_preview(project, story):
    """One still picture of each scene, for designing a look quickly. Returns (the picture, what looks wrong)."""
    project = Path(project)
    jobs, look, size, address = prepare_jobs(project, story, read_board(project))
    folder = project / ".allnighter" / "video"
    folder.mkdir(parents=True, exist_ok=True)
    hints = []
    has_demo = any(job["scene"]["show"] == "demo" for job in jobs)
    with running(project, address) if has_demo else nullcontext(), open_browser(project) as browser:
        for number, job in enumerate(jobs):
            scene, job["folder"] = job["scene"], folder
            job["words"] = guess_words(scene.get("say", ""))
            job["seconds"] = estimate_seconds(scene)
            if scene["show"] in ("demo", "clip"):
                picture = folder / "product.png"
                width, height = scene.get("viewport") or (1280, 720)
                page = browser.new_page(viewport={"width": width, "height": height})
                page.goto(address or "about:blank")
                page.screenshot(path=picture)
                page.close()
                job["product"] = [{"file": picture.as_uri(), "start": 0}]
            page, _ = open_look(browser, look, job, size, project)
            page.evaluate("time => seek(time)", job["seconds"] * 0.75)
            hints += [f"Scene {number + 1}: {hint}" for hint in page.evaluate("review()")]
            page.screenshot(path=folder / f"shot{number:02}.png")
            page.close()
    make_overview(folder, len(jobs), 3 if size[0] >= size[1] else 5)
    numbers = find_unproven_numbers(project, *[f"{scene.get('number', '')} {scene.get('say', '')}" for scene in story["scenes"]])
    if numbers:
        hints.append("No proof on record shows these numbers, and judges compare them with the code: " + "; ".join(numbers))
    if unsaid := find_unsaid(story, read_board(project)):
        hints.append("The video never mentions: " + ", ".join(unsaid))
    return folder / "overview.png", hints


@only_one_member("video")
def make_video(project, story, silent=False):
    """Returns (the file, its length in seconds)."""
    project, board = Path(project), read_board(project)
    jobs, look, size, address = prepare_jobs(project, story, board)
    folder = project / ".allnighter" / "video"
    voice = get_voice(story, board)
    for job in jobs:
        scene = job["scene"]
        job["recording"] = None if silent else find_recording(project, scene.get("say", ""))
        if scene.get("say") and not job["recording"]:
            scene["voice"] = scene.get("voice") or voice
        job["folder"] = folder / f"scene-{make_mark(project, scene, story, look, address, silent, job['recording'])}"
        job["is_new"] = not (job["folder"] / "done.json").exists()
        job["folder"].mkdir(parents=True, exist_ok=True)
    new = [job for job in jobs if job["is_new"]]
    print(f"  {len(new)} of {len(jobs)} scenes are new.", flush=True)

    for job in new:
        if job["recording"]:
            shutil.copy(job["recording"], job["folder"] / "voice.wav")
            job["words"] = spread_words(job["scene"]["say"], get_seconds(job["recording"]))
    spoken = [job for job in new if job["scene"].get("say") and not job["recording"]]
    if silent:
        for job in spoken:
            job["words"] = guess_words(job["scene"]["say"])
    elif spoken:
        speak_all(spoken, story)
    for job in new:
        job["seconds"] = max(job["words"][-1][1] + PAUSE if job["words"] else 0, job["scene"].get("seconds", 0))
        if job["scene"]["show"] == "clip":
            read_clip(job, project / job["scene"]["file"])
    demos = [job for job in new if job["scene"]["show"] == "demo"]
    if demos:  # one after another, because they use the same running project
        with running(project, address), open_browser(project) as browser:
            for job in demos:
                print(f"  Recording: {job['scene'].get('say', '')[:60]}", flush=True)
                add_recording(job, *record_demo(browser, address, job["scene"], job["folder"], story.get("pointer", "rgba(255, 200, 61, .85)")))
    with ThreadPoolExecutor(4) as workers:
        list(workers.map(lambda job: finish_scene(job, look, size, project), new))

    done = [json.loads((job["folder"] / "done.json").read_text(encoding="utf-8")) for job in jobs]
    length = sum(item["seconds"] for item in done)
    settings = story.get("music")
    music, owner = (None, "") if settings is None else make_music(project, folder, settings, (board.get("idea") or {}).get("name", project.name))
    join_scenes(folder, [job["folder"] / "part.mp4" for job in jobs], not silent, length, music, (settings or {}).get("volume", 0.5))
    write_srt(folder / "captions.srt", done)
    for number, job in enumerate(jobs):
        shutil.copy(job["folder"] / "shot.png", folder / f"shot{number:02}.png")
    make_overview(folder, len(jobs), 3 if size[0] >= size[1] else 5)
    limit = (board.get("brief") or {}).get("video_seconds") or 180
    if length > limit:
        raise ValueError(f"The video is {length:.0f} seconds long, but only {limit} are allowed. Shorten the words or the demo steps.")
    computer = "" if silent else next((describe_voice(voice) for job in jobs if job["scene"].get("say") and not job["recording"]), "")
    if computer:
        remember_voice(project, voice)
    speakers = " and ".join(filter(None, ["your own recordings" if any(job["recording"] for job in jobs) else "", computer]))
    result = {"voice": speakers, "unsaid": find_unsaid(story, board), "time": time.time(), "file": ".allnighter/video/final.mp4", "seconds": round(length), "code_version": get_code_version(project), "silent": silent, "music": owner}
    put(project, "video", result)
    return folder / "final.mp4", length


def speak_all(jobs, story):
    async def speak():
        return await asyncio.gather(*[
            speak_patiently(
                job["scene"]["say"], job["scene"]["voice"],
                job["scene"].get("rate") or story.get("rate") or "+0%", job["folder"] / "voice.mp3",
            ) for job in jobs
        ])

    try:
        for job, words in zip(jobs, asyncio.run(speak())):
            job["words"] = add_punctuation(words, job["scene"]["say"])
    except ImportError:
        raise ValueError(INSTALL)
    except Exception as error:  # the voice comes from the internet, and its library has many kinds of errors
        if type(error).__name__ == "NoAudioReceived":
            raise ValueError("This voice can't read these words. Choose one for the story's language.")
        raise ValueError(f"The voice service didn't answer ({type(error).__name__}). Try again, choose another voice, or add --silent for captions only.")


def finish_scene(job, look, size, project):
    """Draw one scene and turn it into a part of the video. Several of these run at the same time."""
    folder = job["folder"]
    job["seconds"] = round(job["seconds"] * FPS) / FPS  # whole pictures, so that voice and pictures stay together
    with open_browser() as browser:
        frames = draw(browser, look, job, size, project)
    write_frames(folder, frames)
    encode_scene(folder, job["seconds"], size)
    run_ffmpeg(folder, "-ss", f"{job['seconds'] * 0.75:.2f}", "-i", "part.mp4", "-frames:v", "1", "shot.png")
    for picture in folder.glob("*.jpg"):
        picture.unlink()
    details = {"seconds": job["seconds"], "captions": make_captions(job["words"])}
    (folder / "done.json").write_text(json.dumps(details), encoding="utf-8")


def write_srt(path, done):
    """Captions as a separate file, because YouTube and judges' tools can read those."""
    lines, start = [], 0
    for item in done:
        for caption in item["captions"]:
            text = " ".join(word for _, word in caption["words"])
            lines.append(f"{len(lines) + 1}\n{clock(start + caption['start'])} --> {clock(start + caption['end'])}\n{text}\n")
        start += item["seconds"]
    path.write_text("\n".join(lines), encoding="utf-8")
