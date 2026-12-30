"""Measures clutter on every page at 1280 x 820 (and sideways scrolling at 390).

Step 1 of the calm-look plan. Each page is marked expected-to-fail until its
redesign step removes the mark.
"""
import threading
import pytest
import uvicorn

from allnighter import web
from allnighter.board import put
from allnighter.web import create_app
from tests.test_hackathon import TASK, prepare
from tests.test_plan_page import FakeWorker, add_teammates, wait_for

BUDGET = {
    "words": 140,
    "controls": 20,
    "filled": 1,
    "font_sizes": 4,
    "boxes": 0,
    "contrast": 4.5,
}

# Pages to measure; remove xfail as each step lands.
PAGES = [
    pytest.param("tonight", marks=pytest.mark.xfail(reason="Step 4: Now", strict=False)),
    pytest.param("build", marks=pytest.mark.xfail(reason="Step 5: Tasks", strict=False)),
    pytest.param("rank", marks=pytest.mark.xfail(reason="Step 6: Score", strict=False)),
    pytest.param("check", marks=pytest.mark.xfail(reason="Step 6: Score", strict=False)),
    pytest.param("proof", marks=pytest.mark.xfail(reason="Step 6: Score", strict=False)),
    pytest.param("submit", marks=pytest.mark.xfail(reason="Step 7: Submit", strict=False)),
    pytest.param("video", marks=pytest.mark.xfail(reason="Step 7: Submit", strict=False)),
    pytest.param("idea", marks=pytest.mark.xfail(reason="Step 7: Plan", strict=False)),
    pytest.param("rules", marks=pytest.mark.xfail(reason="Step 7: Plan", strict=False)),
    pytest.param("research", marks=pytest.mark.xfail(reason="Step 7: Plan", strict=False)),
    pytest.param("team", marks=pytest.mark.xfail(reason="Step 8: Team", strict=False)),
    pytest.param("settings", marks=pytest.mark.xfail(reason="Step 8: Settings", strict=False)),
]

MEASURE_JS = r"""() => {
  const vh = window.innerHeight, vw = window.innerWidth;
  const visible = (el) => {
    if (!el || el.hidden) return false;
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity) === 0) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw;
  };
  const excluded = (el) => Boolean(el.closest('.ask, #talk, dialog, form, .for-readers, details[open]'));
  const parseRgb = (str) => {
    const m = str && str.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/);
    if (!m) return null;
    return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
  };
  const lum = ([r, g, b]) => {
    const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const contrast = (fg, bg) => {
    const l1 = lum(fg), l2 = lum(bg);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  };
  const effectiveBg = (el) => {
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const c = parseRgb(getComputedStyle(cur).backgroundColor);
      if (c && c[3] > 0.5) return c;
      cur = cur.parentElement;
    }
    return [0, 0, 0, 1];
  };

  // Words visible in the first screen (excluding Ask, forms, open details, sr-only)
  let words = 0;
  const sizes = new Set();
  let minContrast = 21;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    const text = node.textContent.trim();
    if (!text) continue;
    const el = node.parentElement;
    if (!visible(el) || excluded(el)) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    const rect = range.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0 || rect.bottom <= 0 || rect.top >= vh) continue;
    words += text.split(/\s+/).filter(Boolean).length;
    if (!el.closest('code, pre')) {
      const s = getComputedStyle(el);
      sizes.add(Math.round(parseFloat(s.fontSize)));
      const fg = parseRgb(s.color);
      const bg = effectiveBg(el);
      if (fg && bg && fg[3] > 0.8 && !el.closest('button:disabled')) {
        minContrast = Math.min(minContrast, contrast(fg, bg));
      }
    }
  }

  // Controls visible on the first screen (includes nav)
  const controls = [...document.querySelectorAll('a[href], button, summary, [role="switch"], input, select, textarea')]
    .filter((el) => visible(el) && !el.closest('.ask, #talk, dialog, .for-readers'));

  // Filled buttons (background differs noticeably from effective parent bg and is opaque)
  const filled = controls.filter((el) => {
    if (!el.matches('button, a.button') || el.matches(':disabled')) return false;
    const bg = parseRgb(getComputedStyle(el).backgroundColor);
    const parentBg = effectiveBg(el.parentElement);
    if (!bg || bg[3] < 0.8) return false;
    const diff = Math.abs(bg[0] - parentBg[0]) + Math.abs(bg[1] - parentBg[1]) + Math.abs(bg[2] - parentBg[2]);
    return diff > 60 && el.classList.contains('main');
  });

  // Boxes with a visible border on all 4 sides (except fields & buttons)
  const boxes = [...document.querySelectorAll('*')].filter((el) => {
    if (!visible(el) || excluded(el)) return false;
    if (el.matches('input, textarea, select, button, a, .switch, .face, .count, .label, .turning')) return false;
    const s = getComputedStyle(el);
    return ['Top', 'Right', 'Bottom', 'Left'].every((side) => {
      const w = parseFloat(s[`border${side}Width`]);
      const c = parseRgb(s[`border${side}Color`]);
      return w >= 1 && s[`border${side}Style`] !== 'none' && (!c || c[3] > 0.1);
    });
  });

  return {
    words,
    controls: controls.length,
    filled: filled.length,
    font_sizes: [...sizes].sort((a, b) => a - b),
    boxes: boxes.length,
    contrast: Math.round(minContrast * 10) / 10,
    scrollWidth: document.documentElement.scrollWidth,
  };
}"""


def fill_full_project(project):
    tasks = [
        {**TASK, "title": f"Feature task {i}: build a complete and very clear flow for users and judges with detailed explanation", "first": i == 0}
        for i in range(20)
    ] + [
        {**TASK, "title": f"Person task {i}: ask a real user to try the flow and confirm what worked well", "by_hand": True, "kind": "evidence", "until": "Thu 12:00"}
        for i in range(10)
    ]
    prepare(project, *tasks)
    put(project, "rivals", [{"name": f"team{i}/app", "title": f"Rival {i}", "description": "A project", "page": f"https://example.com/{i}"} for i in range(30)])
    put(project, "ranking", {
        "rank": 12, "of": 31, "total": 62.5, "code_version": "old", "time": 1,
        "confidence": "medium", "summary": "Good progress, needs live link.", "why": "Missing live link and video.",
        "gaps": [
            {"criterion": "Technical", "weight": 25, "ours": 5.0, "best": 8.5, "note": "Needs polish"},
            {"criterion": "Impact", "weight": 30, "ours": 6.0, "best": 8.0, "note": "Needs proof"},
            {"criterion": "Presentation", "weight": 10, "ours": 4.0, "best": 8.0, "note": "Needs video"},
        ],
        "table": [{"rank": 1, "name": "Best", "total": 84.0, "strongest": "Technical", "without_video": 78.0}],
    })
    put(project, "check", {"code_version": "old", "passed": ["build"], "problems": ["Live link missing", "One test failed"], "skipped": []})
    put(project, "submission", {"text": "Draft answers", "must": {"video": "https://youtu.be/example"}})


@pytest.fixture(scope="module")
def calm_page(tmp_path_factory):
    pytest.importorskip("playwright")
    import subprocess
    from allnighter.browser import open_browser
    from allnighter.setup_project import turn_on

    project = tmp_path_factory.mktemp("calm")
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    (project / "app.py").write_text("x = 1\n")
    turn_on(project, ["pytest"], [])
    fill_full_project(project)
    worker = FakeWorker(project)
    server = uvicorn.Server(uvicorn.Config(create_app(project, worker), port=0, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    wait_for(lambda: server.started)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        with open_browser() as browser:
            page = browser.new_page(viewport={"width": 1280, "height": 820})
            page.go = lambda name: page.goto(f"http://127.0.0.1:{port}/#/{name}")
            add_teammates(page)
            yield page
    finally:
        server.should_exit = True


@pytest.mark.parametrize("page_name", PAGES)
def test_page_fits_calm_budget(calm_page, page_name):
    calm_page.set_viewport_size({"width": 1280, "height": 820})
    calm_page.go(page_name)
    calm_page.wait_for_function("!document.body.classList.contains('loading')")
    calm_page.wait_for_timeout(150)
    data = calm_page.evaluate(MEASURE_JS)

    calm_page.set_viewport_size({"width": 390, "height": 844})
    calm_page.wait_for_timeout(100)
    phone_scroll = calm_page.evaluate("document.documentElement.scrollWidth")

    failures = []
    if data["words"] > BUDGET["words"]:
        failures.append(f"words {data['words']} > {BUDGET['words']}")
    if data["controls"] > BUDGET["controls"]:
        failures.append(f"controls {data['controls']} > {BUDGET['controls']}")
    if data["filled"] > BUDGET["filled"]:
        failures.append(f"filled {data['filled']} > {BUDGET['filled']}")
    if len(data["font_sizes"]) > BUDGET["font_sizes"]:
        failures.append(f"font_sizes {len(data['font_sizes'])} {data['font_sizes']} > {BUDGET['font_sizes']}")
    if data["boxes"] > BUDGET["boxes"]:
        failures.append(f"boxes {data['boxes']} > {BUDGET['boxes']}")
    if data["contrast"] < BUDGET["contrast"]:
        failures.append(f"contrast {data['contrast']} < {BUDGET['contrast']}")
    if phone_scroll > 390:
        failures.append(f"phone scrollWidth {phone_scroll} > 390")
    assert not failures, f"{page_name}: " + ", ".join(failures)
