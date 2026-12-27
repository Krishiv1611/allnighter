"""`allnighter read`: turn the hackathon's pages into short text files.

Agents then read a few thousand words instead of whole web pages. Lines that
repeat on every page, such as menus, are kept only once.
"""
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

HELPFUL = re.compile(r"rule|judg|criteria|faq|prize|resource|schedule|track|timeline|requirement|detail|theme|challenge", re.I)
MOST_HELPFUL = re.compile(r"rule|judg|criteria|requirement|prize|track", re.I)
READ_AT_MOST = 100_000  # characters that an agent reads in full, about 25,000 tokens. It only searches the rest
MAX_LINKS = 8  # more pages from the same site
MAX_TEXT = 60_000  # characters of one page
TOO_SHORT = 400  # characters. Such a page is probably filled in by JavaScript
SKIPPED_TAGS = {"script", "style", "noscript", "svg", "template"}
BLOCK_TAGS = {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "section", "table", "ul", "ol", "dt", "dd"}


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
    save_it = "Open it in your browser, save it as HTML, PDF or text, then run: allnighter read <that file>"
    try:
        answer = httpx.get(address, timeout=30, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (compatible; Allnighter)"})
    except httpx.HTTPError as error:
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


def save_text(project, name, origin, lines, seen):
    """Save the lines that no earlier page had. Returns the file and its size."""
    new = [line for line in lines if line not in seen]
    seen.update(new)
    text = "\n".join(new)[:MAX_TEXT]
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[-60:] or "page"
    path = sources_folder(project) / f"{slug}.txt"
    path.write_text(f"Source: {origin}\n\n{text}\n", encoding="utf-8")
    return path, len(text)


def read_sources(project, places):
    """Read links and files. Prints one line for each, and returns how many worked."""
    sources_folder(project).mkdir(parents=True, exist_ok=True)
    seen, worked, total = set(), 0, 0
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
    return worked


def find_missing_quotes(project, brief):
    """What the brief says without a source that contains it. An agent may have made it up."""
    texts = [path.read_text(encoding="utf-8") for path in sources_folder(project).glob("*.txt")]

    def simplify(text):
        return re.sub(r"\W+", " ", text).lower().strip()

    everything = simplify(" ".join(texts))
    quotes = [("the deadline", brief.get("deadline_quote"))] + [(criterion["name"], criterion.get("quote")) for criterion in brief["criteria"]]
    return [f'{name}: "{quote}"' if quote else f"{name} (no quote given)" for name, quote in quotes if not quote or simplify(quote) not in everything]
