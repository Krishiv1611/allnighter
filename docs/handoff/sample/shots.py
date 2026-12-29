"""Pictures of pages. Run it WITHOUT env.sh, because Chrome needs the real home.
Usage: shots.py <port> <folder> [--dark] [--phone] [page ...]     Without pages: all of them. It also reports errors in the console and pages that scroll sideways."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
words = [w for w in sys.argv[1:] if not w.startswith("--")]
port, folder, pages = words[0], Path(words[1]), words[2:] or ["tonight", "rules", "research", "idea", "build", "check", "proof", "rank", "video", "submit", "team", "agents"]
folder.mkdir(parents=True, exist_ok=True)
phone = "--phone" in sys.argv
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 390, "height": 844} if phone else {"width": 1280, "height": 820}, color_scheme="dark" if "--dark" in sys.argv else "light", device_scale_factor=1)
    page.on("console", lambda m: m.type == "error" and print("  console:", m.text)); page.on("pageerror", lambda e: print("  error:", e))
    for name in pages:
        page.goto(f"http://127.0.0.1:{port}/#/{name}"); page.wait_for_timeout(1300)
        if page.evaluate("document.documentElement.scrollWidth > innerWidth + 1"): print("  scrolls sideways:", name)
        page.screenshot(path=folder / f"{name}.png", full_page=True); print(name)
    browser.close()
