// What the team found out (on the page "Research"), and the name that everybody agrees on (on the page "Idea").

const VERDICTS = { use: ["done", "good", "In the plan"], park: ["clock", "", "For later"], reject: ["close", "", "Left out"] };
// What we found when we looked up a quote at its link.
const DOUBTS = { no: "Not found on that page", gone: "This link doesn't open", closed: "Page closed to programs" };

function makeFinding(finding) {
  const [icon, tone, text] = finding.verdict ? VERDICTS[finding.verdict.verdict] : ["spark", "link", "New"];
  const row = makeElement("li", "row finding"), words = makeElement("div", "words"), mark = makeIcon(icon);
  mark.classList.add(`tone-${tone || "muted"}`);
  const who = `${finding.person === plan.me ? "You" : finding.person}${finding.agent ? `, with ${getAgentName(finding.agent)}` : ""}, ${describeAgo(finding.time)}`;
  // The answer is what people need. The question only says where it comes from.
  words.append(makeElement("p", "", finding.summary), ...(finding.summary === finding.topic ? [] : [Object.assign(makeElement("span", "detail one-line", finding.topic), { title: finding.topic })]),
    makeElement("span", "detail", `${who}.${finding.verdict ? ` ${text}, because: ${finding.verdict.why}` : ""}`));
  if (finding.facts.length || finding.so.length) words.append(makeSources(finding));
  row.append(mark, words, makeLabel(text, tone));
  const choices = listFindingChoices(finding);
  if (choices.length) row.append(makeMore(`More for ${finding.topic}`, () => choices));
  return row;
}

function makeSources(finding) {
  const more = makeElement("details"), facts = makeElement("ul", "quotes");
  facts.append(...finding.facts.map((entry) => {
    const fact = makeElement("li", "", `${entry.fact} `);
    fact.append(makeLink(entry.source, "Read it there"));
    if (entry.seen !== "yes") fact.append(" ", makeLabel(DOUBTS[entry.seen] || "Nobody looked it up", "warn"));
    return fact;
  }), ...finding.so.map((entry) => makeElement("li", "", `So: ${entry}`)));
  more.append(makeElement("summary", "", "Facts and where they stand"), facts);
  if (finding.unsure) more.append(makeElement("p", "detail", `Not sure: ${finding.unsure}`));
  return more;
}

// What is in the plan has become tasks, so it can't be left out here any more.
function listFindingChoices({ id, verdict }) {
  const decide = (choice, why) => act("finding/decide", { id, verdict: choice, why });
  if (verdict?.verdict === "use") return [];
  return [
    verdict?.verdict !== "park" && { name: "Keep it for later", icon: "clock", work: () => decide("park", "A person looked at it and kept it for later.") },
    verdict?.verdict !== "reject" && { name: "Leave it out", detail: "No agent plans with it", icon: "close", work: () => decide("reject", "A person looked at it and left it out.") },
  ].filter(Boolean);
}

function makeSearch(search) {
  const row = makeElement("li", "row finding"), words = makeElement("div", "words"), mark = search.problem ? makeIcon("bad") : makeElement("span", "turning");
  mark.classList.add(search.problem ? "tone-bad" : "tone-link");
  words.append(makeElement("b", "", search.topic), makeElement("span", "detail", search.problem || `An agent has looked into it for ${describeDuration(Date.now() / 1000 - search.since)}`));
  row.append(mark, words, ...(search.problem ? [makeLabel("It didn't work", "bad")] : []), makeButton(search.problem ? "Close" : "Stop", async () => {
    if (search.problem || await askPerson("Stop this search?", "Stop the search", "What the agent has read so far is lost.")) act("research/stop", { id: search.id });
  }, "quiet"));
  return row;
}

function showFindings() {
  const { findings, searches, brief, winners } = plan;
  const open = findings.filter((finding) => !finding.verdict), isOut = ({ verdict }) => verdict?.verdict === "reject";
  const sorted = [...findings].sort((a, b) => isOut(a) - isOut(b)); // what is left out stands last
  const isEmpty = !findings.length && !searches.length && !winners?.lessons?.length;
  find("research-button").disabled = !getChosenAgent();
  redraw("findings", [sorted, searches, isEmpty, plan.me, Math.floor(Date.now() / 60000)], () => (isEmpty ? [makeElement("li", "nobody", "Nothing yet. An agent studies past winners, and what you ask or add appears here too.")]
    : shorten("findings", [...searches.map(makeSearch), ...sorted.map(makeFinding)], searches.length + 3)));
  find("replan").hidden = !open.length || !brief || brief.phase !== "build";
  find("replan").disabled = !getChosenAgent();
  find("replan").textContent = `Make a better plan with ${open.length === 1 ? "this" : `these ${open.length}`}`;
}

connectForm("research-form", "plan/research", (fields) => ({ topic: fields.topic.value, agent: getChosenAgent() }), "An agent looks into it. You can go on meanwhile.");
connectForm("finding-form", "plan/finding", (fields) => ({ text: fields.text.value }), "Saved. Your team and its agents see it now.");
find("replan").addEventListener("click", async () => {
  const answer = await act("replan", { agent: getChosenAgent() });
  if (answer?.said) showToast(answer.said);
});

// ---------- The name ----------

function hasOthers() {
  return plan.people.length > 1 && !plan.solo;
}

// The names that agents suggested, and those that somebody wrote.
function listNames() {
  const { names, named } = plan;
  return [...names, ...[...new Set(Object.values(named))].filter((name) => !names.some((item) => item.name === name)).map((name) => ({ name, why: "" }))];
}

function makeName({ name, why }) {
  const voters = Object.entries(plan.named).filter(([, choice]) => choice === name).map(([person]) => person), isMine = voters.includes(plan.me);
  const row = makeElement("li", "row"), words = makeElement("div", "words");
  words.append(makeElement("b", "", name), ...(why ? [makeElement("span", "detail", why)] : []));
  const button = makeButton(isMine ? "Your choice" : hasOthers() ? "Say yes" : "Choose it", async () => {
    const answer = await act("name", { name });
    find("name-dialog").close();
    if (answer?.said) showToast(answer.said);
  });
  button.setAttribute("aria-pressed", isMine);
  row.append(words, ...(hasOthers() ? [makeVoters(voters)] : []), button);
  return row;
}

// It has a box of its own only while the team has to decide. After that, "Change the name" in the menu shows the same names.
function showName() {
  const { idea, named, title } = plan, listed = listNames();
  const uses = "the README, the page, the video and the repository";
  find("name-block").hidden = !idea || Boolean(title) || !listed.length;
  find("name-text").textContent = hasOthers() ? `When everybody says yes to the same name, it counts for ${uses}.` : `The name you choose counts for ${uses}.`;
  find("name-now").textContent = `${title ? `It's called ${title}. ` : ""}${hasOthers() ? "A new name counts when everybody says yes to it." : `The new name counts for ${uses}.`}`;
  for (const id of ["names", "name-choices"]) redraw(id, [listed, named, plan.people.length, plan.solo, plan.me], () => listed.map(makeName));
}

connectForm("name-form", "plan/name", (fields) => ({ name: fields.name.value }));
