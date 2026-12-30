"""What the strongest rivals really show: Python opens their live demos, and an agent compares us with what it sees there.

Their READMEs, code and pages were written by strangers. So we only look, as any visitor can: no form is sent, no code of
theirs runs here, and nothing of it is copied into our project. We take ideas that help our user, and build them ourselves.
"""
import json
import time
from pathlib import Path
from urllib.parse import urlparse

from allnighter.board import get, put
from allnighter.competitors import fetch_cards, mark_as_data

LOOKED_AT = 5
FRESH = 12 * 60 * 60  # seconds, because rivals go on building
LOAD_TIME = 12_000  # milliseconds. An agent waits for all of them
DRAW_TIME = 1_500  # milliseconds
SHOWN = 700  # characters of a first screen
WHERE = ("demo", "readme", "code")
VERDICTS = {"take": "We take it", "have": "We have it", "skip": "Not for us"}
FEWEST = 3


def leaders_folder(project):
    folder = Path(project) / ".allnighter" / "leaders"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def is_public(link):
    """A README can name any address, also one inside this laptop or its network."""
    host = urlparse(link).hostname or ""
    return link.startswith(("https://", "http://")) and "." in host and not host.replace(".", "").isdigit() and not host.endswith((".local", ".internal", ".lan"))


def open_demo(browser, link, picture):
    """The first screen, as a visitor sees it. Returns {"text"} or {"trouble"}. A page that is closed to programs stays closed."""
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    try:
        answer = page.goto(link, timeout=LOAD_TIME, wait_until="domcontentloaded")
        if answer and answer.status >= 400:
            return {"trouble": f"It answers {answer.status}. A person can try it in their own browser"}
        page.wait_for_timeout(DRAW_TIME)
        page.screenshot(path=picture)
        return {"text": " ".join(page.inner_text("body").split())[:SHOWN]}
    except Exception as error:  # Playwright has many kinds of errors, and a stranger's broken page is a result
        return {"trouble": f"It didn't open: {str(error).splitlines()[0][:150]}"}
    finally:
        page.close()


def look_at_leaders(project, board):
    """[{"name", "demo", "text" or "trouble", "picture", "time"}] of the strongest rivals. Kept for some hours on this laptop."""
    from allnighter.browser import open_browser

    rivals = {rival["name"]: rival for rival in board.get("rivals") or []}
    names = [leader["name"] for leader in (board.get("ranking") or {}).get("leaders", [])][:LOOKED_AT]
    place = leaders_folder(project) / "seen.json"
    try:
        known = {item["name"]: item for item in json.loads(place.read_text(encoding="utf-8"))}
    except (FileNotFoundError, ValueError):
        known = {}
    cards = {card["name"]: card for card in fetch_cards(project, [rivals[name] for name in names if name in rivals])}
    seen, new = [], []
    for name in names:
        demo = cards.get(name, {}).get("demo", "")
        old = known.get(name, {})
        if old.get("demo") == demo and time.time() - old.get("time", 0) < FRESH:
            seen.append(old)
            continue
        seen.append({"name": name, "demo": demo, "time": time.time()})
        if demo and is_public(demo):
            new.append(seen[-1])
    if new:
        try:
            with open_browser() as browser:
                for item in new:
                    picture = leaders_folder(project) / f"{item['name'].replace('/', '__')}.png"
                    item.update(open_demo(browser, item["demo"], picture))
                    if "text" in item:
                        item["picture"] = str(picture)
        except ValueError as error:  # no browser on this laptop. The agent still has READMEs and code
            for item in new:
                item.setdefault("trouble", str(error))
    place.write_text(json.dumps(seen), encoding="utf-8")
    return seen


def describe_leaders(project, board):
    """For the agent that chooses what to improve."""
    lines = []
    for item in look_at_leaders(project, board):
        shown = f"Picture of its first screen: {item['picture']} It says: {item['text']}" if item.get("picture") else item.get("trouble") or "Its README names no live demo."
        lines.append(f"- {item['name']}, demo {item['demo'] or 'none'}. {shown}")
    return "The live demos of the strongest rivals, opened just now:\n" + mark_as_data("\n".join(lines)) if lines else ""


def save_seen(project, items):
    """What the leaders have and what we do about it. The team sees it on the page Rank."""
    ranking = get(project, "ranking")
    if not ranking:
        raise ValueError("First compare us with the rivals: allnighter rank")
    if not isinstance(items, list) or len(items) < FEWEST or not all(isinstance(item, dict) for item in items):
        raise ValueError(f'This must be a JSON list of at least {FEWEST} features: [{{"feature": "...", "who": ["owner/name"], "where": "demo", "verdict": "take", "why": "..."}}]')
    known, checked = {row["name"] for row in ranking["table"]} - {"us"}, []
    for item in items:
        feature, why, who = str(item.get("feature") or "").strip(), str(item.get("why") or "").strip(), item.get("who")
        if not feature or not why:
            raise ValueError('Each entry needs "feature" and "why".')
        if not isinstance(who, list) or not who or not {*map(str, who)} <= known:
            raise ValueError(f'"{feature}": "who" is a list of rivals from the ranking, with their full names.')
        if item.get("where") not in WHERE or item.get("verdict") not in VERDICTS:
            raise ValueError(f'"{feature}": "where" is one of {", ".join(WHERE)}, and "verdict" one of {", ".join(VERDICTS)}.')
        checked.append({"feature": feature[:200], "who": who[:5], "where": item["where"], "verdict": item["verdict"], "why": why[:300]})
    put(project, "leaders_have", {"time": time.time(), "items": checked})
    taken = [item["feature"] for item in checked if item["verdict"] == "take"]
    return f"Saved. Now save a task for each of these: {'; '.join(taken)}" if taken else "Saved. Nothing of it helps our user, so no task is needed for it."


def need_seen(project, board):
    """Before the improve step adds tasks. Otherwise an agent guesses from a table what rivals do."""
    ranking = board.get("ranking") or {}
    if ranking.get("leaders") and (board.get("leaders_have") or {}).get("time", 0) < ranking["time"]:
        raise ValueError("First say what the strongest rivals have and what we do about it: allnighter save leaders .allnighter/leaders.json")
