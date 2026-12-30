"""A half-finished hackathon for a team of three, made with Allnighter's own functions. Nothing here touches GitHub."""
import json, os, shutil, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

E = Path(__file__).parent
from allnighter.board import put, read_board
from allnighter.cli import connect_agents
from allnighter.hackathon import add_note, choose_idea, finish_task, read_tasks, save
from allnighter.judge import save_ranking
from allnighter.settings import read_settings, write_settings
from allnighter.team_sync import allnighter_file, fetch_everything, save_for_team, write_json
from allnighter import evidence

def git(folder, *a): return subprocess.run(["git", "-c", "user.name=Asha", "-c", "user.email=asha@example.com", *a], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()

work = E / "work"
if work.exists(): sys.exit("work exists already")
for name in ("asha", "ravi", "meera"): (work / name).mkdir(parents=True)
git(work, "init", "-q", "--bare", "-b", "main", "origin.git"); git(work, "init", "-q", "--bare", "-b", "main", "team.git")

p = work / "asha" / "menu-guard"
git(work, "clone", "-q", str(work / "origin.git"), str(p))
(p / "tests").mkdir()
(p / "app.py").write_text('''"""MenuGuard: paste a menu, choose an allergy, and see which dishes are dangerous."""
import html
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from rules import find_dangers

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>MenuGuard</title><style>body{{font:18px system-ui;max-width:640px;margin:2rem auto;padding:0 1rem}}textarea,input{{width:100%;box-sizing:border-box}}</style>
<h1>MenuGuard</h1><form><label for="menu">The menu</label><textarea id="menu" name="menu" rows="5">{menu}</textarea>
<label for="allergy">Allergy</label><input id="allergy" name="allergy" value="{allergy}"><button>Check the menu</button></form>
<button type="button">Share</button><p>{answer}</p></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        words = parse_qs(urlparse(self.path).query)
        menu, allergy = words.get("menu", [""])[0], words.get("allergy", [""])[0]
        found = find_dangers(menu, allergy) if menu and allergy else []
        answer = f"Danger: {', '.join(found)}" if found else "Nothing dangerous found" if menu else ""
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(PAGE.format(menu=html.escape(menu), allergy=html.escape(allergy), answer=html.escape(answer)).encode())

    def log_message(self, *arguments):
        pass


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(os.environ.get("PORT", 8819))), Handler).serve_forever()
''', encoding="utf-8")
(p / "rules.py").write_text('HIDDEN = {"peanut": ["satay", "pad thai"], "milk": ["paneer", "raita", "lassi"], "egg": ["mayonnaise"]}\n\n\ndef find_dangers(menu, allergy):\n    words = [allergy.lower(), *HIDDEN.get(allergy.lower(), [])]\n    return [dish.strip() for dish in menu.splitlines() if any(word in dish.lower() for word in words)]\n', encoding="utf-8")
(p / "tests" / "conftest.py").write_text("import sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).parent.parent))\n")
(p / "tests" / "test_rules.py").write_text('from rules import find_dangers\n\n\ndef test_hidden_peanut():\n    assert find_dangers("Pad Thai\\nRice", "peanut") == ["Pad Thai"]\n')
(p / "README.md").write_text("# MenuGuard\n\nWarns parents of kids with allergies which dishes on a menu are dangerous.\n\n## Install\n\n```bash\ngit clone https://example.com/menu-guard\npython app.py\n```\n\n5 parents tried it. It found 17 of 20 hidden allergens.\n", encoding="utf-8")
(p / ".gitignore").write_text(".env\n__pycache__/\n.pytest_cache/\n")
git(p, "add", "-A"); git(p, "commit", "-qm", "feat: check a menu for one allergy"); git(p, "push", "-q", "-u", "origin", "main")
for name in ("ravi", "meera"): git(work, "clone", "-q", str(work / "origin.git"), str(work / name / "menu-guard"))
for name in ("asha", "ravi", "meera"):
    folder = work / name / "menu-guard"
    git(folder, "config", "user.name", name.title()); git(folder, "config", "user.email", f"{name}@example.com")
    connect_agents(folder, ["python -m pytest -q"], None, "python app.py")
    write_json(allnighter_file(folder, "team.json"), {"repository": "asha/menu-guard-allnighter", "url": str(work / "team.git"), "me": name})
    put(folder, f"person/{name}", {"agents": ["claude", "codex"]})

now = datetime.now(timezone(timedelta(hours=5, minutes=30))).replace(microsecond=0)
save(p, "brief", {
    "name": "Monsoon Hacks 2026", "organiser": "Monsoon Labs", "sources": ["https://example.com/monsoon"],
    "begins": (now - timedelta(hours=15)).isoformat(), "deadline": (now + timedelta(hours=9)).isoformat(),
    "criteria": [{"name": "Impact", "weight": 40, "means": "helps real people"}, {"name": "Technical depth", "weight": 30, "means": "hard parts solved"}, {"name": "Demo", "weight": 30, "means": "clear and working"}],
    "must": ["public repository", "video under 3 minutes", "live demo link"], "frontend": True, "video_seconds": 180, "judging": "video first, then a 3 minute pitch",
    "sponsors": [{"tool": "Gemini API", "counts": "prize", "why": "Best use of Gemini", "credits": "300 dollars for each team", "claim": "https://example.com/credits"}], "tracks": ["Health: 50,000 rupees"],
})
put(p, "brief", {**read_board(p)["brief"], "started": time.time() - 15 * 3600})  # the sun on the page Now stands where the hackathon is
save(p, "winners", {"projects": [{"name": "PillPal", "event": "Monsoon Hacks 2025", "prize": "1st", "what": "reads prescriptions aloud"}], "lessons": ["Winners named one user"], "crowded": ["recipe chat bots"], "open": ["menus on paper"],
    "judges": {"how": "Three judges watch every video, then the best ten teams pitch live for 3 minutes. That nobody opens the code is our guess.", "notice": ["Tired of chat bots: most entries last year were one", "They ask who used it, so a real parent counts"], "people": [
        {"who": "Dr. Leela Nair", "work": "head of a children's hospital", "cares": "whether a parent can use it alone at night", "source": "https://example.com/leela"},
        {"who": "An engineer of the sponsor", "work": "developer relations, a guess from last year", "cares": "a use of the tool that nothing else could do", "source": ""}]}})
rivals = [{"name": f"team{n}/{word}", "title": word, "description": text, "sure": sure, "page": "", "stars": 0, "shows": 0, "pushed": "2026-12-28T10:00:00Z", "homepage": "", "license": ""} for n, (word, text, sure) in enumerate([
    ("allergy-lens", "Scans food labels for allergens", "named"), ("safe-plate", "Restaurant finder for allergies", "named"), ("chef-bot", "Recipe chat bot", "likely"), ("dose-buddy", "Reminds parents of medicine", "named"), ("leaf-doctor", "Finds plant diseases", "similar")])]
put(p, "rivals", rivals)
put(p, "scanned", {"time": time.time() - 5 * 3600, "words": [], "problems": {}, "sources": {}})
idea = lambda name, line: {"name": name, "one_line": line, "user": "Parents of a child with a food allergy, in a restaurant", "main_path": "paste a menu, choose the allergy, see dangerous dishes", "moment": "a real menu turns red where the nuts are", "features": ["Menu check", "Warning"], "different": "knows hidden ingredients",
    "evidence": ["5 parents try it"], "hours": 8, "risk": "menus are messy", "tried": "OK: typed 3 real menus, and every dish with nuts was found", "scores": {"Impact": 8, "Technical depth": 6, "Demo": 8}, "sponsors": {"Gemini API": "reads the photo of a menu"},
    "need": [{"quote": "I carry a card in four languages", "source": "https://example.com/a", "seen": "yes"}, {"quote": "The waiter only guessed what was in it", "source": "https://example.com/b", "seen": "no"}],
    "rivals": [{"name": "team0/allergy-lens", "does": "labels", "lacks": "menus"}]}
save(p, "ideas", [idea("MenuGuard", "Shows parents which dishes on a menu are dangerous for their child."), idea("Ward Whisper", "Turns a nurse's spoken notes into a handover.")])
put(p, "council", {name: {"total": total, "rules": total + 3, "human": total - 7, "said": [{"agent": "claude", "retell": "the one where the menu turns red", "doubt": "what if it misses a nut?", "loses": "menus are messy photos", "exists": "Fig app", "test_first": "read one real photo"}]} for name, total in (("MenuGuard", 68.3), ("Ward Whisper", 61.7))})
put(p, "vote/asha", "MenuGuard")
choose_idea(p, "MenuGuard", "asha")
save(p, "tasks", [
    {"title": "Main path: paste a menu and see the dangerous dishes", "done_when": "The test passes and the page shows a warning", "kind": "feature", "first": True, "files": ["app.py", "rules.py"], "person": "asha"},
    {"title": "Warn the parent on the phone", "done_when": "A warning appears without opening the page", "kind": "feature", "files": ["alerts.py"], "person": "asha", "agent": "claude"},
    {"title": "Read a photo of a menu with the Gemini API", "done_when": "One real photo gives the right dishes", "kind": "feature", "files": ["photo.py"], "person": "ravi", "agent": "codex"},
    {"title": "Make the warning readable on a phone", "done_when": "It fits a 390 pixel screen", "kind": "design", "files": ["style.css"], "person": "meera"},
    {"title": "Put the app online", "done_when": "Everybody can open its link", "kind": "feature", "by_hand": True},
])
tasks = {t["title"]: i for i, t in read_tasks(read_board(p)).items()}
finish_task(p, tasks["Main path: paste a menu and see the dangerous dishes"], "It works, checked with 1 test", "asha")
save(p, "demo", {"url": "http://127.0.0.1:8819", "steps": [{"type": "Pad Thai", "into": "The menu"}, {"type": "peanut", "into": "Allergy"}, {"click": "Check the menu"}, {"see": "Danger: Pad Thai"}]})
add_note(p, "The API key lives in .env as GEMINI_KEY. Never print it.")
put(p, "proof_plan", {"chosen": [], "others": [], "seen": ["users"], "time": time.time()})
print("seeded", json.dumps(tasks, indent=1))
for name in ("asha", "ravi", "meera"): save_for_team(work / name / "menu-guard"); 
for name in ("asha", "ravi", "meera"): fetch_everything(work / name / "menu-guard")
for name in ("asha", "ravi", "meera"):
    b = read_board(work / name / "menu-guard"); print(name, "sees", len(b), "values, people:", [k for k in b if k.startswith("person/")])
    print("  state", json.loads(allnighter_file(work / name / "menu-guard", "team_state.json").read_text())["problem"] or "no problem")

# ---- more, so that every page has something to show
version = __import__("allnighter.code_version", fromlist=["x"]).get_code_version(p)
put(p, "check", {"time": time.time() - 900, "code_version": version, "passed": ["python -m pytest -q", "no known secrets in the files", "the demo, on a computer and on a phone"], "problems": ['Dead button on the first page: "Share" does nothing when a judge clicks it. Make it work, or take it out.'], "skipped": [], "person": [], "tries": {}, "pictures": False, "tested": True})
put(p, "evidence/a1", {"claim": "17 of 20 hidden allergens found", "proof": "evidence/17-of-20.md", "verified": True, "measured": True, "how": "measured on 28 December: 17 of 20", "time": time.time() - 3000})
put(p, "evidence/a2", {"claim": "5 parents tried it", "proof": "docs/parents.jpg", "verified": False, "attached": True, "how": "the file exists", "time": time.time() - 2000})
put(p, "submission", {"text": "# MenuGuard\n\nWarns parents which dishes on a menu are dangerous.", "must": {"public repository": "https://github.com/asha/menu-guard", "video under 3 minutes": "https://youtu.be/xxxx", "live demo link": "yes, it is live"}})
put(p, "history", [{"time": time.time() - h * 3600, "rank": r, "total": t} for h, r, t in ((9, 5, 48.0), (6, 4, 55.5), (2, 2, 66.0))])
for name in ("asha", "ravi", "meera"): save_for_team(work / name / "menu-guard")
for name in ("asha", "ravi", "meera"): fetch_everything(work / name / "menu-guard")
print("ready: work/asha/menu-guard, work/ravi/menu-guard, work/meera/menu-guard")
