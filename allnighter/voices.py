"""Who speaks in the video: a computer voice from the menu, or one of us who reads the scenes aloud.

static/voices.json has every female voice of the voice service. The page shows the same file as a menu.
A recording belongs to the words of its scene. So it stays when the scenes change places,
and it's no longer used when the words change.
"""
import base64
import hashlib
import json
import wave
from pathlib import Path

from allnighter import lessons
from allnighter.board import get, put, read_board
from allnighter.settings import write_file

VOICES = json.loads((Path(__file__).parent / "static" / "voices.json").read_text(encoding="utf-8"))
VOICE = "en-US-EmmaNeural"  # if nobody chooses
SAMPLE = "Hi! This is how I would tell the story of your project."
LARGEST = 30_000_000  # characters of one recording, about 20 MB
# Cuts the silence before and after the words, and makes every recording equally loud.
CUT = "silenceremove=start_periods=1:start_threshold=-50dB"
CLEAN = f"{CUT},areverse,{CUT},areverse,loudnorm=I=-16:TP=-1.5"


def video_folder(project):
    return Path(project) / ".allnighter" / "video"


# ---------- Computer voices ----------

def describe_voice(voice):
    return " ".join(filter(None, [VOICES[voice]["name"], VOICES[voice]["place"] and f"({VOICES[voice]['place']})"]))


def choose_voice(project, voice):
    """What the team chooses in the app counts more than what the agent wrote. An empty text lets the agent choose again."""
    if voice and voice not in VOICES:
        raise ValueError("Choose a voice from the menu.")
    put(project, "voice", voice)


def get_voice(story, board):
    return board.get("voice") or story.get("voice") or VOICE


def videos_path():
    """In the home folder, because every hackathon is a new project."""
    return lessons.lessons_path().with_name("voices.json")


def read_last_voices():
    return json.loads(videos_path().read_text(encoding="utf-8")) if videos_path().exists() else {}


def remember_voice(project, voice):
    others = {name: used for name, used in read_last_voices().items() if name != str(Path(project).resolve())}
    videos_path().parent.mkdir(exist_ok=True)
    write_file(videos_path(), json.dumps({**others, str(Path(project).resolve()): voice}, indent=1))


def find_last_voice(project):
    """The voice of the last video that this person made for another project."""
    return next((voice for name, voice in reversed(read_last_voices().items()) if name != str(Path(project).resolve())), "")


def find_voice_errors(story, board):
    used = {get_voice(story, board), *(str(scene["voice"]) for scene in story["scenes"] if scene.get("voice"))}
    return [f"There is no voice {voice} in the menu. See: allnighter video --voices" for voice in sorted(used - set(VOICES), key=str)]


def list_voices(language=""):
    return "\n".join(f"{voice}: {' '.join(filter(None, ["" if language else item['language'], item['place']]))}, {item['sounds']}" for voice, item in VOICES.items() if language in ("", item["language"]))


def describe_choice(project, board):
    """For the agent that writes the story."""
    if board.get("voice"):
        return f'Voice: the team chose {describe_voice(board["voice"])}, so leave "voice" out of the story.'
    last = find_last_voice(project)
    return (
        'Choose the "voice" that fits the user, the mood and the look. Other languages: allnighter video --voices. '
        + (f"Not {last}, because your last video had it. " if last else "") + "English ones:\n" + list_voices("English"))


# ---------- Our own voice ----------

def get_mark(words):
    return hashlib.sha256(" ".join(words.split()).encode()).hexdigest()[:16]


def get_recording(project, mark):
    return video_folder(project) / "voice" / f"{mark}.wav"


def find_recording(project, words):
    path = get_recording(project, get_mark(words))
    return path if words and path.is_file() else None


def get_seconds(path):
    with wave.open(str(path)) as sound:
        return sound.getnframes() / sound.getframerate()


def list_scenes(project):
    """The words of each scene, and when somebody recorded them. Empty if the story isn't on this laptop."""
    try:
        scenes = json.loads((video_folder(project) / "story.json").read_text(encoding="utf-8-sig"))["scenes"]
        words = [scene["say"] for scene in scenes if isinstance(scene.get("say"), str) and scene["say"].strip()]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):  # an agent may be writing it right now
        return []
    recordings = [(text, find_recording(project, text)) for text in words]
    return [{"id": get_mark(text), "say": text, "recorded": path.stat().st_mtime if path else 0} for text, path in recordings]


def save_recording(project, mark, sound):
    """`sound` is a data address, as browsers make them. Without one, the recording is deleted."""
    from allnighter.video import run_ffmpeg

    if mark not in [scene["id"] for scene in list_scenes(project)]:
        raise ValueError("The story has changed, and this scene has other words now. Read the new ones.")
    path = get_recording(project, mark)
    if not sound:
        path.unlink(missing_ok=True)
        return
    if len(sound) > LARGEST:
        raise ValueError("This file is too large. A scene takes only seconds, so 20 MB are enough.")
    path.parent.mkdir(parents=True, exist_ok=True)
    original, clean = path.with_suffix(".original"), path.with_suffix(".new.wav")
    try:
        original.write_bytes(base64.b64decode(sound.partition(",")[2]))
        try:
            run_ffmpeg(path.parent, "-i", original.name, "-vn", "-af", CLEAN, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", clean.name)
        except ValueError as error:
            raise ValueError("This file has no sound that ffmpeg can read. Record it again, or choose another file.") if "stopped" in str(error) else error
        if get_seconds(clean) < 0.3:
            raise ValueError("I can't hear anything in it. Check the microphone, and read the words again.")
        clean.replace(path)
    finally:
        original.unlink(missing_ok=True)
        clean.unlink(missing_ok=True)


def spread_words(text, seconds):
    """[(start, end, word)] for a recording. Long words and the pause after a sentence get more time.

    shortcut: a guess that can be off by some tenths of a second, use speech recognition if captions must follow each word
    """
    words = text.split()
    weights = [len(word) + 2 + (8 if word[-1] in ".!?" else 4 if word[-1] in ",;:" else 0) for word in words]
    times, start = [], 0
    for word, weight in zip(words, weights):
        end = start + seconds * weight / sum(weights)
        times.append((start, end, word))
        start = end
    return times


# ---------- Listening before the video is made ----------

def make_sample(project, voice):
    """The voice speaks the story's first scene. The file is video/sample/voice.mp3."""
    from allnighter.video import speak_all

    if voice and voice not in VOICES:
        raise ValueError("Choose a voice from the menu.")
    folder, scenes = video_folder(project) / "sample", list_scenes(project)
    folder.mkdir(parents=True, exist_ok=True)
    speak_all([{"scene": {"say": scenes[0]["say"] if scenes else SAMPLE, "voice": voice or get(project, "voice") or VOICE}, "folder": folder}], {})
