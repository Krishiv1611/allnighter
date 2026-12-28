"""`allnighter scan`: find everybody who takes part in this hackathon. No AI, so it costs no tokens.

Only about one entry in four mentions a hackathon on GitHub at all, so no search can find everybody.
That's why we start with lists of entries (rival_lists.py), and say how sure we are about each project:

- listed: on a list of entries, such as the organiser's or a gallery.
- named: the project itself names this hackathon and its organiser in any spelling, or its team wrote a post with the hackathon's tag.
  Many teams only write "Built on Sign-Speak IRIS 5". That counts too, if hardly any project named both before the hackathon.
- likely: it names only one of them, together with a hackathon. Many of these are something else.
- similar: it does something similar. It may not take part at all.

At the end we compare: how many of the listed entries did our own search find? That says how much it misses.
"""
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

from allnighter.board import get, list_values, put, read_board
from allnighter.competitors import SIGNALS, get_own_name
from allnighter.github import ask, ask_graph
from allnighter.hackathon import HOUR, get_phase, is_old, read_begin
from allnighter.rival_lists import FEWEST, GALLERY, find_github_lists, read_list, read_posts

SURE = ["listed", "named", "likely", "similar"]  # the surest first
PAGE = 50  # projects in one answer. With their READMEs, more take GitHub too long
WORKERS = 8
NAME_REQUESTS, ORGANISER_REQUESTS, IDEA_REQUESTS = 120, 20, 2  # at most, for one search. GitHub allows 5,000 an hour
EARLY = 14 * 24 * HOUR  # many teams make their repository before the start
SHORTEST = 600  # seconds. We don't split the time further than this
KEPT = 4000  # rivals on the board, which the whole team shares
FAMOUS = 1000  # stars. Such a project was hardly made at a hackathon, so real entries come first
MOST_LISTS = 8  # GitHub projects behind the hackathon's links that we look into
ENOUGH = 10  # listed entries with code, before we say how much our own search misses
YEAR = re.compile(r"(?:19|20)\d\d")
EVENT_WORDS = {"hackathon", "hackathons", "hack", "hacks", "hackfest", "challenge", "contest", "competition", "buildathon"}
COMMIT_PAGES = 3  # for one text
RISE = 3  # so many times more projects than before the hackathon must name its organiser and product
FACTS = """nameWithOwner description createdAt pushedAt isFork isEmpty isPrivate stargazerCount homepageUrl licenseInfo{spdxId}
 repositoryTopics(first:15){nodes{topic{name}}} readme:object(expression:"HEAD:README.md"){... on Blob{text}}"""
SEARCH = "query($words:String!){search(query:$words,type:REPOSITORY,first:%d){repositoryCount nodes{... on Repository{%s}}}}" % (PAGE, FACTS)
COUNT = "query($words:String!){search(query:$words,type:REPOSITORY,first:1){repositoryCount}}"
WHERE = "in:name,description,readme,topics"


# ---------- The hackathon's name, as people write it ----------

def split_name(name):
    """The words of a name without its year and a first "the", which many people leave out: "The RAG Hack 2026" becomes rag, hack."""
    words = [word for word in re.findall(r"[^\W_]+", name.lower()) if not YEAR.fullmatch(word)]
    return words[1:] if len(words) > 1 and words[0] == "the" else words


def get_product(brief):
    """What the hackathon is about, or "": The IRIS 5 Hackathon by Sign-Speak is about "iris 5"."""
    known = EVENT_WORDS | {*split_name(brief.get("organiser", ""))}
    return " ".join(word for word in split_name(brief["name"]) if word not in known)


def spell_name(name):
    """What to search for. For GitHub, "rag hack", raghack and "rag_hack" are different words."""
    words = split_name(name)
    if len(words) < 2:
        return [f'"{word}"' for word in words]
    spellings = [f'"{" ".join(words)}"', "".join(words), f'"{"_".join(words)}"']
    year = YEAR.search(name)
    if year and len(words) > 2:  # Smart India Hackathon 2026 is also called SIH2026 and SIH26
        short = "".join(word[0] for word in words)
        spellings += [short + year[0], short + year[0][2:]]
    return spellings


def make_pattern(names):
    """Recognises these names in any spelling, also inside a link."""
    parts = []
    for name in names:
        parts.append(r"[\W_]{0,3}".join(re.escape(word.rstrip("s")) + "s?" for word in split_name(name)))
        parts += [re.escape(short) for short in spell_name(name)[3:]]
    parts = [part for part in parts if part]
    return re.compile(rf"(?<![a-z0-9])(?:{'|'.join(parts)})(?![a-z0-9])") if parts else None


def get_names(brief):
    """The hackathon's name, its official tags, and its own part of a web address."""
    pages = [re.search(r"//([\w-]+)\.(?:devpost\.com|devfolio\.co)", source) for source in brief.get("sources", [])]
    return list(dict.fromkeys([brief["name"], *brief.get("tags", []), *[page[1].replace("-", " ") for page in pages if page]]))


# ---------- Asking GitHub ----------

def write_time(moment):
    return datetime.fromtimestamp(moment, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_new_pair(project, workers, words, first, last):
    """Do many more projects use these words than in the same time before? "gemini" with "google" doesn't say who takes part."""
    def count(part):
        return ask_graph(project, COUNT, words=f"{words} {WHERE} created:{write_time(part[0])}..{write_time(part[1])}")["search"]["repositoryCount"]

    try:
        now, before = workers.map(count, [(first, last), (2 * first - last, first)])
    except ValueError:
        return False  # GitHub is busy. The other searches still work
    return now > 0 and now >= RISE * before


def split_time(first, last, total):
    """Parts of this time that should each fit into one answer."""
    parts = min(math.ceil(total / (PAGE * 0.6)), 12, int((last - first) / SHORTEST))
    step = (last - first) / max(1, parts)
    return [(first + number * step, first + (number + 1) * step) for number in range(parts)] if parts > 1 else []


def search(project, workers, searches, first, last):
    """Return ({search: {name: facts}}, the problem that stopped us or ""). `searches` are {words: how many requests at most}.

    One answer holds few projects, so a busy time is split until everything fits, or until the requests are used up.
    """
    found, left, problem = {words: {} for words in searches}, {words: most - 1 for words, most in searches.items()}, ""
    waiting = [(words, first, last) for words in searches]

    def look(part):
        words, begin, end = part
        try:
            return ask_graph(project, SEARCH, words=f"{words} {WHERE} created:{write_time(begin)}..{write_time(end)}")["search"]
        except ValueError as error:
            return error

    while waiting:
        done, waiting = waiting, []
        for (words, begin, end), answer in zip(done, workers.map(look, done)):
            if isinstance(answer, ValueError):
                problem = str(answer)
                continue
            found[words].update((item["nameWithOwner"], item) for item in answer["nodes"] if item)
            if answer["repositoryCount"] > PAGE and left[words] > 0:
                parts = split_time(begin, end, answer["repositoryCount"])
                if len(parts) > left[words] and searches[words] > IDEA_REQUESTS:
                    print(f"  More projects match {words} than we can read. The newest come first.", flush=True)
                parts = parts[-left[words]:]
                left[words] -= len(parts)
                waiting += [(words, *part) for part in parts]
    return found, problem


def search_commits(project, texts, first):
    """Projects whose commit messages use one of these texts: {name in small letters: name}.

    It knows nothing of the search through READMEs, so it also shows how much that one misses.
    """
    names = {}
    for text in texts:
        for page in range(1, COMMIT_PAGES + 1):
            words = quote(f"{text} committer-date:>{write_time(first)[:10]}")
            try:
                commits = ask(project, f"search/commits?q={words}&per_page=100&page={page}")["items"]
            except ValueError:
                return names  # GitHub allows only a few of these searches in a minute
            names.update((commit["repository"]["full_name"].lower(), commit["repository"]["full_name"]) for commit in commits)
            if len(commits) < 100:
                break
    return names


def look_up(project, workers, names):
    """Return {name in small letters: facts} for projects whose names we know. Private and deleted ones are missing."""
    def ask_group(group):
        parts = " ".join(f"p{number}:repository(owner:{json.dumps(name.split('/')[0])},name:{json.dumps(name.split('/')[1])}){{{FACTS}}}" for number, name in enumerate(group))
        try:
            answer = ask_graph(project, f"query{{{parts}}}")
        except ValueError:
            return {}
        return {name.lower(): answer[f"p{number}"] for number, name in enumerate(group) if answer.get(f"p{number}")}

    found = {}
    for part in workers.map(ask_group, [names[start:start + 25] for start in range(0, len(names), 25)]):
        found.update(part)
    return found


def squeeze(text):
    return re.sub(r"[\W_]+", "", text.lower())


def find_code(project, workers, entries, first, last):
    """A gallery may not link to the code. Look for a project of the same name from these days, and take it only if just one fits."""
    wanted = [entry for entry in entries if not entry["repo"] and len(squeeze(entry["name"])) >= 5]
    searches = {json.dumps(re.sub(r'["\\\\]', " ", entry["name"]), ensure_ascii=False): 1 for entry in wanted}
    found, _ = search(project, workers, searches, first, last)
    items = {}
    for entry, words in zip(wanted, searches):
        name = squeeze(entry["name"])
        same = [item for item in found[words].values() if squeeze(item["nameWithOwner"].split("/")[1]) == name]
        titled = [item for item in found[words].values() if name in squeeze(((item["readme"] or {}).get("text") or "")[:200])]
        fits = same or titled
        if len(fits) == 1:
            entry["repo"] = fits[0]["nameWithOwner"]
            items[entry["repo"].lower()] = fits[0]
    return items


# ---------- How sure are we? ----------

def read_text(item):
    topics = " ".join(topic["topic"]["name"] for topic in item["repositoryTopics"]["nodes"])
    return " ".join([item["nameWithOwner"], item["description"] or "", topics, (item["readme"] or {}).get("text") or ""]).lower()


def get_sureness(item, names, organiser, pair=()):
    """Return "named", "likely" or "" from the project's own words. `names` is a pattern, and `pair` the ones of organiser and product."""
    text, organiser = read_text(item), organiser.lower()
    if item["stargazerCount"] >= FAMOUS:
        return ""
    if pair and all(pattern.search(text) for pattern in pair):
        return "named"
    if names and names.search(text):
        return "named" if organiser in text else "likely"  # many events are called "AI Agents Hackathon"
    who = re.escape(organiser)
    near = who and re.search(rf"\b{who}\b(?:\W+\w+){{0,4}}?\W+hack(?:athon|\b)|hackathon(?:\W+\w+){{0,4}}?\W+{who}\b", text)
    return "likely" if near else ""


def make_rival(item, sure, title=""):
    readme = (item["readme"] or {}).get("text") or ""
    return {
        "name": item["nameWithOwner"], "title": title, "description": (item["description"] or title)[:200], "stars": item["stargazerCount"],
        "pushed": item["pushedAt"], "homepage": item["homepageUrl"] or "", "license": (item["licenseInfo"] or {}).get("spdxId") or "",
        "sure": sure, "shows": sum(bool(re.search(pattern, readme, re.IGNORECASE)) for pattern in SIGNALS.values()), "page": "",
    }


def get_relevance(rival):
    """Sure entries come first, and of these the ones that show the most. Lists of links and entries without code come last."""
    text = f"{rival['name']} {rival['description']}".lower()
    return (
        -SURE.index(rival["sure"]), not rival["page"], rival["stars"] < FAMOUS, not re.search(r"awesome|template|boilerplate|starter", text),
        rival["shows"], bool(rival["description"]), rival["stars"], rival["pushed"],
    )


# ---------- The scan ----------

def find_lists(project, brief, names, organiser):
    """Where entries of this hackathon may be listed: behind its own links, or in a GitHub project that carries its name."""
    links = [*brief.get("sources", []), *get(project, "links", [])]
    lists = find_github_lists(links)[:MOST_LISTS]
    lists += [link for link in links if GALLERY.search(urlparse(link).path) and names.search(link.lower())]
    lists += [f"https://{host}/project-gallery" for host in dict.fromkeys(urlparse(link).netloc for link in links) if host.endswith(".devpost.com")]
    words = quote(f"{' OR '.join(spell_name(brief['name'])[:3])} in:name,description")
    try:
        items = ask(project, f"search/repositories?q={words}&sort=forks&per_page=20")["items"]
    except ValueError:
        items = []  # GitHub is busy. The other ways still work
    for item in items:
        text = f"{item['full_name']} {item['description'] or ''}".lower()
        if names.search(text) and organiser.lower() in text and item["forks_count"] + item["open_issues_count"] >= FEWEST:
            lists.append(item["full_name"])
    return list(dict.fromkeys(lists))


def choose_code(posts, items, first):
    """A post may link to many projects. The team's own is the first one that is new and not famous."""
    entries = []
    for post in posts:
        fits = [repo for repo in post["repos"] if (item := items.get(repo.lower())) and item["createdAt"] >= first and item["stargazerCount"] < FAMOUS]
        if fits:
            entries.append({**post, "repo": fits[0], "sure": "named"})
    return entries


def read_lists(project, workers, places, since):
    """Return (entries, {place: how many}, {place: what went wrong}). One closed gallery must not stop the others."""
    entries, counts, problems = {}, {}, {}
    for place in places:
        try:
            found = read_list(project, workers, place, since)
        except ValueError as error:
            problems[place] = str(error)
            continue
        if Path(place).is_file():  # it holds only a part, and other laptops don't have it
            print(f"  {len(found):4} entries read from {Path(place).name}" + ("" if found else ". Copy the whole page with Ctrl+A and Ctrl+C, so that its links come along."), flush=True)
        elif found:
            counts[place] = len(found)
            print(f"  {len(found):4} entries on the list {place}", flush=True)
        for entry in found:
            entries.setdefault(entry["repo"].lower() or squeeze(entry["name"]), entry)
    return list(entries.values()), counts, problems


def scan(project, extra=(), places=()):
    """Find rivals, and add what is new to the board's list. Returns every rival, the most relevant first.

    `extra` are searches for similar ideas, `places` are more lists: links, files or GitHub projects.
    """
    brief, before = get(project, "brief"), get(project, "scanned", {})
    if not brief and not extra and not places:
        raise ValueError('Save the brief first, or say what to look for: allnighter scan "voice triage agent"')
    now = time.time()
    begin = read_begin(brief) if brief else 0
    begin = begin if 0 < begin < now else (brief["started"] if brief else now) - 8 * 7 * 24 * HOUR
    first, last = begin - EARLY, min(now, brief["deadline_time"] + 24 * HOUR) if brief else now
    names, organiser = make_pattern(get_names(brief)) if brief else None, (brief or {}).get("organiser", "")
    words = list(dict.fromkeys([*before.get("words", []), *extra]))
    put(project, "scanned", {**before, "time": now, "words": words})  # for another scan before the first ranking

    by_name = {}
    if brief:
        by_name = {" OR ".join(spell_name(name)): NAME_REQUESTS for name in get_names(brief) if split_name(name)}
        if organiser:
            by_name[f'hackathon "{organiser}"'] = ORGANISER_REQUESTS
    rivals = {rival["name"]: {"sure": "similar", "shows": 0, "page": "", **rival} for rival in get(project, "rivals", [])}  # version 0.2.0 didn't save these
    own_name = get_own_name(project)
    product = get_product(brief) if brief else ""
    both, pair = f'"{product}" "{organiser}"', ()

    def add(rival):
        known = rivals.get(rival["name"])
        if rival["name"].lower() != own_name:
            rivals[rival["name"]] = {**rival, "sure": min(rival["sure"], known["sure"], key=SURE.index)} if known else rival

    with ThreadPoolExecutor(WORKERS) as workers:
        tags = sorted({squeeze(name) for name in get_names(brief) if len(squeeze(name)) > 5}) if brief else []
        posting = workers.submit(read_posts, project, tags, write_time(first))  # slow, so meanwhile we do the rest
        known_lists = list(dict.fromkeys([*places, *before.get("lists", {}), *(find_lists(project, brief, names, organiser) if brief else [])]))
        entries, lists, problems = read_lists(project, workers, known_lists, write_time(first))
        if product and organiser and is_new_pair(project, workers, both, first, last):
            by_name[both], pair = NAME_REQUESTS, (make_pattern([product]), make_pattern([organiser]))
        found, problem = search(project, workers, {**by_name, **{text: IDEA_REQUESTS for text in words}}, first, last)
        items = {item["nameWithOwner"].lower(): item for part in found.values() for item in part.values()}
        if problem and not items and not entries and not rivals:
            raise ValueError(problem)
        posts = posting.result()
        commits = search_commits(project, [f'"{product}"', f'"{organiser}"'] if pair else [spell_name(name)[0] for name in get_names(brief)[:2]] if brief else [], first)
        by_commit = look_up(project, workers, [repo for name, repo in commits.items() if name not in items])
        wanted = {repo.lower(): repo for repo in [*(entry["repo"] for entry in entries), *(repo for post in posts for repo in post["repos"])] if repo}
        looked_up = look_up(project, workers, [repo for name, repo in wanted.items() if name not in items])
        looked_up.update(find_code(project, workers, entries, first, last))

    organisers = {place.split("/")[0].lower() for place in lists if re.fullmatch(r"[\w-]+/[\w.-]+", place)} | {squeeze(organiser)}
    seen_in_commits = [name for name in commits if (item := items.get(name) or by_commit.get(name)) and not item.get("isPrivate") and get_sureness(item, names, organiser, pair) == "named"]
    cross_check = [len(seen_in_commits), sum(name in items for name in seen_in_commits)]
    items.update((name, by_commit[name]) for name in seen_in_commits if name in by_commit)
    sure_by_search = {}
    for name, item in items.items():
        owner, _, title = name.partition("/")
        if item.get("isPrivate") or owner == title:  # only we see our private ones, and GitHub shows owner/owner as a person's profile
            continue
        sure = get_sureness(item, names, organiser, pair)
        if sure:
            sure_by_search[name] = sure
        if not item["isEmpty"] and owner not in organisers:
            similar = any(item["nameWithOwner"] in found[text] for text in words)
            if sure or similar:
                add(make_rival(item, sure or "similar"))
    listed = {entry["repo"].lower() for entry in entries}
    entries += [post for post in choose_code(posts, {**looked_up, **items}, write_time(first)) if post["repo"].lower() not in listed]
    checked = 0
    for entry in entries:
        item = items.get(entry["repo"].lower()) or looked_up.get(entry["repo"].lower())
        if item and not item["isEmpty"]:
            checked += 1
            add(make_rival(item, entry.get("sure", "listed"), entry["name"]))
        else:  # no code that we can see, but the team takes part
            add({"name": entry["name"], "title": entry["name"], "description": entry["description"], "stars": 0, "pushed": "", "homepage": "", "license": "", "sure": "listed", "shows": 0, "page": entry["page"] or "https://github.com/" + entry["repo"]})
    seen = [sure_by_search.get(entry["repo"].lower()) for entry in entries]
    team = {person.lower() for person, value in list_values(read_board(project), "member").items() if value["in"]}
    every = sorted((rival for name, rival in rivals.items() if name.split("/")[0].lower() not in team), key=get_relevance, reverse=True)[:KEPT]
    put(project, "rivals", every)
    put(project, "scanned", {"time": now, "words": words, "lists": {**before.get("lists", {}), **lists}, "problems": problems, "checked": checked, "seen": len(seen) - seen.count(None), "seen_named": seen.count("named"), "found_named": list(sure_by_search.values()).count("named"), "commits": cross_check})
    return every


def scan_if_old(project):
    """New teams appear until the last day. This needs no tokens, so it happens by itself."""
    brief, scanned = get(project, "brief"), get(project, "scanned")
    if not brief or not scanned or get_phase(brief) != "build" or not is_old(brief, scanned["time"]):
        return
    before = {rival["name"] for rival in get(project, "rivals", [])}
    print("Many teams publish their code late, so I look for rivals once more...", flush=True)
    try:
        new = [rival["name"] for rival in scan(project) if rival["name"] not in before]
    except ValueError as error:  # GitHub is away. That is no reason to stop
        print(f"  That didn't work: {error}", flush=True)
    else:
        print(f"  {len(new)} new" + (f", such as {', '.join(new[:3])}" if new else ""), flush=True)


def count_sure(rivals):
    return {sure: sum(rival.get("sure") == sure for rival in rivals) for sure in SURE}


def describe_coverage(rivals, scanned):
    """Say honestly how complete this is. Returns a few sentences for a person or an agent."""
    count, checked, seen = count_sure(rivals), scanned.get("checked", 0), scanned.get("seen", 0)
    others = f"{count['named']} more name this hackathon or its product themselves, and {count['likely']} may belong to it."
    if scanned.get("lists"):
        text = f"{count['listed']} are on this hackathon's lists of entries. {others}"
        return text + (f" Without the lists, our search would have missed {1 - seen / checked:.0%} of the entries." if checked >= ENOUGH else "")
    text = (f"{count['listed']} entries were found on the web. " if count["listed"] else "") + (others if count["listed"] else others.replace(" more", "", 1))
    known, found = scanned.get("seen_named", 0), scanned.get("found_named", 0)
    in_commits, had = scanned.get("commits", [0, 0])
    if checked >= ENOUGH and known >= 3:  # what our search missed of the entries that we know from elsewhere is probably what it missed of all
        text += f" Of {checked} entries that we know from the web, our search had found {known}. So very roughly {round(found * checked / known / 10) * 10:,} teams may take part."
    elif in_commits >= ENOUGH:
        text += (f" To check this, a second search went through commit messages. It found {in_commits} teams, and the first one already had {'all' if had == in_commits else had} of them. "
                 "But private projects, and teams that never name the hackathon or its product, stay hidden.")
    else:
        text += " Expect many more, because only about one entry in four mentions a hackathon on GitHub."
    return text + " No complete list is known yet."
