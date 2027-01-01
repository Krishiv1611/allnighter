// The page "Research": what it means for us, who else takes part, where there is room, who judges, and who won before.

let questionButton; // the main button of this page

function showResearch() {
  const { winners, brief } = plan;
  if (!questionButton) {
    questionButton = makeButton("Ask a question", () => openForm("research-dialog"));
    addToHead("research", questionButton);
  }
  questionButton.classList.toggle("main", !hasNextStep("research"));
  questionButton.disabled = !getChosenAgent();
  questionButton.title = getChosenAgent() ? "" : "No agent is installed on this laptop yet.";
  const lessons = winners?.lessons || [];
  redraw("lessons", lessons, () => shorten("lessons", lessons.map(makeLesson), 3));
  showRivals(brief);
  showWhatIsOpen(winners);
  showJudges(winners?.judges);
  const projects = (winners?.projects || []).filter((project) => project.name);
  find("winners-block").hidden = !projects.length;
  find("winners-count").textContent = projects.length === 1 ? "1 project" : `${projects.length} projects`;
  redraw("winners", projects, () => shorten("winners", projects.map((project) => {
    const row = makeElement("li");
    row.append(makeElement("b", "", project.name), ` ${project.what || ""}`, makeElement("span", "detail", [project.prize, project.event].filter(Boolean).join(", ")));
    return row;
  }), 5));
}

function makeLesson(text) {
  const row = makeElement("li", "row"), mark = makeIcon("spark");
  mark.classList.add("tone-link");
  row.append(mark, makeElement("div", "words", text), makeLabel("Past winners"));
  return row;
}

function showWhatIsOpen(winners) {
  const { kinds = [], gaps = [], of } = plan.field || {};
  const open = [...gaps.map((item) => item.gap), ...(winners?.open || [])].map(capitalise);
  const crowded = [...kinds.map((item) => `${item.count} of ${of}: ${item.what}`), ...(winners?.crowded || [])].map(capitalise);
  const fill = (id, items) => redraw(id, items, () => (items.length ? shorten(id, makeItems(items), 4) : [makeElement("li", "nobody", "Nothing saved yet.")]));
  find("openings").hidden = !open.length && !crowded.length;
  fill("open", open);
  fill("crowded", crowded);
}

function showJudges(judges) {
  find("judges").hidden = !judges;
  if (!judges) return;
  const { how, people = [], notice = [] } = judges;
  find("judges-how").textContent = how;
  find("judges-count").textContent = !people.length ? "" : people.length === 1 ? "1 person" : `${people.length} people`;
  redraw("judges-people", people, () => people.map((person) => {
    const row = makeElement("div"), words = makeElement("dd");
    words.append(`${person.work ? `${capitalise(person.work)}. ` : ""}Cares about ${person.cares.replace(/\.$/, "")}. `, ...(/^https?:/.test(person.source) ? [makeLink(person.source, "Read it there")] : []));
    row.append(makeElement("dt", "", person.who), words);
    return row;
  }));
  find("judges-notice-block").hidden = !notice.length;
  redraw("judges-notice", notice, () => shorten("judges-notice", makeItems(notice), 4));
}

// ---------- Rivals ----------

const FIRST_RIVALS = 5;
let showsAllRivals = false;
let allRivals = []; // the page asks for them only when a person wants to see everybody
let copiedLinks = "";
const HOW_SURE = { listed: ["link", "In this hackathon"], named: ["link", "In this hackathon"], likely: ["", "Maybe in it"], similar: ["", "Similar, not in it"] };

function showRivals(brief) {
  const { rival_list: rivals, projects, closed_lists: closed } = plan;
  find("found-count").textContent = plan.rivals ? formatNumber(plan.rivals) : "";
  find("coverage").textContent = plan.coverage;
  redraw("closed-lists", closed, () => {
    const words = makeElement("p");
    words.append(makeElement("b", "", "This list doesn't let programs read it. Open it, copy it, and paste it here: "), ...closed.flatMap((place, index) => [index ? ", " : "", makeLink(place, place)]));
    return [words, makeButton("Paste the list", () => openListForm(true))];
  });
  find("closed-lists").hidden = !closed.length;
  showNoRivals(brief);
  const strongest = plan.field?.strongest || [];
  find("strongest-block").hidden = !strongest.length;
  redraw("strongest", strongest, () => strongest.map(makeStrongest));
  find("found").hidden = Boolean(strongest.length) && !showsAllRivals; // five of hundreds say nothing beside the strongest
  const shown = !showsAllRivals ? rivals.slice(0, FIRST_RIVALS) : allRivals.length >= projects ? allRivals : rivals;
  find("all-rivals").hidden = projects <= FIRST_RIVALS;
  find("all-rivals").textContent = showsAllRivals ? "Show fewer" : `Show all ${formatNumber(projects)}`;
  redraw("found", shown, () => shown.map(makeRival));
}

function showNoRivals(brief) {
  const canSearch = Boolean(brief) && !hasNextStep("research"); // the next step looks for them anyway
  find("no-rivals").hidden = plan.projects > 0;
  redraw("no-rivals", [Boolean(brief), canSearch], () => {
    const link = makeElement("a", "button", "Open Rules");
    link.href = "#/rules";
    return [makeBlank("search", "No rivals yet", brief ? "The search looks for lists of entries, and for everybody on GitHub who names this hackathon." : "The search needs the name of the hackathon, so the rules come first.",
      brief ? canSearch && makeButton("Search GitHub (free)", searchGitHub) : link)];
  });
}

function makeStrongest({ name, strong, lacks }) {
  const row = makeElement("li", "row"), words = makeElement("div", "words");
  const title = makeElement("b", "", name.includes("/") ? "" : name);
  if (name.includes("/")) title.append(makeProjectLink(name));
  words.append(title, makeElement("p", "", `${strong.replace(/\.$/, "")}.`), ...(lacks ? [makeElement("span", "detail", `To beat it: ${lacks}`)] : []));
  row.append(words);
  return row;
}

function makeRival(rival) {
  const row = makeElement("li", "row"), words = makeElement("div", "words");
  const [tone, text] = HOW_SURE[rival.sure] || HOW_SURE.similar;
  words.append(rival.page ? makeLink(rival.page, rival.name) : makeProjectLink(rival.name), makeElement("span", "detail one-line", rival.description || rival.title || "No description"));
  row.append(words, makeLabel(text, tone));
  return row;
}

function makeProjectLink(name) {
  return makeLink(`https://github.com/${name}`, name);
}

async function startSearch(data) {
  await act("start", data);
  if (isJobRunning()) find("job").focus({ preventScroll: true }); // "Stop" is one Tab away
}

function searchGitHub() {
  return startSearch({ what: "scan" });
}

PAGE_MENUS.research = () => {
  const canSearch = plan.brief, again = plan.projects ? "again" : "for rivals";
  return [
    { name: "Add something you know", detail: "Your team and its agents see it", icon: "plus", work: () => openForm("finding-dialog") },
    { name: "Add a list of entries", detail: "The best way to find every rival", icon: "link", work: () => openListForm() },
    canSearch && getChosenAgent() && { name: "Search for more rivals with an agent", detail: "Uses tokens", icon: "agents", work: () => startSearch({ what: "hunt", agent: getChosenAgent() }) },
    canSearch && { name: `Search GitHub ${again}`, detail: "Free, no tokens", icon: "search", work: searchGitHub },
  ].filter(Boolean);
};

// ---------- A list that a person copied ----------

function openListForm(isClosed = plan.closed_lists.length > 0) {
  find("list-paste").open = isClosed;
  openForm("list-dialog");
  if (isClosed) find("list-pasted").focus();
}

function keepLinks(html) {
  // Only the links and their words of a copied page. DOMParser runs nothing that is in it.
  const copied = new DOMParser().parseFromString(html, "text/html");
  const page = document.createElement("div");
  copied.querySelectorAll("a[href]").forEach((link) => {
    const words = document.createTreeWalker(link, NodeFilter.SHOW_TEXT);
    const clean = document.createElement("a");
    clean.setAttribute("href", link.getAttribute("href"));
    while (words.nextNode()) if (words.currentNode.data.trim()) clean.append(makeElement("b", "", words.currentNode.data.trim()));
    page.append(clean);
  });
  return page.innerHTML;
}

function keepLines(text) {
  // Lines such as "name | link | what it does", in the same form as a copied page.
  const page = document.createElement("div");
  for (const line of text.split("\n")) {
    const link = line.match(/https?:\/\/[^\s|)>\]]+/)?.[0];
    if (!link) continue;
    const words = line.replace(link, "|").split("|").map((part) => part.trim()).filter(Boolean);
    const clean = document.createElement("a");
    clean.setAttribute("href", link);
    clean.append(...(words.length ? words : [link]).map((part) => makeElement("b", "", part)));
    page.append(clean);
  }
  return page.innerHTML;
}

find("list-pasted").addEventListener("paste", (event) => {
  const field = event.target, links = keepLinks(event.clipboardData.getData("text/html"));
  if (field.selectionStart === 0 && field.selectionEnd === field.value.length) copiedLinks = ""; // this replaces everything
  else if (links && !copiedLinks) copiedLinks = keepLines(field.value);
  if (links || copiedLinks) copiedLinks += links || keepLines(event.clipboardData.getData("text/plain")); // people paste one page of a gallery after another
});
find("list-pasted").addEventListener("input", () => { if (!find("list-pasted").value) copiedLinks = ""; });
find("list-form").addEventListener("reset", () => { copiedLinks = ""; }); // only when the list has arrived
connectForm("list-form", "plan/start", (fields) => ({ what: "scan", link: fields.link.value, pasted: fields.pasted.value && (copiedLinks || fields.pasted.value) }), "Reading the list now.");
find("all-rivals").addEventListener("click", async () => {
  try {
    if (!showsAllRivals) allRivals = JSON.parse(await ask("/api/rivals"));
    showsAllRivals = !showsAllRivals;
  } catch (error) {
    tellPerson(error.message);
  }
  await refresh();
  find("all-rivals").scrollIntoView({ block: "nearest" });
});
