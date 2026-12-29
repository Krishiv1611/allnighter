// The page "Idea": what the team has already, all ideas that the agents thought of, the ones to choose from, and the chosen one.

// ---------- What the team had before ----------

let changesOurs = false; // the person corrects what they said about their idea

function showOurs() {
  const { idea, ours, handover, brief } = plan;
  find("ours-ask").hidden = Boolean(idea || ours || handover?.text) && !changesOurs;
  find("ours-change").hidden = !handover?.text || Boolean(idea || ours) || changesOurs;
  find("ours-found").hidden = !handover || Boolean(idea || ours);
  find("ours-found").textContent = `${handover?.text ? `${handover.person ? describePerson(handover.person) : "Your team"} said: "${handover.text}"` : `This folder has code already (${handover?.files} files).`} ${brief ? `One agent finds out what works. Then ${plan.solo ? "the search for ideas starts" : "up to 3 of you can search for ideas at the same time, starting"} from there.` : "First read the hackathon. Then an agent takes it over."}`;
  find("ours-block").hidden = !ours || Boolean(idea);
  if (!ours) return;
  find("ours-name").textContent = ours.name;
  find("ours-line").textContent = ours.one_line;
  redraw("ours-facts", ours, () => makeFacts([["For", ours.user], [ours.runs ? "The main path works" : "The main path doesn't work yet", ours.main_path]]));
  const fill = (id, items) => redraw(id, items, () => (items.length ? makeItems(items) : [makeElement("li", "nobody", "Nothing that the agent found.")]));
  fill("ours-works", (ours.works || []).map((item) => item.what));
  fill("ours-missing", ours.missing || []);
}

// ---------- The long list ----------

const WHOSE = { team: "Yours, as it is today", ours: "A version of yours" };

function showLongList() {
  const { longlist, idea, found } = plan;
  find("ideas-found").hidden = !found.length || Boolean(idea);
  find("ideas-found").textContent = `Saved so far: ${found.map(({ person, count }) => `${count} ideas from ${person === plan.me ? "you" : person}`).join(", ")}. When every search has ended, the last laptop compares all of them, and the result appears here.`;
  find("longlist-block").hidden = !longlist.length;
  find("longlist-block").open = longlist.length > 0 && !plan.ideas.length && !idea; // until the best ones are ready
  find("longlist-title").textContent = `All ${longlist.length} ideas that the agents thought of`;
  redraw("longlist", longlist, () => shorten("longlist", longlist.map((entry) => {
    const item = makeElement("li");
    const words = makeElement("div");
    words.append(makeElement("b", "", entry.name), ...(WHOSE[entry.from] ? [" ", makeElement("span", "status working", WHOSE[entry.from])] : []), makeElement("span", "detail", `${entry.one_line} For: ${entry.user}`));
    item.append(makeElement("span", "points", String(Math.round(entry.total))), words);
    return item;
  }), 8));
}

// ---------- The ideas to choose from ----------

function describeCouncil(name) {
  const council = plan.council[name];
  const join = (word) => [...new Set((council?.said || []).map((said) => said[word]?.replace(/\.$/, "")).filter(Boolean))].join("; ");
  const each = (council?.said || []).filter((said) => said.total !== undefined).map((said) => `${getAgentName(said.agent)} ${Math.round(said.total)}`);
  return { total: council?.total, rules: council?.rules, human: council?.human ?? undefined, each: each.join(", "), loses: join("loses"), exists: join("exists"), test_first: join("test_first"), retell: join("retell"), doubt: join("doubt") };
}

// Real people's words with their links. Python looked for each one on its page.
function makeProofOfNeed(idea) {
  const list = makeElement("ul", "quotes");
  list.append(...(idea.need || []).map((need) => {
    const item = makeElement("li", "", `"${need.quote}" `);
    item.append(need.who ? `${describePerson(need.who)} said so` : makeLink(need.source, "Read it there"));
    if (need.seen && need.seen !== "yes") item.append(" ", makeElement("span", "status Outdated", DOUBTS[need.seen]));
    return item;
  }));
  return list;
}

function describeUses(sponsors) {
  return Object.entries(sponsors || {}).filter(([, use]) => use).map(([tool, use]) => `${tool}: ${use}`).join("; ");
}

function describeClosest(idea) {
  return (idea.rivals || []).map((rival) => `${rival.name}: ${[rival.does, rival.lacks && `lacks ${rival.lacks}`].filter(Boolean).join(", ")}`).join("; ");
}

// Only the idea with the most votes gets the main button. Before that, all of them are equal.
function isFavourite(idea) {
  const count = ({ name }) => Object.values(plan.votes).filter((vote) => vote === name).length;
  return plan.ideas.every((other) => other.name === idea.name || count(other) < count(idea));
}

function makeIdea(idea) {
  const item = makeElement("article", "idea");
  const voters = Object.entries(plan.votes).filter(([, name]) => name === idea.name).map(([person]) => person);
  const council = describeCouncil(idea.name);
  const facts = makeElement("dl", "facts");
  facts.append(...makeFacts([["For", idea.user], ["How it helps", idea.main_path], ["What judges see first", idea.moment], ["A judge would tell the others", council.retell], ["Time to a working version", idea.hours && `${idea.hours} hours`], ["Sponsors' tools", describeUses(idea.sponsors)], ["What changes for you", idea.changes], ["Why it could lose", council.loses || idea.risk]]));
  const more = makeElement("details");
  const moreFacts = makeElement("dl", "facts");
  moreFacts.append(...makeFacts([
    ["Why nobody asked for it", idea.wonder && "It wants to astonish and solves no problem. An agent has seen its moment work."], ["What rivals can't do", idea.different], ["Closest rivals", describeClosest(idea)], ["Exists already", council.exists], ["What we tried", idea.tried],
    ["Biggest risk", idea.risk], ["What a judge would doubt", council.doubt], ["Test this first", council.test_first], ["Proof we can get", idea.evidence.join("; ")],
  ]));
  more.append(makeElement("summary", "", "Rivals, risk and proof"), moreFacts);
  if (idea.need?.length) more.append(makeElement("h4", "", "Who has this problem"), makeProofOfNeed(idea));
  const buttons = makeElement("div", "buttons");
  buttons.append(
    makeButton("Build this one", async () => {
      if (await askPerson(`Build "${idea.name}"?`, "Build this one", "The agents will plan the work for it next.")) act("choose", { name: idea.name });
    }, isFavourite(idea) ? "main" : ""),
  );
  if (!plan.solo) {
    buttons.append(makeButton(voters.includes(plan.me) ? "Your vote" : "Vote", () => act("vote", { name: idea.name })));
    buttons.lastChild.setAttribute("aria-pressed", voters.includes(plan.me));
  }
  item.append(makeElement("h3", "name", idea.name), makeElement("p", "", `${plan.ours?.name === idea.name ? "Your own idea. " : ""}${idea.one_line}`));
  const score = makeElement("div", "score"); // empty without a council, so that all cards keep the same rows
  if (council.total !== undefined) {
    const bar = makeElement("div", "bar");
    bar.append(makeElement("i"));
    bar.firstChild.style.width = `${council.total}%`;
    score.append(makeElement("b", "", String(Math.round(council.total))), makeElement("span", "", `of 100, the council's estimate${council.human === undefined ? "" : `. Criteria ${Math.round(council.rules)}, remembered by people ${Math.round(council.human)}`}${council.each ? `. ${council.each}` : ""}`), bar);
  }
  item.append(score, facts, more, makeElement("p", "voters", plan.solo ? "" : voters.length ? `Votes: ${voters.map((name) => (name === plan.me ? "you" : name)).join(", ")}` : "No votes yet"), buttons);
  return item;
}

function showIdeas() {
  const { idea, ideas } = plan;
  showOurs();
  showLongList();
  find("ideas-empty").hidden = Boolean(idea || plan.ours || plan.brief) || ideas.length > 0;
  find("ideas-block").hidden = Boolean(idea) || ideas.length === 0;
  const isClose = ideas.some(({ name }) => plan.council[name]) ? " Ideas that are less than 13 points apart are equally good, so then read the reasons." : "";
  find("ideas-hint").textContent = (plan.solo ? "Take your time here. No other choice matters as much." : "Everyone can vote on their own laptop. Then one of you decides.") + isClose;
  redraw("ideas", [ideas, plan.votes, plan.council, plan.solo, plan.ours?.name], () => ideas.map(makeIdea));
  find("chosen").hidden = !idea;
  if (!idea) return;
  const others = ideas.filter(({ name }) => name !== idea.name);
  find("change-idea").hidden = others.length === 0;
  redraw("other-ideas", [others, idea.name], () => others.map((other) => {
    const item = makeElement("li", "", `${other.name}: ${other.one_line} `);
    item.append(makeButton("Build this one instead", async () => {
      if (await askPerson(`Stop building "${idea.name}" and build "${other.name}"?`, `Build ${other.name}`, "Open tasks are dropped, and the plan, proof, rank and video start again. The code stays.")) act("choose", { name: other.name, change: true });
    }, "quiet"));
    return item;
  }));
  find("chosen-by").textContent = `Chosen by ${idea.approved_by === plan.me ? "you" : idea.approved_by}. Every agent builds this:`;
  find("chosen-name").textContent = idea.name;
  find("chosen-line").textContent = idea.one_line;
  find("not-judged").hidden = Boolean(plan.council[idea.name] || idea.council?.length) || plan.brief?.phase !== "build";
  find("start-council").disabled = isJobRunning();
  const council = describeCouncil(idea.name);
  const judges = (plan.winners?.judges?.people || []).map((person) => `${person.who} cares about ${person.cares.replace(/\.$/, "")}`).join("; ");
  const estimate = council.total !== undefined && `${Math.round(council.total)} of 100${council.human === undefined ? "" : `. Criteria ${Math.round(council.rules)}, remembered by people ${Math.round(council.human)}`}`;
  redraw("chosen-facts", [idea, council, judges], () => makeFacts([
    ["The council's estimate", estimate], ["Who judges it", judges],
    ["For", idea.user], ["The main path", idea.main_path], ["What judges see first", idea.moment], ["A judge would tell the others", council.retell], ["Features", idea.features.join("; ")], ["What rivals can't do", idea.different], ["Sponsors' tools", describeUses(idea.sponsors)], ["Closest rivals", describeClosest(idea)],
    ["What the AI does", idea.ai_role], ["Built with", Array.isArray(idea.stack) ? idea.stack.join(", ") : idea.stack], ["Proof we can get", idea.evidence.join("; ")],
    ["Biggest risk", idea.risk], ["Why it could lose", council.loses], ["What a judge would doubt", council.doubt], ["Exists already", council.exists], ["Test this first", council.test_first],
  ]));
}

connectForm("ours-form", "plan/adopt", (fields) => ({ text: fields.text.value }));
find("ours-form").addEventListener("reset", () => { changesOurs = false; }); // only when it's saved
find("ours-change").addEventListener("click", () => {
  changesOurs = true;
  showOurs();
  find("ours-text").value = plan.handover.text;
  find("ours-text").focus();
});
