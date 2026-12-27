"""`allnighter look`: start a design for this project's video, so that no two videos look the same.

- Matching the project: Python reads the colours and fonts from the running app.
- Different: Python draws random directions. Agents that choose by themselves choose the same few styles again and again.
"""
import json
import random
import shutil
from pathlib import Path

from allnighter.board import get
from allnighter.browser import open_browser
from allnighter.own_app import NoAnswer, running

LOOKS = Path(__file__).parent / "looks"
WORLDS = (
    "a newspaper front page", "a museum label and its object", "a transit map", "a technical blueprint", "cut paper on a desk",
    "a field notebook", "a film's title sequence", "an exhibition poster", "a comic strip", "a flight departure board",
    "a cookbook page", "a scientific figure with callouts", "a chat between two people", "a board game", "a shop receipt that keeps printing",
    "a weather report", "a star chart", "an instruction leaflet", "a sports broadcast", "a filing cabinet of index cards",
)
LAYOUTS = (
    "one huge thing in the centre", "a split screen that moves its border", "everything along one long horizontal strip that the camera follows",
    "a strict grid that rearranges itself", "text at the edges and the product full screen", "one page that we zoom into and out of",
    "layers that pile up and are cleared away", "a narrow column with a lot of empty space",
)
MOTIONS = (
    "hard cuts on the spoken words", "one slow continuous camera move", "lines that draw themselves", "things that slide in like paper",
    "numbers and letters that flip", "masks that reveal what is behind them", "almost still, with one moving detail",
)
CAPTIONS = (
    "large words in the middle that are part of the design", "small and quiet at the bottom", "the current word marked like with a pen",
    "beside the product, like a margin note", "in a speech bubble or a label of that world",
)

# Runs inside the project's own page. Colours are returned as the browser writes them.
READ_DESIGN = """async () => {
  const canvas = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
  const toNumbers = (colour) => { canvas.clearRect(0, 0, 1, 1); canvas.fillStyle = colour; canvas.fillRect(0, 0, 1, 1); return [...canvas.getImageData(0, 0, 1, 1).data]; };
  const toHex = (colour) => "#" + toNumbers(colour).slice(0, 3).map((part) => part.toString(16).padStart(2, "0")).join("");
  const strength = (colour) => { const [r, g, b, a] = toNumbers(colour); return a < 128 ? 0 : (Math.max(r, g, b) - Math.min(r, g, b)) / 255; };
  const style = (element) => getComputedStyle(element);
  const solid = [document.body, document.documentElement].map((element) => style(element).backgroundColor).find((colour) => toNumbers(colour)[3] > 128);

  let accent = null, best = 0, radius = "0px";
  for (const element of document.querySelectorAll("button, a, [role=button], h1, h2, strong, svg")) {
    const box = element.getBoundingClientRect(), look = style(element);
    for (const [colour, weight] of [[look.backgroundColor, 2], [look.color, 1]]) {
      const score = strength(colour) * weight * Math.min(1, (box.width * box.height) / 4000);
      if (score > best) [accent, best] = [colour, score];
    }
    if (element.tagName === "BUTTON" && radius === "0px") radius = look.borderRadius;
  }

  // The fonts that this page really uses go into the file, because a browser doesn't share them between pages.
  const used = [...document.fonts].filter((font) => font.status === "loaded").map((font) => font.family.replace(/["']/g, "") + font.weight + font.unicodeRange);
  const faces = [], links = [];
  for (const sheet of document.styleSheets) {
    let rules;
    try { rules = [...sheet.cssRules]; } catch { if (sheet.href) links.push(sheet.href); continue; }
    for (const rule of rules.filter((rule) => rule instanceof CSSFontFaceRule)) {
      const get = (name) => rule.style.getPropertyValue(name);
      const key = get("font-family").replace(/["']/g, "") + (get("font-weight") || "normal") + (get("unicode-range") || "U+0-10FFFF");
      const address = /url\\(["']?([^"')]+)/.exec(get("src"))?.[1];
      if (!address || !used.includes(key) || faces.length >= 6) continue;
      const file = await (await fetch(new URL(address, sheet.href || location.href))).blob();
      const data = await new Promise((done) => { const reader = new FileReader(); reader.onload = () => done(reader.result); reader.readAsDataURL(file); });
      faces.push(`@font-face { font-family: ${get("font-family")}; font-weight: ${get("font-weight") || "normal"}; font-style: ${get("font-style") || "normal"}; src: url("${data}"); }`);
    }
  }
  const heading = document.querySelector("h1, h2") || document.body;
  return {
    values: {
      background: toHex(solid || "white"), text: toHex(style(document.body).color), accent: toHex(accent || style(document.body).color),
      font: style(document.body).fontFamily, "heading-font": style(heading).fontFamily, "heading-weight": style(heading).fontWeight, radius,
    },
    faces, links: links.filter((link) => /font/i.test(link)),
  };
}"""


def look_folder(project):
    return Path(project) / ".allnighter" / "video" / "look"


def read_design(address):
    """The colours, fonts and corners of the running project."""
    with open_browser() as browser:
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto(address, wait_until="networkidle")
        return page.evaluate(READ_DESIGN)


def write_design(folder, design):
    imports = [f'@import url("{link}");' for link in design["links"]]
    values = [f"  --{name}: {value};" for name, value in design["values"].items()]
    (folder / "design.css").write_text("\n".join([*imports, ":root {", *values, "}", *design["faces"]]) + "\n", encoding="utf-8")


def pick_directions(count=3):
    """Random directions that differ in every part."""
    parts = [random.sample(options, count) for options in (WORLDS, LAYOUTS, MOTIONS, CAPTIONS)]
    return [dict(zip(("world", "layout", "motion", "captions"), choice)) for choice in zip(*parts)]


def start_look(project, different):
    """Create the look's files if there are none, and return what the agent should do next."""
    folder = look_folder(project)
    folder.mkdir(parents=True, exist_ok=True)
    page = folder / "index.html"
    if not page.exists():
        shutil.copy(LOOKS / "blank.html", page)
    lines = [f"Design this file. Its comment explains everything you need: {page}"]

    address = (get(project, "demo") or {}).get("url")
    design = None
    try:
        if address:
            with running(project, address):
                design = read_design(address)
    except NoAnswer as error:
        lines.append(f"I couldn't read the project's design, because {error}")
    if design:
        write_design(folder, design)
        lines.append("The project's design is in design.css as CSS variables. Don't open that file, it can hold whole fonts: " + json.dumps(design["values"]))
    if different:
        lines.append("Don't copy the project's interface. Take one of these directions, or mix them, so that it fits the subject and its user:")
        lines += [f"{number}. The world of {item['world']}. Layout: {item['layout']}. Motion: {item['motion']}. Captions: {item['captions']}." for number, item in enumerate(pick_directions(), 1)]
        lines.append("Use the project's accent colour somewhere, so that the video and the product still belong together.")
    elif address:
        lines.append("Make the video feel like a part of the product: its colours, type, corners and spacing, and the shapes of its own interface.")
    else:
        lines.append("Save the project's address first to match its design: allnighter save demo <file>")
    return "\n".join(lines)
