"""Quiet music under a video.

A story can bring its own file, or describe the music and let Python play it. What
Python plays belongs to nobody, so no website can block the video for it. Chords,
tempo and sounds are open, so every video can sound different.
"""
import math
import random
import re
import wave
from array import array
from pathlib import Path

RATE = 32_000
NOTES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
KINDS = {
    "": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "m7": (0, 3, 7, 10),
    "sus2": (0, 2, 7), "sus4": (0, 5, 7), "add9": (0, 4, 7, 14), "dim": (0, 3, 6),
}
CHORD = re.compile(r"([A-G])([#b]?)(maj7|m7|sus2|sus4|add9|dim|m|7|)")
SOUNDS = ("pad", "pluck", "bass", "beat")
MOODS = (  # used when the story leaves the chords open
    ("C", "G", "Am", "F"), ("Am", "F", "C", "G"), ("Dm7", "G", "Cmaj7", "Am7"), ("Em", "C", "G", "D"),
    ("Fmaj7", "Em7", "Dm7", "Cmaj7"), ("A", "E", "F#m", "D"), ("Cm", "Ab", "Eb", "Bb"), ("Dsus2", "A", "Bm7", "G"),
)


def find_problems(project, music):
    """What is wrong with the "music" of a story."""
    if not isinstance(music, dict):
        return ['Write the music as {"chords": ["Am", "F"], "tempo": 90, "sounds": ["pad"]} or {"file": "...", "license": "..."}.']
    if "file" in music:
        problems = [] if (Path(project) / music["file"]).is_file() else [f"There is no music file {music['file']}."]
        if not music.get("license"):
            problems.append('Say why we may use this music: "license": "CC BY 4.0 by ...". Unlicensed music can disqualify a video.')
        return problems
    problems = [f'"{chord}" isn\'t a chord. Examples: C, F#m, Bb, Dm7, Gsus4.' for chord in music.get("chords", []) if not CHORD.fullmatch(str(chord))]
    if not 40 <= music.get("tempo", 90) <= 180:
        problems.append("The music's tempo is a number from 40 to 180.")
    if unknown := set(music.get("sounds", [])) - set(SOUNDS):
        problems.append(f"Unknown sounds: {', '.join(sorted(unknown))}. Choose from: {', '.join(SOUNDS)}.")
    return problems


def read_chord(name):
    """Return the notes of a chord, counted in half tones. 60 is the C in the middle of a piano."""
    letter, sign, kind = CHORD.fullmatch(name).groups()
    root = 48 + (NOTES[letter] + {"#": 1, "b": -1, "": 0}[sign]) % 12
    return [root + step for step in KINDS[kind]]


def add_note(track, start, seconds, note, loudness, sound):
    """Mix one note into the track. A note that is too long goes on at the beginning, so the loop has no gap."""
    speed = 2 * math.pi * 440 * 2 ** ((note - 69) / 12) / RATE
    first, count, size, sin = int(start * RATE), int(seconds * RATE), len(track), math.sin
    if sound == "pad":  # two voices that are slightly out of tune sound warm
        rise = count * 0.3
        for i in range(count):
            fade = min(1, i / rise, (count - i) / rise)
            track[(first + i) % size] += loudness * fade * (sin(speed * i) + 0.6 * sin(speed * 1.004 * i) + 0.2 * sin(speed * 2 * i))
        return
    fall, color = {"pluck": (5, 0.35), "bass": (2.5, 0.2)}[sound]
    for i in range(count):
        fade = min(1, i / 160) * math.exp(-fall * i / RATE) * min(1, (count - i) / 800)
        track[(first + i) % size] += loudness * fade * (sin(speed * i) + color * sin(speed * 2 * i))


def add_beat(track, start, loudness):
    """A soft low thump, like a heartbeat."""
    first, size, turn = int(start * RATE), len(track), 0.0
    for i in range(int(0.25 * RATE)):
        turn += 2 * math.pi * (45 + 60 * math.exp(-i / 900)) / RATE
        track[(first + i) % size] += loudness * math.exp(-i / 2200) * math.sin(turn)


def play(path, music, seed):
    """Write one round of the music as a .wav file. ffmpeg repeats it. The seed makes open choices differ between projects."""
    chance = random.Random(str(seed))
    chords = [read_chord(name) for name in music.get("chords") or chance.choice(MOODS)]
    beat = 60 / music.get("tempo", chance.randint(76, 112))
    sounds = music.get("sounds") or ["pad", *chance.sample(SOUNDS[1:], 2)]
    order = [chance.randrange(4) for _ in range(8)]  # the pattern of the plucked notes
    bar = 4 * beat
    track = array("f", bytes(4 * int(len(chords) * bar * RATE)))
    for number, notes in enumerate(chords):
        start = number * bar
        if "pad" in sounds:
            for note in notes:
                add_note(track, start, bar * 1.25, note, 0.10, "pad")
        if "bass" in sounds:
            for half in (0, 2):
                add_note(track, start + half * beat, beat * 2, notes[0] - 12, 0.22, "bass")
        if "pluck" in sounds:
            for step, which in enumerate(order):
                add_note(track, start + step * beat / 2, 0.9, notes[which % len(notes)] + 12, 0.14, "pluck")
        if "beat" in sounds:
            for step in (0, 2):
                add_beat(track, start + step * beat, 0.35)
    loudest = max(1e-6, max(track), -min(track))
    samples = array("h", (int(value / loudest * 26_000) for value in track))
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, RATE, len(samples), "NONE", ""))
        file.writeframes(samples.tobytes())
    return path


def make_music(project, folder, music, seed):
    """Return (the file to repeat, who it belongs to)."""
    if "file" in music:
        return (Path(project) / music["file"]).resolve(), music["license"]
    return play(folder / "music.wav", music, seed), "made for this video by Allnighter, free to use"


def make_filter(seconds, has_voice, volume):
    """ffmpeg's instructions: the music gets a little room, starts and ends softly, and steps back while somebody speaks."""
    music = (
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,adelay=0|14,lowpass=f=7000,aecho=0.8:0.6:170|290:0.25|0.15,"
        f"volume={volume},atrim=0:{seconds:.2f},afade=t=in:d=1.2,afade=t=out:st={max(0, seconds - 2.5):.2f}:d=2.5"
    )
    if not has_voice:
        return f"{music},loudnorm=I=-20:TP=-1.5[sound]"
    return (
        f"{music}[music];[0:a]asplit[voice][key];[music][key]sidechaincompress=threshold=0.02:ratio=5:attack=60:release=700[quiet];"
        "[voice][quiet]amix=inputs=2:normalize=0,loudnorm=I=-16:TP=-1.5[sound]"
    )
