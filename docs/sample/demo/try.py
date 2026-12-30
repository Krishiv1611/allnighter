import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(sys.argv[1]); url=Path("demo.html").resolve().as_uri()
with sync_playwright() as p:
    b=p.chromium.launch(channel="chrome"); g=b.new_page(viewport={"width":1280,"height":860},color_scheme="light"); g.on("pageerror",lambda e:print("ERROR",e))
    g.goto(url+"#/overview"); g.locator("#fab").click(); g.wait_for_timeout(200); g.screenshot(path=out/"t-dock.png"); g.keyboard.press("Escape")
    g.locator(".now [data-act=pilot]").click(); g.get_by_role("link",name="Watch it work").click(); g.wait_for_timeout(5600); g.screenshot(path=out/"t-watch.png")
    g.goto(url+"#/overview"); g.get_by_text("The agents are done for now").wait_for(timeout=25000); print("autopilot ends")
    g.get_by_role("button",name="I'll do it").first.click(); g.get_by_role("button",name="Undo").click(); print("undo works", g.get_by_role("button",name="I'll do it").count())
    g.keyboard.press("Control+k"); g.locator("#q").fill("rank"); g.keyboard.press("Enter"); g.wait_for_timeout(200); print(g.evaluate("location.hash"))
    g.reload(); g.goto(url+"#/chat"); g.locator("#mode").click(); g.get_by_text("Shows you a plan").click(); g.locator("#say").fill("/next"); g.locator("#say").press("Enter"); g.get_by_role("button",name="Do it",exact=True).last.click(); g.wait_for_timeout(1500); g.locator("#say").fill("and make it red"); g.locator("#say").press("Enter"); g.wait_for_timeout(300); print("queued", g.get_by_text("Waits until the agent is ready").count()); g.screenshot(path=out/"t-plan.png"); g.keyboard.press("Escape"); g.wait_for_timeout(2500); print("stopped", g.get_by_text("Stopped.").count())
    b.close()
