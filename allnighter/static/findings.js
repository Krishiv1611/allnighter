// What the team found out (on the page "Research"), and the name that everybody agrees on (on the page "Idea").

const VERDICTS = { use: ["working", "In the plan"], park: ["invited", "For later"], reject: ["invited", "Left out"] };
// What we found when we looked up a quote at its link.
const DOUBTS = { no: "Not found on that page", gone: "This link doesn't open", closed: "Page closed to programs" };

function makeFinding(finding) {
  const item = makeElement("li", "finding");
  const [style, text] = finding.verdict ? VERDICTS[finding.verdict.verdict] : ["online", "New"];
  const top = makeElement("div");
  top.append(makeElement("b", "", finding.topic), makeElement("span", `status ${style}`, text));
  const who = `${finding.person === plan.me ? "You" : finding.person}${finding.agent ? `, with ${getAgentName(finding.agent)}` : ""}, ${describeAgo(finding.time)}`;
  item.append(top, makeElement("span", "detail", who), makeElement("p", "", finding.summary));
  if (finding.verdict) item.append(makeElement("p", "detail", `${text}, because: ${finding.verdict.why}`));
  const last = makeElement("div", "finding-more");
  if (finding.facts.length || finding.so.length) {
    const more = makeElement("details");
    const facts = makeElement("ul", "quotes");
    facts.append(...finding.facts.map((entry) => {
      const fact = makeElement("li", "", `${entry.fact} `);
      fact.append(makeLink(entry.source, "Read it there"));
      if (entry.seen !== "yes") fact.append(" ", makeElement("span", "status Outdated", DOUBTS[entry.seen] || "Nobody looked it up"));
      return fact;
    }), ...finding.so.map((entry) => makeElement("li", "", `So: ${entry}`)));
    more.append(makeElement("summary", "", "Facts and where they stand"), facts);
    if (finding.unsure) more.append(makeElement("p", "detail", `Not sure: ${finding.unsure}`));
    last.append(more);
  }
  item.append(last);
  if (!finding.verdict) last.prepend(makeButton("Leave it out", () => act("finding/decide", { id: finding.id, verdict: "reject", why: "A person looked at it and left it out." }), "quiet"));
  return item;
}

function makeSearch(search) {
  const item = makeElement("li", "finding");
  const top = makeElement("div");
  top.append(makeElement("b", "", search.topic), makeElement("span", `status ${search.problem ? "Failed" : "working"}`, search.problem ? "It didn't work" : "An agent looks into it"));
  item.append(top, makeElement("span", "detail", search.problem || `for ${describeDuration(Date.now() / 1000 - search.since)}`));
  item.append(makeButton(search.problem ? "Close" : "Stop", () => act("research/stop", { id: search.id }), "quiet"));
  return item;
}

function showFindings() {
  const { findings, searches, brief } = plan;
  const open = findings.filter((finding) => !finding.verdict);
  find("research-button").disabled = !getChosenAgent();
  redraw("findings", [findings, searches, Math.floor(Date.now() / 60000)], () => (findings.length + searches.length ? shorten("findings", [...searches.map(makeSearch), ...findings.map(makeFinding)], searches.length + 3)
    : [makeElement("li", "nobody", "Nothing yet. Ask something, and all of you can read the answer here.")]));
  find("replan").hidden = !open.length || !brief || brief.phase !== "build";
  find("replan").disabled = !getChosenAgent();
  find("replan").textContent = `Make a better plan with ${open.length === 1 ? "this" : `these ${open.length}`}`;
}

connectForm("research-form", "plan/research", (fields) => ({ topic: fields.topic.value, agent: getChosenAgent() }), "An agent looks into it. You can go on meanwhile.");
connectForm("finding-form", "plan/finding", (fields) => ({ text: fields.text.value }), "Saved. Your team and its agents see it now.");
find("replan").addEventListener("click", async () => {
  find("replan-result").textContent = (await act("replan", { agent: getChosenAgent() }))?.said || "";
});

// ---------- The name ----------

function showName() {
  const { idea, names, named, title, people, solo } = plan;
  find("name-block").hidden = !idea;
  if (!idea) return;
  const others = people.length > 1 && !solo;
  find("name-title").textContent = title ? `It's called ${title}` : "What is it called?";
  find("name-text").textContent = title ? "All of you agreed on this name. To change it, say yes to another one."
    : `${names.length ? "" : "An agent suggests names after the plan is made. You can write one down already. "}${others ? "When everybody says yes to the same name, it" : "The name you choose"} counts for the README, the page, the video and the repository.`;
  const listed = [...names, ...[...new Set(Object.values(named))].filter((name) => !names.some((item) => item.name === name)).map((name) => ({ name, why: "" }))];
  redraw("names", [listed, named, title], () => listed.map(({ name, why }) => {
    const item = makeElement("li");
    const voters = Object.entries(named).filter(([, choice]) => choice === name).map(([person]) => person);
    const isMine = voters.includes(plan.me);
    const words = makeElement("div");
    words.append(makeElement("b", "", name), makeElement("span", "detail", why), ...(others && voters.length ? [makeElement("span", "voters", `Yes from ${voters.map(describePerson).join(", ").replace("You", "you")}`)] : []));
    const button = makeButton(isMine ? "Your choice" : others ? "Say yes" : "Choose it", async () => {
      find("name-result").textContent = (await act("name", { name }))?.said || "";
    });
    button.setAttribute("aria-pressed", isMine);
    item.append(words, button);
    return item;
  }));
}

connectForm("name-form", "plan/name", (fields) => ({ name: fields.name.value }));
