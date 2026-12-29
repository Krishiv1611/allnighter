"""`allnighter browse`: use the project in a real browser and see what a person would see. For agents that test it.

It knows the steps of a demo (see browser.py), and four more that testers need:
  {"reload": true}  {"back": true}  {"offline": true}  {"run": "document.title"}
"""
import json
from pathlib import Path

from allnighter.board import get
from allnighter.browser import do_step, open_browser
from allnighter.checks import SIZES
from allnighter.own_app import NoAnswer, running

SHOWN = 4000  # characters of the page's text


def do_one(page, address, step):
    """Do one step. Returns what it says, which is only something for "run"."""
    if "reload" in step:
        page.reload(wait_until="load")
    elif "back" in step:
        page.go_back(wait_until="load")
    elif "offline" in step:
        page.context.set_offline(bool(step["offline"]))
    elif "run" in step:
        return f": {json.dumps(page.evaluate(step['run']), ensure_ascii=False)[:1000]}"
    else:
        do_step(page, address, step)
    return ""


def browse(project, steps, address="", is_phone=False):
    """Do these steps in a fresh browser. Returns what happened, as text. The picture shows the end."""
    address = address or (get(project, "demo") or {}).get("url", "")
    if not address:
        raise ValueError("Say where the project runs: allnighter browse steps.json --url http://localhost:3000")
    if not isinstance(steps, list) or not all(isinstance(step, dict) for step in steps):
        raise ValueError('The steps are a JSON list, such as [{"click": "Try it"}, {"see": "Result"}]')
    picture = Path(project) / ".allnighter" / "check" / "browse.png"
    picture.parent.mkdir(parents=True, exist_ok=True)
    width, height = SIZES["phone" if is_phone else "desktop"]
    lines, troubles = [], []
    try:
        with running(project, address), open_browser(project) as browser:
            page = browser.new_page(viewport={"width": width, "height": height})
            page.on("pageerror", lambda error: troubles.append(f"error in the page: {error}"))
            page.on("console", lambda message: troubles.append(f"console: {message.text}") if message.type == "error" else None)
            page.on("response", lambda answer: troubles.append(f"{answer.status} from {answer.url}") if answer.status >= 400 else None)
            page.on("dialog", lambda dialog: troubles.append(f"the page asked: {dialog.message}") or dialog.accept())
            for step in steps if steps and "go" in steps[0] else [{"go": "/"}, *steps]:
                try:
                    lines.append(f"OK      {json.dumps(step, ensure_ascii=False)}{do_one(page, address, step)}")
                except Exception as error:  # Playwright has many kinds of errors, and for a tester each is a result
                    lines.append(f"FAILED  {json.dumps(step, ensure_ascii=False)}: {str(error).splitlines()[0][:300]}")
                    break
            page.wait_for_timeout(500)  # until the last answer is drawn
            text = page.inner_text("body") if page.url != "about:blank" else ""
            lines += [f"TROUBLE {trouble[:300]}" for trouble in dict.fromkeys(troubles)]
            lines += [f"The page is now {page.url} and says:", text[:SHOWN] or "nothing"]
            page.screenshot(path=picture)
            lines.append(f"Look at it: {picture}")
    except NoAnswer as error:
        raise ValueError(str(error))
    return "\n".join(lines)
