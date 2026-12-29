"""Use the project like a person would, in a real browser. The demo check and the video share this.

A demo is a list of steps:
  {"go": "/"}  {"click": "Sign in"}  {"type": "hello", "into": "Message"}  {"press": "Enter"}
  {"see": "Welcome back"}  {"scroll": 600}  {"wait": 1.5}
"""
from contextlib import contextmanager
from pathlib import Path

STEP_TIMEOUT = 15_000  # milliseconds
MOST_WAIT = 60  # seconds
SLOW_ANSWER = 45_000  # milliseconds. A slow answer of an AI is no broken demo
INSTALL = 'This needs the browser tools. Install them with: uv tool install "allnighter[video] @ git+https://github.com/Krishiv1611/allnighter.git"'


@contextmanager
def open_browser(project=None):
    """Use Chrome or Edge if there is one, so nothing has to be downloaded. It has a camera and a microphone, which play a test
    picture and a beep. A clip in the project's .allnighter/camera.mjpeg takes the place of the picture."""
    camera = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"]
    if project and (clip := Path(project).resolve() / ".allnighter" / "camera.mjpeg").exists():
        camera.append(f"--use-file-for-fake-video-capture={clip}")
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise ValueError(INSTALL)
    with sync_playwright() as playwright:
        for channel in ("chrome", "msedge", None):
            try:
                browser = playwright.chromium.launch(channel=channel, args=camera)
                break
            except Error:
                continue
        else:
            raise ValueError("No browser found. Install Chrome, or run: playwright install chromium")
        try:
            yield browser
        finally:
            browser.close()


def make_address(address, place):
    """The project can live inside a folder, such as team.github.io/project, so "/" means its own first page."""
    if "://" in place:
        return place
    return address if place.strip("/") == "" else f"{address.rstrip('/')}/{place.lstrip('/')}"


def find_target(page, name):
    """Find something the way a person describes it: a button, a link, a tab, or any text. A heading that says the same is no button."""
    if name.startswith("css="):
        return page.locator(name).first
    target = page.get_by_role("button", name=name)
    for role in ("link", "tab", "menuitem", "checkbox", "radio", "option"):
        target = target.or_(page.get_by_role(role, name=name))
    target = target.filter(visible=True)
    anything = target.or_(page.get_by_text(name)).first
    try:
        anything.wait_for(state="visible", timeout=STEP_TIMEOUT)
    except Exception:  # Playwright's own kind, which is only there if it's installed
        return anything  # the click then says what is missing
    return target.first if target.count() else anything


def find_field(page, name):
    if name.startswith("css="):
        return page.locator(name).first
    return page.get_by_label(name).or_(page.get_by_placeholder(name)).first


def do_step(page, address, step, before_action=lambda target: None, typing_delay=0):
    """Do one step. before_action lets the video move its pointer first."""
    if "go" in step:
        page.goto(make_address(address, step["go"]), wait_until="load")
    elif "click" in step:
        target = find_target(page, step["click"])
        before_action(target)
        target.click(timeout=STEP_TIMEOUT)
    elif "type" in step:
        field = find_field(page, step["into"])
        before_action(field)
        field.click(timeout=STEP_TIMEOUT)
        field.press_sequentially(step["type"], delay=typing_delay)
    elif "press" in step:
        page.keyboard.press(step["press"])
    elif "see" in step:
        page.get_by_text(step["see"]).first.wait_for(state="visible", timeout=SLOW_ANSWER)
    elif "scroll" in step:
        page.mouse.wheel(0, step["scroll"])
    elif "wait" in step:
        if step["wait"] > MOST_WAIT:  # an agent that thought of milliseconds waited 20 minutes
            raise ValueError(f'"wait" counts seconds, and {MOST_WAIT} is the most. To wait for a text, use "see".')
        page.wait_for_timeout(step["wait"] * 1000)
    else:
        raise ValueError(f"I don't know this demo step: {step}")
