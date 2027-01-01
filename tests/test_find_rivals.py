"""Finding everybody who takes part. GitHub and the web are replaced by made-up answers; everything else is real."""
import re
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from allnighter import competitors, find_rivals, rival_lists, sources
from allnighter import github as github_program
from allnighter.board import get, put
from allnighter.hackathon import HOUR
from tests.helpers import run_git
from tests.test_hackathon import project  # noqa: F401 (a fixture)

NOW = time.time()
BRIEF = {"name": "RAG Hack 2026", "organiser": "Contoso", "sources": ["https://contoso.github.io/RAG_Hack/"], "tags": [], "started": NOW - 48 * HOUR, "deadline_time": NOW + HOUR}


def make_item(name, readme="", **changes):
    return {
        "nameWithOwner": name, "description": "", "createdAt": "2026-01-02T00:00:00Z", "pushedAt": "2026-01-03T00:00:00Z", "isFork": False, "isEmpty": False,
        "stargazerCount": 0, "homepageUrl": "", "licenseInfo": None, "repositoryTopics": {"nodes": []}, "readme": {"text": readme}, **changes,
    }


@pytest.fixture
def github(project, monkeypatch):  # noqa: F811
    """`found` are the projects that a search finds by the words in it, `known` those that can be looked up, `issues` the organiser's list."""
    world = {"found": {}, "known": {}, "issues": [], "forks": [], "searches": [], "posts": []}

    def ask_graph(_, query, words=""):
        if not words:
            names = re.findall(r'p(\d+):repository\(owner:"([^"]+)",name:"([^"]+)"', query)
            return {f"p{number}": world["known"].get(f"{owner}/{name}") for number, owner, name in names}
        world["searches"].append(words)
        items = [item for part, items in world["found"].items() if part in words for item in items]
        return {"search": {"repositoryCount": len(items), "nodes": items}}

    def ask(_, path):
        if path.startswith("search/"):
            return {"items": []}
        kind = "issues" if "/issues?" in path else "forks"
        return world[kind] if path.startswith("repos/contoso/RAG_Hack/") and path.endswith("&page=1") else []

    monkeypatch.setattr(find_rivals, "ask_graph", ask_graph)
    monkeypatch.setattr(find_rivals, "ask", ask)
    monkeypatch.setattr(rival_lists, "ask", ask)
    monkeypatch.setattr(find_rivals, "read_posts", lambda *_: world["posts"])
    put(project, "brief", BRIEF)
    return world


def make_issue(number, author, body):
    return {"number": number, "title": f"Project: App {number}", "body": body, "user": {"login": author}, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "html_url": f"https://github.com/contoso/RAG_Hack/issues/{number}"}


# ---------- Names ----------

def test_a_name_is_recognised_in_every_spelling():
    names = find_rivals.make_pattern(["RAG Hack 2026"])
    assert all(names.search(text) for text in ("our raghack entry", "rag-hack", "github.com/contoso/rag_hack", "rag hacks"))
    assert not names.search("draghack") and not names.search("rag, a hack")
    assert find_rivals.spell_name("RAG Hack 2026") == ['"rag hack"', "raghack", '"rag_hack"']
    assert find_rivals.spell_name("Smart India Hackathon 2026")[3:] == ["sih2026", "sih26"]


def test_a_common_name_needs_the_organiser_too():
    names = find_rivals.make_pattern(["AI Agents Hackathon"])
    judge = lambda readme, **changes: find_rivals.get_sureness(make_item("a/b", readme, **changes), names, "Contoso")  # noqa: E731
    assert judge("Made for the Contoso AI Agents Hackathon") == "named"
    assert judge("Made for the AI Agent Hackathon in Paris") == "likely"
    assert judge("Our entry to Contoso's big AI hackathon") == "likely"
    assert judge("An app for Contoso phones") == ""
    assert judge("Made for the Contoso AI Agents Hackathon", stargazerCount=50_000) == ""  # a famous project that only mentions it


def test_a_first_the_is_left_out():
    names = find_rivals.make_pattern(["The IRIS 5 Hackathon"])
    assert names.search("an entry for the iris 5 hackathon") and names.search("iris5-hackathon")
    assert find_rivals.split_name("The") == ["the"]


@pytest.mark.parametrize("name, organiser, product", [
    ("The IRIS 5 Hackathon", "Sign-Speak", "iris 5"), ("Sign-Speak IRIS 5 Challenge 2026", "Sign-Speak", "iris 5"), ("Kiro Hackathon", "Kiro", ""), ("The Hackathon", "", ""),
])
def test_the_product_is_what_is_left_of_the_name(name, organiser, product):
    assert find_rivals.get_product({"name": name, "organiser": organiser}) == product


# ---------- The scan ----------

def make_clue_world(monkeypatch, counts):
    """GitHub counts these projects for a clue: {clue: (since the start, in the same time before)}."""
    real = find_rivals.ask_graph

    def ask_graph(where, query, words=""):
        if query != find_rivals.COUNT:
            return real(where, query, words=words)
        clue, start = tuple(re.findall(r'"([^"]+)"', words.split(" in:name")[0])), find_rivals.find_window(get(where, "brief"), NOW)[0]
        return {"search": {"repositoryCount": counts.get(clue, (0, 0))[words.split("created:")[1] < find_rivals.write_time(start - HOUR)]}}

    monkeypatch.setattr(find_rivals, "ask_graph", ask_graph)


@pytest.mark.parametrize("counts, sure", [((40, 0), "named"), ((40, 15), "likely"), ((40, 30), "")])
def test_naming_the_new_product_and_its_organiser_is_enough(project, github, monkeypatch, counts, sure):
    put(project, "brief", {**BRIEF, "begins": find_rivals.write_time(BRIEF["started"]), "name": "The IRIS 5 Hackathon", "organiser": "Sign-Speak"})
    github["found"] = {'"iris 5" "sign-speak"': [make_item("a/counter", "Built on Sign-Speak IRIS.5"), make_item("b/flowers", "iris 5 features")]}
    make_clue_world(monkeypatch, {("iris 5", "sign-speak"): counts})
    assert [(rival["name"], rival["sure"]) for rival in find_rivals.scan(project)] == ([("a/counter", sure)] if sure else [])


@pytest.mark.parametrize("counts, clues", [
    ({("smartspectra",): (290, 30)}, {("smartspectra",)}),  # a new tool that hardly anybody used before
    ({("openclaw",): (8000, 100), ("openclaw", "openshell"): (270, 70)}, {("openclaw", "openshell")}),  # everybody tries it, so it takes both
    ({("iris 5",): (130, 7), ("iris 5", "sign-speak"): (116, 0)}, {("iris 5", "sign-speak")}),  # the pair explains nearly all of it, without the flowers
    ({("smartspectra",): (290, 30), ("smartspectra", "vercel"): (60, 2)}, {("smartspectra",)}),  # here the pair is only a part
    ({("gemini",): (9000, 8000), ("gemini", "google"): (2, 0)}, set()),
])
def test_the_numbers_choose_the_clues(project, github, monkeypatch, counts, clues):
    make_clue_world(monkeypatch, counts)
    put(project, "brief", {**BRIEF, "begins": find_rivals.write_time(BRIEF["started"])})
    terms = list(dict.fromkeys(term for clue in counts for term in clue))
    with ThreadPoolExecutor(2) as workers:
        assert set(find_rivals.find_clues(project, workers, terms, BRIEF["started"], NOW)) == clues


def test_an_agent_can_try_its_own_clues(project, github, monkeypatch):
    make_clue_world(monkeypatch, {("acme-sdk",): (90, 4), ("acme", "vercel"): (9, 8)})
    put(project, "rivals", [{"name": "known/app", "description": "", "stars": 0, "pushed": ""}])
    github["found"] = {'"acme-sdk"': [make_item("known/app"), make_item("new/app", "It talks to Acme-SDK every minute", description="A calm timer")]}
    text = find_rivals.try_clues(project, ["Acme-SDK", "acme + vercel"])
    assert "acme-sdk: 90 projects since the start, 4 in the same time before. Read: 2. Not on our list: 1" in text
    assert "new/app: A calm timer" in text and "talks to acme-sdk" in text and "- known/app" not in text
    assert get(project, "tried") == {"acme-sdk": [90, 4, 1], "acme + vercel": [9, 8, 0]} and len(get(project, "rivals")) == 1


def test_a_refused_search_is_no_result(project, github, monkeypatch):
    monkeypatch.setattr(find_rivals, "ask_graph", lambda *_, **__: (_ for _ in ()).throw(ValueError("API rate limit exceeded")))
    with pytest.raises(ValueError, match="rate limit"):
        find_rivals.try_clues(project, ["acme-sdk"])
    assert not get(project, "tried")


def test_a_clue_that_an_agent_keeps_works_in_every_later_scan(project, github, monkeypatch):
    make_clue_world(monkeypatch, {("acme-sdk",): (90, 4), ("app",): (90, 60), ("gemini",): (9000, 9)})
    github["found"] = {'"acme-sdk"': [make_item("new/app", "It talks to acme-sdk")]}
    find_rivals.keep_clues(project, ["Acme-SDK"])
    for _ in range(2):
        put(project, "rivals", [])
        assert [(rival["name"], rival["sure"]) for rival in find_rivals.scan(project)] == [("new/app", "named")]
    for clue, why in (("app", "60 did in the same time before"), ("gemini", "more than 2,000"), ("nobody", "0 projects")):
        with pytest.raises(ValueError, match=why):
            find_rivals.keep_clues(project, [clue])
    assert get(project, "scanned")["clues"] == ["acme-sdk"]


def test_the_terms_come_from_the_rules():
    sponsors = [{"tool": "SmartSpectra SDK (beta)", "counts": "must"}, {"tool": "Vercel", "counts": "prize"}, {"tool": "Slack", "counts": "no"}]
    assert find_rivals.list_terms({"name": "Vitals Challenge 2026", "organiser": "Presage", "sponsors": sponsors}) == ["vitals", "smartspectra", "vercel", "presage"]
    assert find_rivals.list_terms({"name": "The IRIS 5 Hackathon", "organiser": "Sign-Speak", "sponsors": [{"tool": "Sign-Speak API", "counts": "must"}]}) == ["iris 5", "sign-speak"]


def test_long_and_joined_names_are_split():
    names = find_rivals.get_names({"name": "Hack Together: Microsoft Graph and .NET", "tags": ["AgentsLeague"]})
    assert names == ["Hack Together: Microsoft Graph and .NET", "Hack Together", "AgentsLeague", "Agents League"]
    pattern = find_rivals.make_pattern(["RAG Hack"])
    assert all(pattern.search(text) for text in ("raghack2026", "rag-hackathon", "raghack")) and not pattern.search("raghacker")


def test_commit_messages_find_more_and_show_how_much_the_search_misses(project, github, monkeypatch):
    names = [f"team{number}/app" for number in range(12)]
    items = {name: make_item(name, "For RAG Hack by Contoso") for name in names}
    items |= {"other/app": make_item("other/app", "Something else"), "me/secret": make_item("me/secret", "For RAG Hack by Contoso", isPrivate=True), "ann/ann": make_item("ann/ann", "I'm at RAG Hack by Contoso")}
    github["found"] = {"rag hack": [items[name] for name in names[:9]]}
    github["known"] = items
    monkeypatch.setattr(find_rivals, "ask", lambda _, path: {"items": [{"repository": {"full_name": name}} for name in items]} if path.startswith("search/commits") and path.endswith("&page=1") else {"items": []} if path.startswith("search/") else [])
    rivals = find_rivals.scan(project)
    assert {rival["name"] for rival in rivals} == set(names), "not the private one, a person's profile or a project that never names it"
    assert get(project, "scanned")["commits"] == [13, 9]  # the profile names it too
    assert "It found 13 teams, and the first one already had 9 of them" in find_rivals.describe_coverage(rivals, get(project, "scanned"))


def test_an_old_scan_is_repeated_by_itself(project, github, capsys):
    find_rivals.scan_if_old(project)
    assert not github["searches"], "the first scan belongs to the research step"
    put(project, "scanned", {"time": NOW - HOUR, "words": []})
    find_rivals.scan_if_old(project)
    assert not github["searches"], "that was only an hour ago"
    put(project, "brief", {**BRIEF, "deadline_time": NOW + 24 * HOUR})
    put(project, "scanned", {"time": NOW - 20 * HOUR})
    github["found"] = {"rag hack": [make_item("new/team", "For RAG Hack by Contoso")]}
    find_rivals.scan_if_old(project)
    assert "1 new, such as new/team" in capsys.readouterr().out
    assert get(project, "scanned")["time"] > NOW - HOUR


def test_a_repeated_scan_without_github_stops_nothing(project, github, monkeypatch, capsys):
    put(project, "brief", {**BRIEF, "deadline_time": NOW + 24 * HOUR})
    put(project, "scanned", {"time": NOW - 20 * HOUR, "words": []})
    monkeypatch.setattr(find_rivals, "scan", lambda _: (_ for _ in ()).throw(ValueError("GitHub is away")))
    find_rivals.scan_if_old(project)
    assert "GitHub is away" in capsys.readouterr().out


def test_projects_of_our_team_are_no_rivals(project, github):
    put(project, "member/Asha", {"in": True})
    put(project, "member/ravi", {"in": False})
    put(project, "rivals", [{"name": "asha/older", "description": "", "stars": 0, "pushed": ""}])
    github["found"] = {"raghack": [make_item(name, "Contoso RAG Hack", isPrivate=name == "us/secret") for name in ("asha/try", "us/secret", "ravi/app", "b/app")]}
    assert {rival["name"] for rival in find_rivals.scan(project)} == {"ravi/app", "b/app"}


def test_the_organisers_list_is_found_and_read(project, github):
    github["issues"] = [make_issue(number, f"team{number}", f"Code: https://github.com/team{number}/app. Made with https://github.com/contoso/template") for number in range(12)]
    github["known"] = {f"team{number}/app": make_item(f"team{number}/app", "![](a.png)" if number == 3 else "") for number in range(11)}  # one is private
    github["found"] = {"raghack": [make_item("team3/app", "RAGHack by Contoso"), make_item("late/app", "Contoso #RAGHack"), make_item("contoso/sample", "raghack contoso")]}
    rivals = find_rivals.scan(project)
    assert {rival["name"]: rival["sure"] for rival in rivals} == {**{f"team{number}/app": "listed" for number in range(11)}, "App 11": "listed", "late/app": "named"}
    assert rivals[0]["name"] == "team3/app" and rivals[0]["title"] == "App 3"  # it shows the most
    assert rivals[-1]["name"] == "late/app"
    scanned = get(project, "scanned")
    assert scanned["lists"] == {"contoso/RAG_Hack": 12} and (scanned["checked"], scanned["seen"]) == (11, 1)
    assert "12 are on this hackathon's lists" in find_rivals.describe_coverage(rivals, scanned)
    assert "missed 91%" in find_rivals.describe_coverage(rivals, scanned)


def test_a_normal_project_is_no_list(project, github):
    github["issues"] = [make_issue(number, f"user{number}", f"Broken since https://github.com/lib{number}/x" if number % 2 else "Help") for number in range(80)]
    assert find_rivals.scan(project) == []
    assert "No complete list is known yet" in find_rivals.describe_coverage([], get(project, "scanned"))


def test_copies_count_only_with_work_of_their_own(project, github):
    fork = {"full_name": "a/b", "name": "b", "html_url": "https://github.com/a/b", "description": None, "created_at": "2026-01-02T00:00:00Z"}
    github["forks"] = [{**fork, "full_name": f"team{number}/RAG_Hack", "pushed_at": "2026-01-03T00:00:00Z" if number < 6 else "2025-12-01T00:00:00Z"} for number in range(20)]
    github["known"] = {f"team{number}/RAG_Hack": make_item(f"team{number}/RAG_Hack") for number in range(20)}
    assert sorted(rival["name"] for rival in find_rivals.scan(project)) == [f"team{number}/RAG_Hack" for number in range(6)]


def test_the_scan_leaves_out_ourselves_and_empty_projects(project, github):
    run_git(project, "init", "-q")
    run_git(project, "remote", "add", "origin", "https://github.com/us/ours.git")
    github["found"] = {"raghack": [make_item("us/Ours", "raghack contoso"), make_item("a/empty", "raghack contoso", isEmpty=True), make_item("b/rival", "raghack contoso")]}
    assert [(rival["name"], rival["sure"]) for rival in find_rivals.scan(project)] == [("b/rival", "named")]
    github["found"] = {}
    assert len(find_rivals.scan(project)) == 1  # a later scan adds to the list


def test_rivals_from_an_older_version_stay(project, github, monkeypatch):
    put(project, "rivals", [{"name": "old/app", "description": "An app", "stars": 1, "pushed": "2026-01-01", "homepage": "", "license": "", "names_hackathon": True}])
    monkeypatch.setattr(find_rivals, "ask", lambda *_: (_ for _ in ()).throw(ValueError("GitHub is busy")))
    github["found"] = {"raghack": [make_item("new/app", "raghack contoso")]}
    assert [rival["name"] for rival in find_rivals.scan(project)] == ["new/app", "old/app"]


def test_a_busy_time_is_split_but_never_without_end(monkeypatch):
    asked = []

    def ask_graph(_, query, words):
        asked.append(words)
        return {"search": {"repositoryCount": 5000, "nodes": [make_item(f"a/{len(asked)}")]}}

    monkeypatch.setattr(find_rivals, "ask_graph", ask_graph)
    with ThreadPoolExecutor(1) as workers:
        found, problem = find_rivals.search(".", workers, {"x": 9, "y": 1}, NOW - 48 * HOUR, NOW)
    assert len(asked) == 10 and len(found["x"]) == 9 and len(found["y"]) == 1 and problem == ""


def test_a_scan_that_github_stops_keeps_what_it_found(project, github, monkeypatch):
    github["found"] = {"raghack": [make_item("b/rival", "raghack contoso")]}
    works = find_rivals.ask_graph

    def ask_graph(_, query, words=""):
        if words.startswith("hackathon "):
            raise ValueError("GitHub's limit is reached")
        return works(_, query, words)

    monkeypatch.setattr(find_rivals, "ask_graph", ask_graph)
    assert [rival["name"] for rival in find_rivals.scan(project)] == ["b/rival"]


def test_a_scan_without_an_answer_says_why(project, github, monkeypatch):
    def fail(*_, **__):
        raise ValueError("GitHub didn't answer in time.")

    monkeypatch.setattr(find_rivals, "ask_graph", fail)
    with pytest.raises(ValueError, match="didn't answer"):
        find_rivals.scan(project)


# ---------- Posts ----------

def test_a_post_leads_to_the_teams_own_new_project(project, github):
    github["posts"] = [{"name": "How we built Owl", "repos": ["big/framework", "old/library", "owl/app"], "page": "https://dev.to/x", "description": ""}, {"name": "News", "repos": ["old/library"], "page": "", "description": ""}]
    new = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - HOUR))
    github["known"] = {"big/framework": make_item("big/framework", stargazerCount=90_000, createdAt=new), "old/library": make_item("old/library", createdAt="2019-01-01T00:00:00Z"), "owl/app": make_item("owl/app", createdAt=new)}
    assert [(rival["name"], rival["sure"], rival["title"]) for rival in find_rivals.scan(project)] == [("owl/app", "named", "How we built Owl")]


def test_posts_are_read_once_and_survive_a_busy_site(project, monkeypatch):
    asked, posts = [], [{"id": number, "published_at": "2026-01-05T00:00:00Z"} for number in range(3)]

    def answer(address, params, **_):
        asked.append(address)
        request = httpx.Request("GET", address)
        if address.endswith("/2"):
            return httpx.Response(429, request=request)
        post = {"title": "Owl", "body_markdown": "https://github.com/owl/app", "url": "https://dev.to/x", "description": None}
        return httpx.Response(200, json=posts if address.endswith("articles") else post, request=request)

    monkeypatch.setattr(rival_lists.httpx, "get", answer)
    monkeypatch.setattr(rival_lists.time, "sleep", lambda seconds: None)
    assert len(rival_lists.read_posts(project, ["raghack"], "2026-01-01")) == 2
    asked.clear()
    assert len(rival_lists.read_posts(project, ["raghack"], "2026-01-01")) == 2 and not any(address.endswith(("/0", "/1")) for address in asked)


# ---------- Galleries and files ----------

def show_site(monkeypatch, pages):
    def download(address):
        if address not in pages:
            raise ValueError("answered 404. Check the link.")
        if pages[address] is None:
            raise ValueError("doesn't let programs read it. Open it in your browser")
        return httpx.Response(200, html=pages[address])

    monkeypatch.setattr(rival_lists, "download", download)


def make_gallery(first, last):
    cards = "".join(f'<a href="/showcase/app-{number}"><h2>App {number}</h2><p>It does thing number {number}</p></a>' for number in range(first, last))
    return f'<a href="/about/us">About us</a><a href="/about/team">Team</a>{cards}<a href="/showcase?page=2">2</a>'


def test_a_gallery_is_read_with_all_its_pages(monkeypatch):
    site = "https://hacks.example"
    project_page = '<meta property="og:title" content="App {0} | Hacks"><meta property="og:description" content="Better &amp; faster"><a href="https://github.com/team{0}/app">Code</a><a href="https://github.com/hacks/site">Our site</a>'
    show_site(monkeypatch, {
        f"{site}/showcase": make_gallery(0, 6), f"{site}/showcase?page=2": make_gallery(6, 12), f"{site}/showcase?page=3": make_gallery(6, 12),
        **{f"{site}/showcase/app-{number}": project_page.format(number) for number in range(12)},
    })
    with ThreadPoolExecutor(2) as workers:
        entries = rival_lists.read_gallery(workers, f"{site}/showcase")
    assert {entry["repo"] for entry in entries} == {f"team{number}/app" for number in range(12)}
    assert entries[0]["description"] == "Better & faster" and {entry["name"] for entry in entries} == {f"App {number}" for number in range(12)}


@pytest.mark.parametrize("with_track, expected", [(12, {"health"}), (3, {""})])
def test_a_word_that_few_pages_use_is_no_track(monkeypatch, with_track, expected):
    """Otherwise a rival that only writes about health would count as someone of another track, and nobody would look at it."""
    site, page = "https://hacks.example", '<meta property="og:title" content="App {0}"><a href="https://github.com/team{0}/app">Code</a>'
    show_site(monkeypatch, {f"{site}/showcase": make_gallery(0, 12), f"{site}/showcase?page=2": make_gallery(0, 12), **{f"{site}/showcase/app-{number}": page.format(number) + ("<p>Health</p>" if number < with_track else "") for number in range(12)}})
    with ThreadPoolExecutor(2) as workers:
        assert {entry["track"] for entry in rival_lists.read_gallery(workers, f"{site}/showcase", ["health", "apps & more"])} == expected


def test_the_track_comes_from_the_page_of_a_project_and_from_an_agents_list(project, github, monkeypatch):
    page = "<nav>Tools | {menu}</nav><p>Track: {track}</p>"
    assert rival_lists.find_track(page.format(menu="", track="Build a Robot"), ["build a robot", "apps & more"]) == "build a robot"
    assert rival_lists.find_track(page.format(menu="", track="Apps &amp; More"), ["build a robot", "apps & more"]) == "apps & more"
    assert rival_lists.find_track(page.format(menu="Apps &amp; More", track="Build a Robot"), ["build a robot", "apps & more"]) == "", "a menu names all of them"
    (project / "entries.txt").write_text("App | https://github.com/a/app | does it | track: Build a Robot\nBee | https://github.com/b/bee | hums", encoding="utf-8")
    github["known"] = {"a/app": make_item("a/app"), "b/bee": make_item("b/bee")}
    find_rivals.scan(project, places=[str(project / "entries.txt")])
    tracks = lambda: {rival["name"]: rival.get("track") for rival in get(project, "rivals")}  # noqa: E731
    assert tracks() == {"a/app": "Build a Robot", "b/bee": None}
    (project / "entries.txt").write_text("App | https://github.com/a/app | does it", encoding="utf-8")
    find_rivals.scan(project, places=[str(project / "entries.txt")])
    assert tracks()["a/app"] == "Build a Robot", "a later list without tracks forgets nothing"


def test_a_closed_gallery_asks_for_a_person(project, github, monkeypatch):
    put(project, "brief", {**BRIEF, "sources": ["https://rag-hack.devpost.com/"]})
    show_site(monkeypatch, {"https://rag-hack.devpost.com/project-gallery": None})
    find_rivals.scan(project)
    assert get(project, "scanned")["problems"] == {"https://rag-hack.devpost.com/project-gallery": rival_lists.CLOSED}


def test_robots_txt_is_respected(monkeypatch):
    show_site(monkeypatch, {"https://private.example/robots.txt": "User-agent: *\nDisallow: /showcase", "https://private.example/showcase": make_gallery(0, 9)})
    with pytest.raises(ValueError, match="doesn't let programs"):
        rival_lists.get_page("https://private.example/showcase")


def test_a_copied_gallery_becomes_entries_and_their_code_is_found_by_name(project, github):
    cards = "".join(f'<a href="https://devpost.com/software/app-{number}"><b>Wonder App {number}</b><b>Helps nurse number {number}</b></a>' for number in range(6))
    path = project / "copied.html"
    path.write_text(f'<a href="https://devpost.com/hackathons">Join a hackathon</a>{cards}', encoding="utf-8")
    github["found"] = {'"Wonder App 1"': [make_item("nurse/wonder-app-1")], '"Wonder App 2"': [make_item("a/wonder-app-2"), make_item("b/wonder_app_2")]}  # two fit, so we don't guess
    rivals = {rival["name"]: rival for rival in find_rivals.scan(project, places=[str(path)])}
    assert len(rivals) == 6 and rivals["nurse/wonder-app-1"]["title"] == "Wonder App 1"
    assert rivals["Wonder App 2"]["page"] == "https://devpost.com/software/app-2" and rivals["Wonder App 2"]["description"] == "Helps nurse number 2"
    assert get(project, "scanned")["lists"] == {}  # a file is no complete list


def test_a_short_last_page_is_read_and_a_copy_without_links_gets_advice(project, github, capsys):
    page, words = project / "last.html", project / "words.txt"
    page.write_text('<a href="https://devpost.com/hackathons">Join a hackathon</a><a href="https://devpost.com/software/owl"><b>Night Owl</b></a>', encoding="utf-8")
    words.write_text("Night Owl\nHelps nurses", encoding="utf-8")
    assert [rival["name"] for rival in find_rivals.scan(project, places=[str(page), str(words)])] == ["Night Owl"]
    said = capsys.readouterr().out
    assert "1 entries read from last.html" in said and "0 entries read from words.txt. Copy the whole page" in said


def test_what_an_agent_found_on_the_web_says_how_much_is_hidden(project, github):
    names = [f"team{number}/app" for number in range(12)]
    (project / "entries.txt").write_text("\n".join(f"- App {name} | https://github.com/{name} | does it" for name in names), encoding="utf-8")
    github["known"] = {name: make_item(name) for name in names}
    github["found"] = {"raghack": [make_item(name, "raghack contoso") for name in [*names[:6], "x/1", "x/2"]]}  # our search knew half of them
    rivals = find_rivals.scan(project, places=[str(project / "entries.txt")])
    text = find_rivals.describe_coverage(rivals, get(project, "scanned"))
    assert len(rivals) == 14 and "Of 12 entries that we know from the web, our search had found 6" in text and "roughly 20 teams" in text


def test_reading_the_hackathon_keeps_links_to_possible_lists(project, monkeypatch):
    page = "<p>Rules</p><a href='/gallery'>Gallery</a><a href='https://github.com/contoso/RAG_Hack'>Hand in here</a><a href='/contact'>Contact</a>"
    monkeypatch.setattr(sources, "download", lambda address: httpx.Response(200, html=page, request=httpx.Request("GET", address)))
    sources.read_sources(project, ["https://hack.example/"])
    assert get(project, "links") == ["https://hack.example/gallery", "https://github.com/contoso/RAG_Hack"]


def test_projects_without_code_get_no_card(project, monkeypatch):
    monkeypatch.setattr(competitors, "fetch_card", lambda _, rival: {"name": rival["name"], "readme": "x", "files": 9})
    assert [card["name"] for card in competitors.fetch_cards(project, [{"name": "App 1", "page": "https://x.example"}, {"name": "a/b", "page": ""}])] == ["a/b"]


def test_two_pages_that_differ_only_after_the_question_mark_are_both_kept(project, monkeypatch, capsys):  # noqa: F811
    """The second one replaced the first, so its rules were gone, and the page said that both were read."""
    pages = {"https://hack.example/page?id=rules": "Weights: impact 40%", "https://hack.example/page?id=prizes": "First prize: 500 dollars"}
    monkeypatch.setattr(sources, "download", lambda address: httpx.Response(200, text=f"<p>{pages[address]}</p>", headers={"content-type": "text/html"}, request=httpx.Request("GET", address)))
    for _ in range(2):  # reading again replaces what this page said before
        assert sources.read_sources(project, [*pages]) == 2
    saved = [path.read_text(encoding="utf-8") for path in sources.sources_folder(project).glob("*.txt")]
    assert len(saved) == 2 and all(any(text in page for page in saved) for text in pages.values())


@pytest.mark.parametrize("raw", ["# Café".encode("utf-16"), "# Café".encode("utf-8")])
def test_a_readme_in_another_alphabet_stops_nothing(project, monkeypatch, raw):
    """Windows PowerShell writes a README in UTF-16. One of them ended every scan and every ranking."""
    monkeypatch.setattr(github_program.shutil, "which", lambda name: name)
    monkeypatch.setattr(github_program.subprocess, "run", lambda *_, **options: github_program.subprocess.CompletedProcess([], 0, raw + b"\xff", b""))
    assert github_program.run_gh(project, "api", "repos/a/b/readme").startswith("# Café")


def test_a_card_that_was_cut_off_is_read_again(project, monkeypatch):  # noqa: F811
    """Stop can end a scan while it writes. Then every later scan and ranking failed at this file."""
    monkeypatch.setattr(competitors, "run_gh", lambda *_: "# App")
    monkeypatch.setattr(competitors, "ask", lambda *_: {"tree": [{"path": "app.py", "type": "blob"}]})
    folder = competitors.cards_folder(project)
    folder.mkdir(parents=True)
    (folder / "asha__app.json").write_text('{"name": "asha/app", "read')
    rival = {"name": "asha/app", "pushed": "x", "description": "", "homepage": "", "license": ""}
    assert competitors.fetch_card(project, rival)["readme"] == "# App"


def test_a_scan_that_fails_in_an_unexpected_way_does_not_stop_the_step(github, project, monkeypatch, capsys):  # noqa: F811
    put(project, "brief", {**BRIEF, "deadline_time": NOW + 24 * HOUR})
    put(project, "scanned", {"time": NOW - 30 * HOUR})
    monkeypatch.setattr(find_rivals, "scan", lambda project: {}["search"])
    find_rivals.scan_if_old(project)
    assert "didn't work" in capsys.readouterr().out


def test_an_agent_decides_which_similar_projects_get_on_the_list(project, github):
    """A search for similar ideas once put 162 projects on the list that nobody had read. One of them was a music app."""
    put(project, "rivals", [{"name": "old/music-app", "description": "", "stars": 0, "pushed": "", "sure": "similar"}])
    music, menu = make_item("a/music", "Sign in, choose a language, search a video"), make_item("b/menu", "Reads menus aloud", description="Menu reader app")
    github["found"] = {"raghack": [make_item("c/rival", "raghack contoso"), make_item("d/links", "raghack contoso")], "menu reader": [music, menu]}
    put(project, "rivals", [*get(project, "rivals"), {"name": "b/menu", "description": "", "stars": 0, "pushed": "", "sure": "similar"}])  # it was never read, so the agent has to see it
    text = find_rivals.show_similar(project, ["menu reader"])
    assert "2 that aren't on our list" in text and text.index("b/menu") < text.index("a/music"), "the closest first"
    assert [rival["name"] for rival in find_rivals.scan(project)] == ["c/rival", "d/links"], "a search for words saves nothing, and what nobody read goes"

    github["known"] = {"b/menu": menu}
    with pytest.raises(ValueError, match="doesn't show these: b/made-up"):
        find_rivals.sort_out(project, keep=["b/menu", "b/made-up"])
    with pytest.raises(ValueError, match="Look at: x/unknown"):
        find_rivals.sort_out(project, drop=["x/unknown"])
    find_rivals.sort_out(project, keep=["b/menu"], drop=["D/links"])
    for rivals in (get(project, "rivals"), find_rivals.scan(project)):
        assert [(rival["name"], rival["sure"]) for rival in rivals] == [("c/rival", "named"), ("b/menu", "similar")], "also after another scan"
    assert "a/music" in find_rivals.show_similar(project, ["menu reader"]) and "b/menu" not in find_rivals.show_similar(project, ["menu reader"])


def test_similar_projects_are_not_counted_as_rivals():
    rivals = [{"name": f"team{number}/app", "sure": sure} for number, sure in enumerate(["listed", "named", "named", "likely", "similar", "similar"])]
    assert find_rivals.count_rivals(rivals) == 4
    assert "2 more projects do something similar" in find_rivals.describe_coverage(rivals, {})
    assert "do something similar" not in find_rivals.describe_coverage(rivals[:4], {})
