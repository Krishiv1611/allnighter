"""Did the organisers change their pages since we read them?

A new deadline or rule often appears in the middle of a hackathon, and nobody reads the page twice.
Python compares the pages with our saved copies, which costs no tokens. If something that matters is
new, the step "reread" becomes due, and an agent corrects the brief.
"""
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from allnighter.board import get, put
from allnighter.dates import get_last_date
from allnighter.hackathon import HOUR
from allnighter.sources import MAX_TEXT, download, is_page, read_html, simplify, sources_folder

LOOK_EVERY = HOUR
MATTERS = re.compile(r"deadline|extend|postpon|\brules?\b|\bmust\b|requir|eligib|disqualif|judg|criteri|weight|prize|submi|sponsor|credit|\bvideo\b|\bAI\b", re.IGNORECASE)
# Such lines change every hour and say nothing: "3 days left to submit", "1,204 participants".
ALWAYS_NEW = re.compile(r"\d\W*(?:\w+\W+){0,2}(?:left|to go|remaining|ago|participants?|registered|registrations|joined|submissions|projects|views|likes|followers)\b", re.IGNORECASE)
MOST_LINES = 8


def read_copy(path):
    """Returns (the address it came from, the lines that we saved)."""
    first, _, text = path.read_text(encoding="utf-8").partition("\n")
    return first.removeprefix("Source: ").strip(), text.strip().splitlines()


def read_page(address):
    """The page's lines now, or None if nobody can say. A page that is away has not changed."""
    try:
        answer = download(address)
    except ValueError:
        return None
    return read_html(answer.text)[0] if is_page(answer) else None


def list_quotes(brief):
    """What every step relies on, as (what it is, the exact words)."""
    quotes = [("the deadline", brief.get("deadline_quote")), *((item["name"], item.get("quote")) for item in brief["criteria"])]
    return [(name, simplify(quote)) for name, quote in quotes if quote and simplify(quote)]


def look_again(project):
    """Compare every saved page with the page of today. Returns what is new, or None."""
    brief, copies = get(project, "brief"), {}
    for path in sources_folder(project).glob("*.txt"):
        address, lines = read_copy(path)
        if re.match(r"https?://", address):
            copies[path] = (address, lines)
    put(project, "rules_seen", time.time())
    if not copies:
        return None
    with ThreadPoolExecutor(6) as workers:
        pages = dict(zip(copies, workers.map(lambda copy: read_page(copy[0]), copies.values())))

    known = {line for _, lines in copies.values() for line in lines}  # together, because a menu is saved only once
    before = simplify(" ".join(line for _, lines in copies.values() for line in lines))
    now = simplify(" ".join(line for path, (_, lines) in copies.items() for line in (lines if pages[path] is None else pages[path])))
    lost = [name for name, quote in list_quotes(brief) if quote in before and quote not in now]
    is_whole = {path: len("\n".join(lines)) < MAX_TEXT - 100 for path, (_, lines) in copies.items()}  # the rest of a cut page would look new
    new = [
        line for path, lines in pages.items() if lines and is_whole[path]
        for line in lines if line not in known and MATTERS.search(line) and not ALWAYS_NEW.search(line)
    ]
    for path, lines in pages.items():
        if lines and (lost or new) and is_whole[path]:
            path.write_text(f"Source: {copies[path][0]}\n\n" + "\n".join(lines)[:MAX_TEXT] + "\n", encoding="utf-8")  # so the same news comes only once
    if not lost and not new:
        return None
    earlier = get(project, "rules_changed") or {"new": [], "lost": []}
    changed = {"new": list(dict.fromkeys([*earlier["new"], *(line[:300] for line in new)]))[:MOST_LINES], "lost": sorted({*earlier["lost"], *lost}), "time": time.time()}
    put(project, "rules_changed", changed)
    return changed


def look_if_old(project):
    """Once an hour, on the laptop that saved the pages."""
    brief = get(project, "brief")
    if not brief or time.time() > get_last_date(brief) or time.time() - get(project, "rules_seen", 0) < LOOK_EVERY or not any(sources_folder(Path(project)).glob("*.txt")):
        return None
    return look_again(project)


def describe_change(changed):
    parts = [f"gone or changed on the page: {', '.join(changed['lost'])}"] if changed["lost"] else []
    return "; ".join(parts + [f'new: "{line}"' for line in changed["new"]])
