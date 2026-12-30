import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
s=Path(sys.argv[1])
for out,names,cols,w,h in (("s1",["d-task","d-tests","d-rules","d-idea","d-rank","d-first"],2,1280,2600),("s2",["d-dock","d-entry","d-proof","d-people","d-agents","d-video"],2,1280,2600),("s3",["p-tasks","p-task","p-chat-done","p-first"],4,390,844)):
    (s/"x.html").write_text(f"<body style='margin:0;background:#888;display:grid;grid-template-columns:repeat({cols},{w}px);gap:12px'>"+"".join(f"<img src='{n}.png'>" for n in names))
    with sync_playwright() as p:
        b=p.chromium.launch(channel="chrome"); g=b.new_page(viewport={"width":cols*w+12*(cols-1),"height":h}); g.goto((s/"x.html").as_uri()); g.wait_for_timeout(300); g.screenshot(path=s/f"{out}.png"); b.close()
