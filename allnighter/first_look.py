"""One short look at everybody, before judges read the strongest rivals closely.

A hackathon has tracks, and only who goes for the same prize is a rival. How a README looks doesn't say who is strong.
So an agent sees a few lines about each project, and says if it competes with us and about how many points it would get.
The answer stays on the board, so each rival costs its tokens once for the whole team.
"""
import hashlib
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor

from allnighter.board import get, put, read_board
from allnighter.competitors import fetch_cards, mark_as_data, read_json
from allnighter.hackathon import one_line

GROUP = 40  # projects in one question
SHOWN = 400  # characters of each README. Its proof comes along, wherever it stands
FRESH = 24 * 60 * 60  # seconds, before we look again at a README that changed
SLOW = 600  # seconds for one answer
STRONGEST = 10  # that an agent reads about before it plans

QUESTION = """You help a hackathon team to see whom it must beat. Below are {count} projects, each with its number.

Hackathon: {name}
What the judges score: {criteria}
Our team goes for: {prizes}

{projects}

Look at each one for a moment and say:
- "competes": true if it takes part in this hackathon and can win what our team goes for. Its track on the organiser's list counts most. Without one, go by what it says and builds. If you can't tell, say true.
- "points": from 0 to 100, what these judges would probably give it. 50 is an average entry, and more than 75 is rare. Proof from people outside the team, or that anybody can check again, counts far more than badges, pictures, big words and long lists.
- "why": its strongest fact that somebody could check, at most 12 words

Answer with only this JSON, with one entry for each project: {{"1": {{"competes": true, "points": 50, "why": "..."}}}}"""


def name_track(text):
    """"Track 2: Build a Robot: $500 (1st ...)" is "build a robot"."""
    return re.split(r"\s*[:(\u2013\u2014$]|\s-\s", re.sub(r"^\s*(?:track|prize|category)\s*\w{1,2}\s*[:.)\u2013\u2014-]\s*", "", str(text), flags=re.I))[0].strip().lower()


def list_prizes(board):
    return [str(track) for track in (board.get("idea") or {}).get("tracks") or []]


def is_elsewhere(rival, ours, known):
    """True if the organiser's list puts it into another track. ours: our tracks, known: all that the list names. A prize for everybody, such as the grand prize, isn't on it."""
    theirs = {name_track(track) for track in str(rival.get("track") or "").split(";") if track.strip()}
    return bool(theirs and ours and ours <= known and not theirs & ours)


def describe_rival(number, card, rival, fact):
    return " | ".join(filter(None, [
        f"{number}. {one_line(card['description'], 120)}", rival.get("track") and f"ITS TRACK: {rival['track']}", one_line(card["readme"], SHOWN),
        "ITS PROOF: " + "; ".join(one_line(quote, 120) for quote in card["proof"].values()) if card.get("proof") else "", fact and f"CHECKED BY US: {fact}",
    ]))


def make_mark(text):
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def read_looks(text, names):
    """{name: {"competes", "points", "why"}}. What an agent left out or mixed up gets another look next time."""
    answer, looks = read_json(text) or {}, {}
    for number, name in enumerate(names, 1):
        try:
            said = answer[str(number)]
            looks[name] = {"competes": said["competes"] is not False, "points": min(100, max(0, round(float(said["points"])))), "why": one_line(said.get("why") or "", 120)}
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    if not looks:
        raise ValueError("The answer names no project.")
    return looks


def look_at_all(project, agents, cards=None):
    """Returns {name: look} of every rival that has code. Without an agent that answers it's what we knew before, and nothing stops."""
    from allnighter.agent_model import ask_agent  # loads LangChain, so wait until we need it
    from allnighter.explore import ask_any

    board = read_board(project)
    rivals = {rival["name"]: rival for rival in board.get("rivals") or [] if rival.get("sure") != "similar"}
    cards = {card["name"]: card for card in (fetch_cards(project, list(rivals.values())) if cards is None else cards) if card["name"] in rivals}
    prizes, facts, before = list_prizes(board), board.get("facts") or {}, board.get("looked") or {}
    ours, known = {name_track(track) for track in prizes}, {name_track(track) for rival in rivals.values() for track in str(rival.get("track") or "").split(";")}
    looks = {name: look for name, look in (before.get("looks") or {}).items() if name in cards} if before.get("prizes") == prizes else {}
    texts, new = {}, []
    for name, card in cards.items():
        if is_elsewhere(rivals[name], ours, known):
            looks[name] = {"competes": False, "points": 0, "why": "", "time": 0, "mark": ""}
            continue
        texts[name], look = describe_rival("", card, rivals[name], facts.get(name)), looks.get(name)
        if not look or look["mark"] != make_mark(texts[name]) and time.time() - look["time"] > FRESH:
            new.append(name)
    random.shuffle(new)  # so that each question has weak and strong ones, and the points mean the same everywhere
    groups = [new[start:start + GROUP] for start in range(0, len(new), GROUP)]
    if groups and agents:
        print(f"  A first look at {len(new)} projects, in {len(groups)} questions: who goes for the same prize, and who is strong?", flush=True)

    def ask(names):
        question = QUESTION.format(
            count=len(names), name=board["brief"]["name"], criteria="; ".join(f"{item['name']} ({item['weight']})" for item in board["brief"]["criteria"]),
            prizes="; ".join(prizes) or "every prize, so each project that takes part competes",
            projects=mark_as_data("\n".join(f"{number}{texts[name]}" for number, name in enumerate(names, 1))),
        )
        try:
            return ask_any(agents, lambda agent: read_looks(ask_agent(agent, question, timeout=SLOW, think=True, step="rank"), names))
        except RuntimeError as error:
            return error

    with ThreadPoolExecutor(3) as workers:
        for found in workers.map(ask, groups if agents else []):
            if isinstance(found, Exception):
                print(f"  One of these questions got no answer: {found}", flush=True)
                continue
            looks.update({name: {**look, "time": time.time(), "mark": make_mark(texts[name])} for name, look in found.items()})
            put(project, "looked", {"prizes": prizes, "looks": looks})  # at once, so that a later failure can't waste it
    if looks != before.get("looks") and not groups:
        put(project, "looked", {"prizes": prizes, "looks": looks})
    return looks


def list_strongest(looks, count=STRONGEST):
    """[(name, look)] of those that compete with us, the strongest first."""
    return sorted(((name, look) for name, look in looks.items() if look["competes"]), key=lambda pair: -pair[1]["points"])[:count]


def describe_strongest(project, looks):
    """For the agent that plans: whom we must beat, and with what."""
    if not looks:
        return "No agent could look at the rivals now. Read those that `allnighter scan` shows first."
    board = read_board(project)
    demos, facts = {card["name"]: card.get("demo") for card in fetch_cards(project, [rival for rival in board["rivals"] if rival["name"] in looks])}, board.get("facts") or {}
    lines = [" ".join(filter(None, [f"- {name}, about {look['points']} of 100: {look['why']}.", demos.get(name) and f"Demo: {demos[name]}", facts.get(name) and f"Checked by us: {facts[name]}"])) for name, look in list_strongest(looks)]
    return f"{sum(look['competes'] for look in looks.values())} of {len(looks)} projects go for the same prize as we do ({'; '.join(list_prizes(board)) or 'every prize'}). The strongest at a first look, which is no ranking yet:\n" + mark_as_data("\n".join(lines))


def update_field(board):
    """What the page Research shows. The strongest were chosen before the idea, so some go for another prize."""
    field, strongest = board.get("field"), list_strongest((board.get("looked") or {}).get("looks") or {}, 5)
    return {**field, "strongest": [{"name": name, "strong": look["why"], "lacks": ""} for name, look in strongest]} if field and strongest else field


def estimate_place(total, scored, looks):
    """Our probable place among everybody, as (place, how many). Who has no score yet stands where the first look puts them, moved to the judges' scale."""
    both = [points - looks[name]["points"] for name, points in scored.items() if name in looks]
    shift = sum(both) / len(both) if both else 0
    others = [look["points"] + shift for name, look in looks.items() if look["competes"] and name not in scored]
    return 1 + sum(points > total for points in [*scored.values(), *others]), 1 + len(scored) + len(others)


def save_facts(project, facts):
    """What we checked outside of READMEs, such as on a chain or in a package registry. Judges see it beside the README."""
    names = {rival["name"].lower(): rival["name"] for rival in get(project, "rivals", [])} | {"us": "us"}
    if not isinstance(facts, dict) or not facts or not all(isinstance(fact, str) and fact.strip() for fact in facts.values()):
        raise ValueError('This must be {"owner/name": "one sentence that a judge could check", "us": "the same about us"}')
    if strangers := [name for name in facts if name.lower() not in names]:
        raise ValueError(f"These aren't on our list of rivals: {', '.join(strangers[:10])}")
    put(project, "facts", {**get(project, "facts", {}), **{names[name.lower()]: one_line(fact, 200) for name, fact in facts.items()}})
    return f"Saved for {len(facts)} projects. Judges see it from the next comparison on."
