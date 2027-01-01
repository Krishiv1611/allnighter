"""Everything in a hackathon that has a date of its own, beside the one deadline.

Many have rounds: slides by Thursday, a prototype a week later, a live final after that. Some forbid code from
before the start, or teams of our size. The hook uses this file, so it needs only Python's standard library.
"""
import re
import time
from contextlib import suppress
from datetime import datetime

HOUR = 60 * 60
FILES = {"pdf": (".pdf",), "pptx": (".pptx",), "slides": (".pdf", ".pptx"), "docx": (".docx",), "notebook": (".ipynb",)}  # what we can make and check
PAPER = re.compile(r"\b(?:pdf|pptx?|slides?|slide deck|pitch deck|deck|powerpoint)\b", re.IGNORECASE)
FORBIDDEN = re.compile(r"\b(?:no|not|without|never)\b", re.IGNORECASE)
NEAR = 24 * HOUR


# ---------- Reading what an agent saved ----------

def read_date(text, name):
    try:
        date = datetime.fromisoformat(str(text))
    except ValueError:
        raise ValueError(f"{name}: write the date like this: 2027-01-30T18:00:00+05:30, or leave it empty if the page names none.")
    if date.tzinfo is None:
        raise ValueError(f"{name}: the date needs its time zone, for example +05:30.")
    return date.timestamp()


def check_dates(brief):
    """Returns the brief with each date as a number, too."""
    hand_ins = brief.get("hand_ins") or []
    if not isinstance(hand_ins, list) or not all(isinstance(item, dict) and str(item.get("what") or "").strip() for item in hand_ins):
        raise ValueError('"hand_ins" must be a list like this: [{"what": "Slides for round 1", "until": "2027-01-20T23:59:00+05:30", "form": "pdf", "most_pages": 10}]')
    checked = []
    for item in hand_ins:
        if item.get("form", "") not in ("", "link", "form", *FILES):
            raise ValueError(f'{item["what"]}: "form" is one of: {", ".join(FILES)}, link, form')
        checked.append({**item, "due": read_date(item["until"], item["what"]) if item.get("until") else 0})
    size = brief.get("team_size") or []
    if size and not (isinstance(size, list) and len(size) == 2 and all(isinstance(number, int) and number > 0 for number in size) and size[0] <= size[1]):
        raise ValueError('"team_size" is the smallest and the largest team that may enter, such as [1, 4]')
    final = brief.get("final") or {}
    if final:
        if not isinstance(final, dict) or not final.get("when"):
            raise ValueError('"final" must say when: {"when": "2027-02-10T10:00:00+05:30", "how": "10 minutes live, then questions"}')
        final = {**final, "time": read_date(final["when"], "The final")}
    return {**brief, "hand_ins": checked, "final": final}


# ---------- What is due ----------

def get_begin(brief):
    """When the hackathon itself begins, or 0 if we don't know."""
    if not brief.get("begins"):
        return 0
    begin = datetime.fromisoformat(brief["begins"])
    return (begin if begin.tzinfo else begin.replace(tzinfo=datetime.fromisoformat(brief["deadline"]).tzinfo)).timestamp()


def is_early(board):
    """True before the start, unless a person read the rules and says that code is allowed already."""
    brief = board.get("brief") or {}
    return get_begin(brief) > time.time() and not board.get("early_allowed") if brief.get("deadline") else False


def is_final_ahead(brief):
    return ((brief or {}).get("final") or {}).get("time", 0) > time.time()


def get_last_date(brief):
    """After this moment nothing of this hackathon can change for us any more."""
    return max([brief["deadline_time"], (brief.get("final") or {}).get("time", 0), *(item.get("due", 0) for item in brief.get("hand_ins") or [])])


def name_paper(what):
    return re.sub(r"[^a-z0-9]+", "-", str(what).lower()).strip("-")[:50] or "paper"


def list_papers(board, is_end=False, is_missing=lambda board, key: key not in board):
    """Files that we must hand in and that nobody has made yet, the next date first. One with its own date is due in the last part of the time
    before it, because slides about a product need a product. One without waits for the end."""
    brief, now, found = board.get("brief") or {}, time.time(), []
    if "idea" not in board and "ours" not in board:
        return []
    for item in brief.get("hand_ins") or []:
        if item.get("form") not in FILES or not is_missing(board, f"paper/{name_paper(item['what'])}"):
            continue
        due = item.get("due") or brief["deadline_time"]
        begin = due - min(48 * HOUR, max(2 * HOUR, (due - max(brief["started"], get_begin(brief))) / 5))
        if now < due and (is_end or item.get("due") and item["due"] < brief["deadline_time"] - HOUR and now >= begin):
            found.append({**item, "due": due})
    return sorted(found, key=lambda item: item["due"])


def format_date(moment):
    return time.strftime("%a %d %b, %H:%M", time.localtime(moment))


MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
UNTIL = re.compile(rf"\b(\d{{1,2}})\s+({'|'.join(MONTHS)})[a-z]*\.?,?\s+(\d{{1,2}}):(\d\d)", re.IGNORECASE)


def read_until(text, near):
    """The moment that "Fri 01 Jan, 23:00" means, or 0. near: a moment of this hackathon, because such a date has no year."""
    if not (found := UNTIL.search(str(text or ""))):
        return 0
    day, month, hour, minute = int(found[1]), MONTHS.index(found[2].lower()) + 1, int(found[3]), int(found[4])
    moments = []
    for year in range(datetime.fromtimestamp(near).year - 1, datetime.fromtimestamp(near).year + 2):
        with suppress(ValueError):  # 31 Feb, or 25:00
            moments.append(datetime(year, month, day, hour, minute).timestamp())
    return min(moments, key=lambda moment: abs(moment - near), default=0)


def describe_due(due):
    """How a person hears about a date: louder when it's near, and honest when it's over."""
    left = due - time.time()
    if left <= 0:
        return f"THIS DATE HAS PASSED ({format_date(due)}). If it isn't done, write to the organisers now"
    if left < NEAR:
        return f"ONLY {left / HOUR:.1f} HOURS LEFT, until {format_date(due)}"
    return f"Until: {format_date(due)}"


def needs_file(rule):
    return bool(PAPER.search(rule)) and not FORBIDDEN.search(rule)
