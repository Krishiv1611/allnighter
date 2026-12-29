import sys, time
from playwright.sync_api import sync_playwright
def text(page, agent): return page.evaluate("a => { const b = terminals[a].buffer.active; return Array.from({length: b.length}, (_, i) => b.getLine(i).translateToString(true)).filter(Boolean).join('\\n') }", agent)
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome"); page = browser.new_page(viewport={"width": 1400, "height": 640})
    page.on("console", lambda m: m.type == "error" and print("console:", m.text))
    page.goto("http://127.0.0.1:8860/"); page.wait_for_timeout(9000); page.screenshot(path="1.png")
    for agent in ("claude", "antigravity"): print("---", agent); print(text(page, agent)[:900])
    page.locator("#claude").click(); page.keyboard.press("ArrowDown"); page.wait_for_timeout(700); page.screenshot(path="2.png")  # only moves the choice, confirms nothing
    print("--- after one arrow key"); print(text(page, "claude")[-260:])
    browser.close()
