"""`allnighter read`: turn the hackathon's pages into short text files.

Agents then read a few thousand words instead of whole web pages. Lines that
repeat on every page, such as menus, are kept only once.
"""
import re
import shutil
from datetime import datetime
from html.parser import HTMLParser
from itertools import dropwhile
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

from allnighter.board import get, put

HELPFUL = re.compile(r"rule|judg|criteria|faq|prize|resource|schedule|track|timeline|requirement|detail|theme|challenge", re.I)
MOST_HELPFUL = re.compile(r"rule|judg|criteria|requirement|prize|track", re.I)
READ_AT_MOST = 100_000  # characters that an agent reads in full, about 25,000 tokens. It only searches the rest
MAX_LINKS = 8  # more pages from the same site
LISTS = re.compile(r"github\.com/[\w-]+/[\w.-]+|\.github\.io/[\w.-]+|galler|showcase|submission|/projects?\b", re.I)  # all entries may be there
KEPT_LINKS = 30
BROWSER = {"User-Agent": "Mozilla/5.0 (compatible; Allnighter)"}
MAX_TEXT = 60_000  # characters of one page
# Hours from UTC. PT and ET change with the season.
ZONES = {
    "UTC": [0], "GMT": [0], "PST": [-8], "PDT": [-7], "PT": [-8, -7], "MST": [-7], "MDT": [-6], "CST": [-6, 8], "CDT": [-5], "EST": [-5], "EDT": [-4],
    "ET": [-5, -4], "CET": [1], "CEST": [2], "BST": [1], "IST": [5.5], "SGT": [8], "JST": [9], "AEST": [10], "AEDT": [11],
}
TOO_SHORT = 400  # characters. Such a page is probably filled in by JavaScript
SKIPPED_TAGS = {"script", "style", "noscript", "svg", "template"}
BLOCK_TAGS = {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "section", "table", "ul", "ol", "dt", "dd"}


PLACE = re.compile(r"[\w-]+(\.[\w-]+)+(:\d+)?([/?#]\S*)?")  # an address as people type it: kiro.dev/hack
NO_ANSWER = (httpx.HTTPError, httpx.InvalidURL, UnicodeError)  # also "http://localhost:PORT", which is no address at all


class PageReader(HTMLParser):
    """Collect the visible text and the links of a page."""

    def __init__(self):
        super().__init__()
        self.text, self.links, self.skipping = [], [], 0

    def handle_starttag(self, tag, attributes):
        if tag in SKIPPED_TAGS:
            self.skipping += 1
        if tag in BLOCK_TAGS:
            self.text.append("\n")
        if tag in ("td", "th"):
            self.text.append(" ")  # otherwise "Impact" and "40%" become one word
        if tag == "a":
            self.links.append(dict(attributes).get("href") or "")

    def handle_endtag(self, tag):
        if tag in SKIPPED_TAGS:
            self.skipping = max(0, self.skipping - 1)
        if tag in BLOCK_TAGS:
            self.text.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.text.append(data)


def complete_link(text):
    """What a person typed, as a link. Many leave out its beginning."""
    text = text.strip()
    if re.match(r"https?://\S+$", text):
        return text
    if PLACE.fullmatch(text):
        return f"https://{text}"
    raise ValueError("A link starts with https://")


def read_html(html):
    """Return (the page's lines, its links)."""
    reader = PageReader()
    reader.feed(html)
    lines = [" ".join(line.split()) for line in "".join(reader.text).split("\n")]
    return [line for line in lines if line], reader.links


def find_helpful_links(address, links):
    """Pages of the same site that probably hold rules, prizes or judging."""
    found = []
    for link in links:
        full = urljoin(address, link).split("#")[0]
        same_site = urlparse(full).netloc.removeprefix("www.") == urlparse(address).netloc.removeprefix("www.")
        if same_site and full != address and HELPFUL.search(urlparse(full).path) and full not in found:
            found.append(full)
    return sorted(found, key=lambda link: not MOST_HELPFUL.search(urlparse(link).path))[:MAX_LINKS]


def download(address):
    """Return the answer. A blocked or missing page becomes a ValueError that says what to do."""
    save_it = "Open it in your browser, copy its text, and paste it in the app, under the link. Or save it, then run: allnighter read <that file>"
    try:
        answer = httpx.get(address, timeout=30, follow_redirects=True, headers=BROWSER)
    except NO_ANSWER as error:
        raise ValueError(f"couldn't be reached ({type(error).__name__}). {save_it}")
    if answer.status_code in (401, 403, 429) or "<title>Just a moment" in answer.text[:2000]:
        raise ValueError(f"doesn't let programs read it. {save_it}")
    if answer.status_code >= 400:
        raise ValueError(f"answered {answer.status_code}. Check the link.")
    return answer


def is_page(answer):
    kind = answer.headers.get("content-type", "text/html")
    return kind.startswith("text/") or "html" in kind


def sources_folder(project):
    return Path(project) / ".allnighter" / "sources"


def has_sources(project):
    return any(sources_folder(project).glob("*"))


def find_place(project, slug, origin):
    """A file of its own for each page. Two addresses can differ only in what this name leaves out, such as ?tab=rules."""
    number, path = 1, sources_folder(project) / f"{slug}.txt"
    while path.exists() and path.read_text(encoding="utf-8").splitlines()[:1] != [f"Source: {origin}"]:
        number += 1
        path = sources_folder(project) / f"{slug}-{number}.txt"
    return path


def save_text(project, name, origin, lines, seen):
    """Save the page without the menu at its start and end that an earlier page had too. Returns the file and its size.

    Between them every line stays, because "30%" or a date can stand on two pages and mean something on both.
    """
    new = list(dropwhile(seen.__contains__, lines))
    new = list(dropwhile(seen.__contains__, reversed(new)))[::-1]
    seen.update(new)
    text = "\n".join(new)
    if len(text) > MAX_TEXT:
        print(f"  This page is longer than {MAX_TEXT:,} characters, and the rest is cut. Search the page itself for more: {origin}")
        text = text[:MAX_TEXT]
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[-60:] or "page"
    path = find_place(project, slug, origin)
    path.write_text(f"Source: {origin}\n\n{text}\n", encoding="utf-8")
    return path, len(text)


def read_sources(project, places):
    """Read links and files. Prints one line for each, and returns how many worked."""
    sources_folder(project).mkdir(parents=True, exist_ok=True)
    seen, worked, total, lists = set(), 0, 0, get(project, "links", [])
    waiting = [(place, True) for place in places]  # True: also follow this page's helpful links
    done = set()
    while waiting:
        place, follow = waiting.pop(0)
        if place in done:
            continue
        done.add(place)
        try:
            if re.match(r"https?://", place):
                answer = download(place)
                if not is_page(answer):  # often a PDF with the rules
                    copy = sources_folder(project) / (re.sub(r"[^\w.-]+", "-", urlparse(place).path.split("/")[-1])[-60:] or "file")
                    copy.write_bytes(answer.content)
                    print(f"  {copy}  (READ: open this file yourself)")
                    worked += 1
                    continue
                address = str(answer.url)  # a page can send us on, for example to www
                lines, links = read_html(answer.text)
                lists += [urljoin(address, link) for link in links if LISTS.search(link)]
                if follow:
                    waiting += [(link, False) for link in find_helpful_links(address, links)]
                name = urlparse(address).netloc + urlparse(address).path
            else:
                path = Path(place)
                if not path.is_file():
                    raise ValueError("isn't a file or a link")
                if path.suffix.lower() not in (".html", ".htm", ".txt", ".md"):
                    copy = shutil.copy(path, sources_folder(project) / path.name)
                    print(f"  {copy}  (READ: open this file yourself)")
                    worked += 1
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                lines = read_html(text)[0] if path.suffix.lower().startswith(".htm") else text.splitlines()
                name = path.name
            saved, size = save_text(project, name, place, lines, seen)
            worked += 1
            total += size
            note = "READ" if total <= READ_AT_MOST or worked == 1 else "ONLY SEARCH"
            if size < TOO_SHORT and follow and place.startswith("http"):
                note += ", but almost empty: open this page in a browser instead"
            print(f"  {saved}  about {size // 4} tokens  {note}")
        except ValueError as error:
            print(f"  {place} {error}")
    if lists:
        put(project, "links", list(dict.fromkeys(lists))[:KEPT_LINKS])  # the scan looks for rivals there
    return worked


def simplify(text):
    return re.sub(r"\W+", " ", text).lower().strip()


def find_missing_quotes(project, brief):
    """What the brief says without a source that contains it. An agent may have made it up."""
    texts = [path.read_text(encoding="utf-8") for path in sources_folder(project).glob("*.txt")]

    everything = simplify(" ".join(texts))
    quotes = [("the deadline", brief.get("deadline_quote"))] + [(criterion["name"], criterion.get("quote")) for criterion in brief["criteria"]]
    missing = [f'{name}: "{quote}"' if quote else f"{name} (no quote given)" for name, quote in quotes if not quote or simplify(quote) not in everything]
    if missing and any(path.suffix not in (".txt", ".html", ".htm") for path in sources_folder(project).glob("*")):
        missing.append("some sources are PDFs or pictures, which Python can't read. Compare these quotes with them yourself")
    return missing + find_contradictions(brief)


def find_contradictions(brief):
    """The quotes are right, but does the brief say the same? A wrong weight or time zone spoils every step after this one."""
    found, criteria = [], brief["criteria"]
    if len({criterion["weight"] for criterion in criteria}) > 1:
        found += [
            f'{item["name"]}: its weight is {item["weight"]:g}, but its quote doesn\'t say that: "{item["quote"]}"' for item in criteria
            if item.get("quote") and not re.search(rf"(?<![\d.]){item['weight']:g}(?![\d.]*\d)", item["quote"])
        ]
    quote, hours = str(brief.get("deadline_quote") or ""), datetime.fromisoformat(brief["deadline"]).utcoffset().total_seconds() / 3600
    zones = {name: offsets for name, offsets in ZONES.items() if re.search(rf"\b{name}\b", quote)}
    if zones and not any(hours in offsets for offsets in zones.values()):
        found.append(f'the deadline has the time zone {hours:+g} h, but its quote says {", ".join(zones)}: "{quote}". Was it converted correctly?')
    return found
