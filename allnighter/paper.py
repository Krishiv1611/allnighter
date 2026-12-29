"""`allnighter paper`: slides or a document that we must hand in, as a file that the form accepts.

An agent writes a page of HTML, and the browser that records our demo prints it. So slides need no other program.
"""
import re
import shutil
import time
from pathlib import Path

from allnighter.board import get, put
from allnighter.dates import FILES, describe_due, name_paper

HOME = Path(".allnighter") / "hand-in"
EMPTY = 1000  # bytes. No real file is smaller


def count_pages(pdf):
    """How many pages a PDF has, or 0 if nobody can see it from outside."""
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", Path(pdf).read_bytes()))


def print_pdf(source, target):
    from allnighter.browser import open_browser

    with open_browser() as browser:
        page = browser.new_page()
        page.goto(Path(source).resolve().as_uri(), wait_until="load")
        wide = page.evaluate("[...document.querySelectorAll('section')].filter((slide) => slide.scrollWidth > slide.clientWidth + 1 || slide.scrollHeight > slide.clientHeight + 1).length")
        slides = page.locator("section").count()
        page.pdf(path=target, print_background=True, prefer_css_page_size=True)
        page.close()
    if wide:
        return f"On {wide} pages something is cut off. Shorten it there"
    if slides and count_pages(target) != slides:  # one line too much moves every later slide
        return f"{slides} slides became {count_pages(target)} pages, so they are shifted. Use the <style> from allnighter how paper, and put nothing outside of the sections (a document has no <section>)"
    return ""


def save_paper(project, what, file, person="me"):
    """Check the file, and keep it for the person who uploads it. Returns what to tell the agent."""
    papers = (get(project, "brief") or {}).get("hand_ins") or []
    item = next((item for item in papers if name_paper(item["what"]) == name_paper(what)), None)
    if item is None:
        raise ValueError(f"The rules know no such file. They want: {'; '.join(item['what'] for item in papers) or 'none'}")
    source, form = Path(project, file), item.get("form", "")
    if not source.is_file():
        raise ValueError(f"There is no file {file}.")
    folder = Path(project) / HOME
    folder.mkdir(parents=True, exist_ok=True)
    allowed = FILES.get(form, (source.suffix.lower(),))
    is_page, problem = source.suffix.lower() in (".html", ".htm"), ""
    if is_page and ".pdf" not in allowed or not is_page and source.suffix.lower() not in allowed:
        raise ValueError(f"The rules want {' or '.join(allowed)}, and this is {source.suffix or 'a file without an ending'}.")
    target = folder / f"{name_paper(what)}{'.pdf' if is_page else source.suffix.lower()}"
    if is_page:
        problem = print_pdf(source, target)
    elif source.resolve() != target.resolve():
        shutil.copy(source, target)
    pages, most = count_pages(target) if target.suffix == ".pdf" else 0, item.get("most_pages") or 0
    if target.stat().st_size < EMPTY:
        raise ValueError("This file is almost empty.")
    if most and pages > most:
        raise ValueError(f"It has {pages} pages, and at most {most} are allowed. Join or drop some.")
    if problem:
        raise ValueError(f"{problem}, then run this again.")
    put(project, f"paper/{name_paper(what)}", {"file": (HOME / target.name).as_posix(), "pages": pages, "person": person, "time": time.time()})
    due = f" {describe_due(item['due'])}." if item.get("due") else ""
    return f"Saved: {(HOME / target.name).as_posix()}{f', {pages} pages' if pages else ''}. Look at it once yourself. A person looks through it and uploads it.{due}"
