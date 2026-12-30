import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(sys.argv[1]); out.mkdir(parents=True,exist_ok=True); url=Path("demo.html").resolve().as_uri()
with sync_playwright() as p:
    b=p.chromium.launch(channel="chrome")
    for name,size,scheme in (("d",(1280,860),"light"),("k",(1280,860),"dark"),("p",(390,844),"light")):
        g=b.new_page(viewport={"width":size[0],"height":size[1]},color_scheme=scheme)
        g.on("pageerror",lambda e:print("ERROR",e)); g.on("console",lambda m:m.type=="error" and print("console",m.text))
        scheme=="dark" and g.goto(url) and g.evaluate("ACT.theme()")
        for page in "overview chat tasks rules research idea tests proof rank video entry people agents activity".split():
            g.goto(url+"#/"+page); g.wait_for_timeout(120)
            if g.evaluate("document.documentElement.scrollWidth>innerWidth+1"): print("sideways",name,page)
            if name=="d" or page in("overview","chat","tasks","tests"): g.screenshot(path=out/f"{name}-{page}.png")
        g.goto(url+"#/tasks"); g.locator("[data-act=open]").nth(4).click(); g.wait_for_timeout(100); g.screenshot(path=out/f"{name}-task.png"); g.keyboard.press("Escape")
        assert g.locator("#panel").is_hidden()
        g.goto(url+"#/chat"); g.locator("#say").fill("/f"); g.wait_for_timeout(80); g.screenshot(path=out/f"{name}-slash.png")
        g.locator("#say").press("Enter"); g.locator("#say").press("Enter"); g.wait_for_timeout(8200); g.screenshot(path=out/f"{name}-work.png")
        g.locator(".changes").wait_for(timeout=20000); g.wait_for_timeout(300); g.screenshot(path=out/f"{name}-chat-done.png")
        g.goto(url+"#/overview"); g.reload(); g.locator(".now [data-act=pilot]").click(); g.wait_for_timeout(4000); g.screenshot(path=out/f"{name}-pilot.png")
        (name!="p") and g.locator("#fab").click(); g.wait_for_timeout(200); g.screenshot(path=out/f"{name}-dock.png"); g.keyboard.press("Escape")
        g.locator(".demo button").nth(1).click(); g.wait_for_timeout(100); g.screenshot(path=out/f"{name}-first.png"); g.close()
    b.close()
