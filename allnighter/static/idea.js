// The page "Idea": the chosen one, or the ones to choose from, what the team had already, and all ideas that the agents thought of.

// ---------- What the team had before ----------

function showOurs() {
  const { idea, ours, handover, brief } = plan;
  find("ours-found").hidden = !handover || Boolean(idea || ours);
  find("ours-change").textContent = handover?.text ? "Change your idea" : "Describe your idea";
  find("ours-found-text").textContent = `${handover?.text ? `${handover.person ? describePerson(handover.person) : "Your team"} said: "${handover.text}"` : `This folder has code already (${handover?.files} files).`} ${brief ? `One agent finds out what works. Then ${plan.solo ? "the search for ideas starts" : "up to 3 of you can search for ideas at the same time, starting"} from there.` : "First read the hackathon. Then an agent takes it over."}`;
  find("ours-block").hidden = !ours || Boolean(idea);
  if (!ours) return;
  find("ours-name").textContent = ours.name;
  find("ours-line").textContent = ours.one_line;
  redraw("ours-facts", ours, () => makeFacts([
    ["For", ours.user], [ours.runs ? "The main path works" : "The main path doesn't work yet", ours.main_path],
    ["Works already", (ours.works || []).map((item) => item.what).join("; ") || "Nothing that the agent found."], ["Broken or missing", (ours.missing || []).join("; ") || "Nothing that the agent found."],
  ]));
}

function openOursForm() {
  if (!find("ours-text").value) find("ours-text").value = plan.handover?.text || ""; // a person corrects what they said
  openForm("ours-dialog");
}

// ---------- The long list ----------

const WHOSE = { team: "Yours, as it is today", ours: "A version of yours" };
let wasBeforeChoice; // the long list opens by itself once, and then the person decides

function showLongList() {
  const { longlist, idea, found } = plan;
  find("ideas-found").hidden = !found.length || Boolean(idea);
  find("ideas-found").textContent = `Saved so far: ${found.map(({ person, count }) => `${count} ideas from ${person === plan.me ? "you" : person}`).join(", ")}. When every search has ended, the last laptop compares all of them, and the result appears here.`;
  find("longlist-block").hidden = !longlist.length;
  const isBeforeChoice = longlist.length > 0 && !plan.ideas.length && !idea; // the best ones aren't ready yet
  if (isBeforeChoice !== wasBeforeChoice) find("longlist-block").querySelector("details").open = isBeforeChoice;
  wasBeforeChoice = isBeforeChoice;
  find("longlist-title").textContent = `All ${longlist.length} ideas that the agents thought of`;
  redraw("longlist", longlist, () => shorten("longlist", longlist.map((entry) => {
    const row = makeElement("li", "row"), words = makeElement("div", "words");
    words.append(makeElement("b", "", entry.name), makeElement("span", "detail", `${entry.one_line} For: ${entry.user}`));
    row.append(makeElement("b", "points", String(Math.round(entry.total))), words, ...(WHOSE[entry.from] ? [makeLabel(WHOSE[entry.from], "link")] : []));
    return row;
  }), 8));
}

// ---------- The ideas to choose from ----------

const SAME_POINTS = 13; // the council's points say nothing about a smaller difference (SAME in council.py)

function describeCouncil(name) {
  const council = plan.council[name];
  const join = (word) => [...new Set((council?.said || []).map((said) => said[word]?.replace(/\.$/, "")).filter(Boolean))].join("; ");
  const each = (council?.said || []).filter((said) => said.total !== undefined).map((said) => `${getAgentName(said.agent)} ${Math.round(said.total)}`);
  return { total: council?.total, rules: council?.rules, human: council?.human ?? undefined, each: each.join(", "), loses: join("loses"), exists: join("exists"), test_first: join("test_first"), retell: join("retell"), doubt: join("doubt"), pays: join("pays") };
}

// Real people's words with their links. Python looked for each one on its page.
function makeProofOfNeed(idea) {
  const list = makeElement("ul", "quotes");
  list.append(...(idea.need || []).map((need) => {
    const item = makeElement("li", "", `"${need.quote}" `);
    item.append(need.who ? `${describePerson(need.who)} said so` : makeLink(need.source, "Read it there"));
    if (need.seen && need.seen !== "yes") item.append(" ", makeLabel(DOUBTS[need.seen], "warn"));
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

// The one that the agents put clearly first, or "".
function findStrongest() {
  const [first, second] = plan.ideas.map(({ name }) => ({ name, total: plan.council[name]?.total ?? -1 })).sort((a, b) => b.total - a.total);
  return first && second && second.total >= 0 && first.total - second.total >= SAME_POINTS ? first.name : "";
}

function makeVoters(voters) {
  const box = makeElement("div", "voters");
  box.append(...voters.map((name) => makeFace(name)), makeElement("span", "detail", voters.map((name) => (name === plan.me ? "You" : name)).join(", ") || "No votes yet"));
  return box;
}

// Agents begin with one of these words, so that Python can read it. People get plain ones.
const FOUND = { YES: "Yes", UNSURE: "Not sure", NOBODY: "Nobody found", CHANGED: "Changed", SHOWN: "Shown", OPEN: "Still open" };
const sayPlainly = (text) => text.replace(/\b(YES|UNSURE|NOBODY|CHANGED|SHOWN|OPEN)\b:/g, (_, word) => `${FOUND[word]}:`);

// Who would pay, as one sentence. The council has checked what the team believes, so its words come first.
function describePayer(idea, council) {
  return sayPlainly(council.pays).replace(/\s*\(?https?:\/\/\S+/g, "") || (idea.payer ? [idea.payer.who, idea.payer.now || idea.payer.none].filter(Boolean).join(": ") : "");
}

async function chooseIdea(idea) {
  if (await askPerson(`Build "${idea.name}"?`, "Choose this", "The agents will plan the work for it next.")) act("choose", { name: idea.name });
}

// One button for each idea. Alone it chooses. In a team everybody votes first, and then the idea with the most votes can be chosen.
function makeIdeaButtons(idea, voters) {
  const choose = (className) => {
    const button = makeButton("Choose this", () => chooseIdea(idea), className);
    button.disabled = plan.unchecked.includes(idea.name);
    return button;
  };
  if (!hasOthers()) return [choose(""), null];
  const isMine = voters.includes(plan.me), vote = makeButton(isMine ? "Your vote" : "Vote for this", () => act("vote", { name: idea.name }));
  vote.setAttribute("aria-pressed", isMine);
  return isFavourite(idea) && plan.votes[plan.me] ? [choose(hasNextStep("idea") && !find("start").hidden ? "" : "main"), isMine ? null : vote] : [vote, choose("quiet")];
}

function makeIdeaLine(className, icon, name, text) {
  const line = makeElement("p", `idea-line ${className}`), words = makeElement("span", "words");
  if (!text) return line; // empty, so that all cards keep the same rows
  words.append(makeElement("b", "", `${name} `), capitalise(text));
  line.append(makeIcon(icon), words);
  return line;
}

function makeIdea(idea) {
  const card = makeElement("article", "box idea"), head = makeElement("div", "idea-head"), council = describeCouncil(idea.name);
  const voters = Object.entries(plan.votes).filter(([, name]) => name === idea.name).map(([person]) => person);
  const [button, other] = makeIdeaButtons(idea, voters);
  head.append(makeElement("h3", "name", idea.name));
  if (council.total !== undefined) {
    const score = makeElement("span", "score", " of 100");
    score.prepend(makeElement("b", "", String(Math.round(council.total))));
    score.title = "The agents' estimate";
    head.append(score);
  }
  const marks = [...(findStrongest() === idea.name ? [makeLabel("Strongest", "good", "spark")] : []), ...(plan.ours?.name === idea.name ? [makeLabel("Your own idea", "link")] : [])];
  if (marks.length) head.append(...marks);
  const buttons = makeElement("div", "idea-act");
  buttons.append(...(hasOthers() ? [makeVoters(voters)] : []), button);
  card.append(
    head, makeElement("p", "", idea.one_line), makeIdeaLine("tone-muted", "person", "For", idea.user),
    makeIdeaLine("tone-good", "done", "Could win:", idea.different || idea.moment), makeIdeaLine("tone-warn", "warn", "Could lose:", council.loses || idea.risk),
    makeIdeaLine("tone-muted", "person", "Who pays:", describePayer(idea, council)),
    buttons, makeIdeaDetails(idea, council, other),
  );
  return card;
}

function describeEstimate(council) {
  return council.total !== undefined && `${Math.round(council.total)} of 100${council.human === undefined ? "" : `. Criteria ${Math.round(council.rules)}, remembered by people ${Math.round(council.human)}`}${council.each ? `. ${council.each}` : ""}`;
}

function makeIdeaDetails(idea, council, otherButton) {
  const more = makeElement("details"), facts = makeElement("dl", "facts");
  facts.append(...makeFacts([
    ["The agents' points", describeEstimate(council)], ["For", idea.user], ["How it helps", idea.main_path], ["What judges see first", idea.moment], ["A judge would tell the others", council.retell], ["Time to a working version", idea.hours && `${idea.hours} hours`],
    ["Sponsors' tools", describeUses(idea.sponsors)], ["What changes for you", idea.changes], ["Why nobody asked for it", idea.wonder && "It wants to astonish and solves no problem. An agent has seen its moment work."], ["What rivals can't do", idea.different], ["Closest rivals", describeClosest(idea)],
    ["Exists already", council.exists], ["What we tried", idea.tried], ["Biggest risk", idea.risk], ["Why it could lose", council.loses], ["What a judge would doubt", council.doubt], ["Test this first", council.test_first], ["Our answer", describeOurAnswers(idea)], ["Proof we can get", idea.evidence.join("; ")],
  ]));
  more.append(makeElement("summary", "", "All details"), facts);
  if (idea.need?.length) more.append(makeElement("h4", "", "Who has this problem"), makeProofOfNeed(idea));
  if (idea.payer?.quote) more.append(makeElement("h4", "", "Who pays for this"), makeProofOfNeed({ need: [{ ...idea.payer, who: "" }] }));
  if (otherButton) more.append(otherButton);
  return more;
}

function describeOurAnswers(idea) {
  return Object.values(idea.answers || {}).map(sayPlainly).join(" ");
}

function describeChoice() {
  if (plan.unchecked.length) return "The agents attack these ideas first, and look for somebody who would pay. Then you choose.";
  const totals = plan.ideas.map(({ name }) => plan.council[name]?.total).filter((total) => total !== undefined).sort((a, b) => b - a);
  const isClose = totals.length > 1 && totals[0] - totals[1] < SAME_POINTS;
  return `${hasOthers() ? "Each of you votes on your own laptop. Then one of you chooses." : "Take your time. No other choice matters as much."}${isClose ? " The points are close, so the reasons count more." : ""}`;
}

function showNoIdeas() {
  const { idea, ideas, longlist, brief, ours, handover } = plan;
  const isEmpty = !idea && !ideas.length && !longlist.length, hasOurs = Boolean(ours || handover?.text), isMain = !hasNextStep("idea");
  find("ideas-empty").hidden = !isEmpty;
  if (isEmpty) redraw("ideas-empty", [Boolean(brief), hasOurs, isMain], () => [makeBlank("idea", "No ideas yet", !brief ? "The rules come first, because every idea must fit them. Then agents think of about 20 ideas, and you choose one here."
    : "Agents read what the rivals build, think of about 20 ideas and test the best three. Then you choose one here.", !hasOurs && makeButton("I have an idea already", openOursForm, isMain ? "main" : ""))]);
}

function showIdeas() {
  const { idea, ideas } = plan;
  showOurs();
  showLongList();
  showNoIdeas();
  find("ideas-block").hidden = Boolean(idea) || ideas.length === 0;
  find("ideas-hint").textContent = describeChoice();
  redraw("ideas", [ideas, plan.votes, plan.council, plan.solo, plan.people.length, plan.me, plan.ours?.name, plan.unchecked, hasNextStep("idea") && !find("start").hidden], () => ideas.map(makeIdea));
  find("chosen").hidden = find("chosen-more").hidden = !idea;
  find("doubts-block").hidden = !plan.doubts.length;
  redraw("doubts", plan.doubts, () => plan.doubts.map(makeDoubt));
  if (idea) showChosen();
  else tellHead("idea", "Idea", findPage("idea").lead);
}

// ---------- The chosen idea ----------

// One point of the council, and what the team has found out about it.
function makeDoubt({ title, words, tasks }) {
  const row = makeElement("li", "row"), text = makeElement("div", "words"), done = tasks.filter(({ status }) => status === "done"), isSettled = done.length > 0 && done.length === tasks.length;
  text.append(makeElement("b", "", title), makeElement("span", "detail", capitalise(sayPlainly(words))));
  for (const task of tasks) text.append(makeElement("span", "detail", task.status === "done" ? `Found out: ${task.result || task.title}` : `Task: ${task.title}`));
  row.append(text, isSettled ? makeLabel("Settled", "good", "done") : tasks.length ? makeLabel("Being settled", "link") : makeLabel("No task yet", "warn"));
  return row;
}

function showChosen() {
  const { idea, title } = plan;
  tellHead("idea", title || idea.name, idea.one_line);
  redraw("chosen-lines", idea, () => makeFacts([["For", capitalise(idea.user)], ["What it does", capitalise(idea.main_path)], ["Judges remember", capitalise(idea.moment)], ["Biggest risk", capitalise(idea.risk)]]));
  find("not-judged").hidden = Boolean(plan.council[idea.name] || idea.council?.length) || plan.brief?.phase !== "build";
  find("start-council").disabled = false;
  const council = describeCouncil(idea.name);
  const judges = (plan.winners?.judges?.people || []).map((person) => `${person.who} cares about ${person.cares.replace(/\.$/, "")}`).join("; ");
  redraw("chosen-facts", [idea, council, judges, title, plan.me], () => makeFacts([
    ["Chosen by", idea.approved_by === plan.me ? "You" : idea.approved_by], ["Its first name", title && title !== idea.name && idea.name], ["The agents' points", describeEstimate(council)], ["Who judges it", judges],
    ["A judge would tell the others", council.retell], ["Features", idea.features.join("; ")], ["What rivals can't do", idea.different], ["Sponsors' tools", describeUses(idea.sponsors)], ["Closest rivals", describeClosest(idea)],
    ["What the AI does", idea.ai_role], ["Built with", Array.isArray(idea.stack) ? idea.stack.join(", ") : idea.stack], ["Proof we can get", idea.evidence.join("; ")],
    ["Exists already", council.exists], ["Our answer to the agents", describeOurAnswers(idea)],
  ]));
  const others = listOtherIdeas();
  redraw("other-ideas", [others, idea.name], () => others.map(makeOtherIdea));
}

function listOtherIdeas() {
  return plan.ideas.filter(({ name }) => name !== plan.idea?.name);
}

function makeOtherIdea(other) {
  const row = makeElement("li", "row"), words = makeElement("div", "words"), { name } = plan.idea;
  words.append(makeElement("b", "", other.name), makeElement("span", "detail", other.one_line));
  row.append(words, makeButton("Build this instead", async () => {
    find("others-dialog").close();
    if (await askPerson(`Stop building "${name}" and build "${other.name}"?`, `Build ${other.name}`, "Open tasks are dropped, and the plan, proof, rank and video start again. The code stays.")) act("choose", { name: other.name, change: true });
  }));
  return row;
}

PAGE_MENUS.idea = () => {
  const { idea, ideas, brief, handover } = plan;
  const canAsk = ideas.some(({ name }) => plan.council[name]) && brief?.phase === "build" && getChosenAgent();
  return [
    idea && { name: "Change the name", icon: "edit", work: () => openForm("name-dialog") },
    idea && listOtherIdeas().length > 0 && { name: "Build another idea instead", detail: "The plan starts again, the code stays", icon: "refresh", work: () => openForm("others-dialog") },
    canAsk && { name: "Ask the council again", detail: "Every agent judges the ideas. Uses tokens", icon: "agents", work: () => startSearch({ what: "council" }) },
    !idea && { name: handover?.text ? "Change your idea" : "Start from an idea or code of your own", icon: "idea", work: openOursForm },
  ].filter(Boolean);
};

connectForm("ours-form", "plan/adopt", (fields) => ({ text: fields.text.value }));
find("ours-change").addEventListener("click", openOursForm);
