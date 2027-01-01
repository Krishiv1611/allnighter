"""Everybody who entered, from lists of entries. Only the organiser's own list can be complete.

Three kinds are understood:
- a GitHub repository where each entry is an issue, a pull request or a fork,
- a gallery on the web, if the site lets programs read it,
- a file: a gallery that a person saved or copied, or what an agent found with its web search.

Teams also write posts about their project on dev.to, with the hackathon's name as the tag.

An entry is {"name", "repo": "owner/name" or "", "page", "description"}, and "track" if the list tells it.
"""
import html
import json
import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from allnighter.github import ask
from allnighter.settings import write_file
from allnighter.sources import BROWSER, download, is_page

FEWEST = 5  # fewer links to different projects aren't a list
OWN_SHARE = 0.08  # of all issues link to their author's own project. Entry lists have 12% to 75%, normal projects at most 4%
MAX_ISSUE_PAGES = 20  # of 100 issues each
MAX_PAGES = 40  # of a gallery
MAX_PROJECTS = 600  # pages of single projects that we open
POST_SECONDS = 45  # in one scan. dev.to answers about one question a second, and the next scan goes on from there
REPO = re.compile(r"github\.com/([\w-]+)/([\w.-]+)")
NOT_PEOPLE = {"orgs", "features", "marketplace", "user-attachments", "sponsors", "topics", "settings", "apps", "about", "login", "signup", "search", "collections", "site"}
CLOSED = "doesn't let programs read it. Open it in your browser, copy everything, and paste it into the app on the page Research. Or save it, and run: allnighter scan --from <that file>"
GALLERY = re.compile(r"galler|showcase|project|submission|software|entr(?:y|ies)|buidl|\bapps?\b", re.I)


def find_repos(text, leave_out=()):
    """The GitHub projects that a text links to, in their order. `leave_out` are owners or whole projects."""
    names = dict.fromkeys(f"{owner}/{re.sub(r'(?:[.]git)?[.]*$', '', name)}" for owner, name in REPO.findall(text or ""))
    return [name for name in names if not {name.lower(), name.split("/")[0].lower()} & {*NOT_PEOPLE, *leave_out} and not name.endswith("/")]


# ---------- A list on GitHub ----------

def find_github_lists(addresses):
    """Repositories behind the hackathon's own links. microsoft.github.io/RAG_Hack is the page of microsoft/RAG_Hack."""
    pages = [re.search(r"//([\w-]+)\.github\.io/([\w.-]+)", address) for address in addresses]
    return list(dict.fromkeys([*find_repos(" ".join(addresses)), *[f"{page[1]}/{page[2]}" for page in pages if page]]))


def read_github_list(project, workers, name, since):
    """Entries that people handed in here since then: one for each issue or pull request, or else the forks that somebody worked on."""
    def read_page(kind, number):
        return ask(project, f"repos/{name}/{kind}&per_page=100&page={number}") or []

    def read_pages(kind):
        items = []
        for first in range(1, MAX_ISSUE_PAGES, 5):
            pages = list(workers.map(lambda number: read_page(kind, number), range(first, first + 5)))
            items += [item for page in pages for item in page]
            if len(pages[-1]) < 100:
                break
        return items

    issues = [issue for issue in read_pages("issues?state=all") if issue["created_at"] >= since]
    links = {issue["number"]: find_repos(issue["body"], {name.split("/")[0].lower()}) for issue in issues}
    often = Counter(link.lower() for found in links.values() for link in found)
    samples = {link for link, count in often.items() if count > max(3, len(issues) / 20)}  # in every form, such as a template
    entries, own_count = {}, 0
    for issue in issues:
        found = [link for link in links[issue["number"]] if link.lower() not in samples]
        own = [link for link in found if link.split("/")[0].lower() == (issue["user"] or {}).get("login", "").lower()]
        own_count += bool(own)
        if found:
            title = re.sub(r"^\W*(?:project|submission|entry)\b[\s:\]-]*", "", issue["title"], flags=re.I).strip()
            entries[(own or found)[0].lower()] = {"name": title or found[0], "repo": (own or found)[0], "page": issue["html_url"], "description": ""}
    if own_count >= max(FEWEST, OWN_SHARE * len(issues)):
        return list(entries.values())
    forks = [fork for fork in read_pages("forks?sort=newest") if is_worked_on(fork["created_at"], fork["pushed_at"])]
    if len(forks) >= FEWEST:
        return [{"name": fork["name"], "repo": fork["full_name"], "page": fork["html_url"], "description": fork["description"] or ""} for fork in forks]
    return []


def is_worked_on(created, pushed):
    """A copy that nobody touched keeps the original's last change, which is older than the copy."""
    created, pushed = [datetime.fromisoformat(moment.replace("Z", "+00:00")) for moment in (created, pushed)]
    return pushed > created + timedelta(minutes=10)


# ---------- A gallery on the web, or a page from it ----------

class LinkReader(HTMLParser):
    """Collect each link with the texts inside it: in a gallery, those are a project's name and what it does."""

    def __init__(self):
        super().__init__()
        self.links, self.open = [], False

    def handle_starttag(self, tag, attributes):
        if tag == "a":
            self.links.append((dict(attributes).get("href") or "", []))
            self.open = True

    def handle_endtag(self, tag):
        if tag == "a":
            self.open = False

    def handle_data(self, data):
        if self.open and data.strip():
            self.links[-1][1].append(" ".join(data.split()))


def read_links(page, address):
    """Return [(whole address, texts)] of the page's links."""
    reader = LinkReader()
    reader.feed(page)
    saved_from = re.search(r"saved from url=\(\d+\)(\S+)", page)  # a browser writes this into a page that it saves
    base = address or (saved_from[1] if saved_from else "")
    return [(urljoin(base, link), texts) for link, texts in reader.links if link and not link.startswith(("#", "javascript:", "mailto:"))]


def find_family(links, fewest=FEWEST):
    """The links to single projects: the biggest group with the same folder, such as /showcase/... Returns {address: texts}."""
    families = defaultdict(dict)
    for link, texts in links:
        parts = urlparse(link)
        folders = parts.path.strip("/").split("/")
        if parts.scheme in ("http", "https") and len(folders) > 1 and folders[-1] and texts and parts.netloc != "github.com":
            families[(parts.netloc, *folders[:-1])].setdefault(link.split("?")[0].split("#")[0], texts)
    named = {folder: family for folder, family in families.items() if any(GALLERY.search(part) for part in folder[1:])}
    best = max(named.values(), key=len, default={})
    return best if len(best) >= fewest else {}


def make_entry(texts, link):
    name, *others = texts
    repo = (find_repos(link) or [""])[0]
    return {"name": name[:100], "repo": repo, "page": "" if repo else link, "description": " ".join(others)[:200]}


def may_read(address, rules={}):  # noqa: B006 (it remembers each site's rules)
    """Sites say in robots.txt what programs may read."""
    site = "{0.scheme}://{0.netloc}".format(urlparse(address))
    if site not in rules:
        rules[site] = RobotFileParser()
        try:
            rules[site].parse(download(f"{site}/robots.txt").text.splitlines())
        except ValueError:
            rules[site].parse([])  # no rules
    return rules[site].can_fetch("Allnighter", address)


def get_page(address):
    if not may_read(address):
        raise ValueError(CLOSED)
    try:
        answer = download(address)
    except ValueError as error:
        raise ValueError(CLOSED if "programs" in str(error) else str(error))
    if not is_page(answer):
        raise ValueError("isn't a web page.")
    return answer.text


def get_meta(page, name):
    found = re.search(rf'<meta[^>]*(?:name|property)="{name}"[^>]*content="([^"]*)"', page) or re.search(rf'<meta[^>]*content="([^"]*)"[^>]*(?:name|property)="{name}"', page)
    return html.unescape(found[1]).strip() if found else ""


def find_track(page, tracks):
    """The only track that a project's page names, or "". A page that names all of them, such as in a menu, tells nothing."""
    named = [track for track in tracks if re.search(rf"(?<!\w){re.escape(html.escape(track, quote=False))}(?!\w)|(?<!\w){re.escape(track)}(?!\w)", page or "", re.IGNORECASE)]
    return named[0] if len(named) == 1 else ""


def read_gallery(workers, address, tracks=()):
    """Turn the gallery's pages, then open each project's own page, because the link to its code is there. tracks: names to look for on those."""
    first = get_page(address)
    links = read_links(first, address)
    repos = [(link, texts) for link, texts in links if find_repos(link)]
    if len({find_repos(link)[0].split("/")[0] for link, _ in repos}) >= FEWEST:  # the list itself links to the code
        return [make_entry(texts or [find_repos(link)[0]], link) for link, texts in repos]
    family = find_family(links)
    if not family:
        return []
    if any("page" in parse_qs(urlparse(link).query) for link, _ in links):
        for number in range(2, MAX_PAGES + 1):
            more = find_family(read_links(get_page(f"{address.split('#')[0]}{'&' if '?' in address else '?'}page={number}"), address), fewest=1)  # the last page is often short
            if not set(more) - set(family):
                break
            family = {**more, **family}

    def read_project(link):
        try:
            page = get_page(link)
        except ValueError:
            return link, None, []
        return link, page, find_repos(page)

    pages = list(workers.map(read_project, list(family)[:MAX_PROJECTS]))
    often = Counter(repo for _, _, repos in pages for repo in repos)
    entries = []
    for link, page, repos in pages:
        own = [repo for repo in repos if often[repo] <= max(1, len(pages) / 10)]  # not the site's own project at the bottom of each page
        entry = make_entry(family[link], link)
        title = re.split(r"\s[|·–—]\s", get_meta(page or "", "og:title"))[0].strip("’'\" ")
        entries.append({**entry, "name": title or entry["name"], "repo": own[0] if own else "", "description": (get_meta(page or "", "og:description") or entry["description"])[:200], "track": find_track(page, tracks)})
    if sum(bool(entry["track"]) for entry in entries) < len(entries) / 2:  # the gallery shows no tracks, and a few pages only use the same word, such as "health"
        return [{**entry, "track": ""} for entry in entries]
    return entries


# ---------- Posts ----------

def read_posts(project, tags, since):
    """What teams wrote on dev.to: [{"name", "repos", "page", "description"}]. Posts that we know already aren't read again."""
    path = Path(project) / ".allnighter" / "posts.json"
    known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    stop = time.time() + POST_SECONDS

    def ask_dev(address, **options):
        for wait in (0, 5, 10):
            time.sleep(wait)
            answer = httpx.get(f"https://dev.to/api/articles{address}", params=options, headers=BROWSER, timeout=20)
            if answer.status_code != 429:  # 429: we asked too fast
                break
        answer.raise_for_status()
        return answer.json()

    try:
        posts = {str(post["id"]): post for tag in tags for post in ask_dev("", tag=tag, per_page=1000) if post["published_at"] >= since}
        for post_id in posts:
            if post_id in known or time.time() > stop:
                continue
            time.sleep(1)
            post = ask_dev(f"/{post_id}")
            known[post_id] = {"name": post["title"][:100], "repos": find_repos(post.get("body_markdown"))[:8], "page": post["url"], "description": (post["description"] or "")[:200]}
    except (httpx.HTTPError, ValueError):
        pass  # what we have so far is still useful
    else:
        if left := len(posts.keys() - known.keys()):
            print(f"  {left} posts on dev.to are still to read. The next scan goes on from there.", flush=True)
    write_file(path, json.dumps(known))
    return [post for post in known.values() if post["repos"]]


# ---------- A file ----------

def read_file(text):
    """A gallery's page that a person saved or copied, or lines such as: name | link | what it does | track: its track."""
    if re.search(r"<a\s", text, re.I):
        links = read_links(text, "")
        family = find_family(links, fewest=1)  # a person says that this is a list, even if it's short
        repos = {link: texts or [find_repos(link)[0]] for link, texts in links if find_repos(link)}
        return [make_entry(texts, link) for link, texts in {**family, **repos}.items()]
    entries = []
    for line in text.splitlines():
        link = re.search(r"https?://[^\s|)>\]]+", line)
        if link:
            line, _, track = line.partition("| track:")
            name, what = [part.strip(" |-*:([<\t") for part in (line[:link.start()], line[link.end():].lstrip(")>]"))]
            entries.append({**make_entry([name or link[0], *([what] if what else [])], link[0]), "track": track.strip(" |")})
    return entries


def read_list(project, workers, place, since, tracks=()):
    """Read any list: a link, a file, or a GitHub repository such as owner/name."""
    repo = find_github_lists([place]) or ([place] if re.fullmatch(r"[\w-]+/[\w.-]+", place) and not Path(place).exists() else [])
    if repo:
        return read_github_list(project, workers, repo[0], since)
    if re.match(r"https?://", place):
        return read_gallery(workers, place, tracks)
    if not Path(place).is_file():
        raise ValueError(f"{place} isn't a link, a file or a GitHub project such as owner/name.")
    return read_file(Path(place).read_text(encoding="utf-8", errors="replace"))
