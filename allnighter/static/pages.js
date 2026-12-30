// Every page with its words: what the agents do there, what you do, and what you get.
// The list on the left, the top of each page and the stickers on Tonight are made from it.

const STAGES = [
  {
    page: "rules", parts: ["read"], name: "Rules", lead: "Everything this hackathon asks for, in one place.",
    agents: "Read the hackathon's pages, and save how judges decide, the deadline and what must be handed in.",
    you: "Paste the links. Then compare the deadline with the real page once.",
    get: "A countdown and a checklist that every agent works with.",
  },
  {
    page: "research", parts: ["hunt", "research"], name: "Research", lead: "What won here before, and who else is building right now.",
    agents: "Hunt for everybody who takes part, and study past winners and the judges.",
    you: "Read the lessons before you choose an idea.",
    get: "Patterns that win, ideas that are too common, and a list of rivals.",
  },
  {
    page: "idea", parts: ["idea"], name: "Idea", lead: "The choice that matters most, so it gets the most care.",
    agents: "Read what the rivals build, think of about 20 ideas, and test the best three: real people's words, the closest rivals, a first try.",
    you: "Say what you know well, or which idea you have already. Then compare, and choose one.",
    get: "One idea with one user, one clear path and proof you can collect.",
  },
  {
    page: "build", parts: ["plan", "build"], name: "Build", lead: "Small tasks, so all of you and your agents can work at once.",
    agents: "Split the idea into tasks, take the next free one, test it, and save it as a commit.",
    you: "Give tasks to people, and do the ones that no agent can.",
    get: "One path that works from start to end, and then everything around it.",
  },
  {
    page: "check", parts: ["check"], name: "Check", lead: "Does it work, and what breaks it?",
    agents: "Try to break it: as a real user, as an attacker, and in the code. Before that, Python builds it, runs the tests and clicks through the demo. Every bug is repaired and tried again.",
    you: "Look at the pictures. Would a judge understand them in five seconds?",
    get: "A list of what works and what doesn't, and bugs that are found before a judge finds them.",
  },
  {
    page: "proof", parts: ["evidence"], name: "Proof", lead: "Judges believe results that someone checked.",
    agents: "Look at the rivals and the judges, try proof in small, and collect it. Python checks pull requests and long runs.",
    you: "Ask real people, start a long run, and confirm the files that you have read.",
    get: "Claims that your video and your answers can safely repeat.",
  },
  {
    page: "rank", parts: ["rank"], name: "Rank", lead: "How you compare with the rivals, before the judges do it.",
    agents: "Score every project with the hackathon's own criteria, without knowing which one is yours. Then one reads the strongest rivals' code and plans what to improve.",
    you: "Look at the gaps. This is an AI's estimate, not the jury's.",
    get: "Your place, and the next thing to improve.",
  },
  {
    page: "video", parts: ["video"], name: "Video", lead: "What judges see first, made from your real product.",
    agents: "Write the story and design a look for it. Python records the product, adds the voice and music, and builds the file.",
    you: "Choose a voice, or read the words yourself. Then watch it with sound before anyone else does.",
    get: "A finished video with captions that doesn't look like the others.",
  },
  {
    page: "submit", parts: ["submit"], name: "Submit", lead: "The answers for the form, and a last look as a stranger.",
    agents: "Prepare the README, every answer of the form and a pitch. Python opens your links as a stranger. Then an agent plays the jury.",
    you: "Copy the answers, and submit it yourself. An hour early is best.",
    get: "A project that a stranger can open, install and understand.",
  },
];
const OTHERS = [
  { page: "team", name: "Team", lead: "Who is in, who is working right now, and what you decided together." },
  { page: "agents", name: "Agents", lead: "What each agent did, what is proven, and which role and model it has. They share their work by themselves." },
];
const PAGES = [{ page: "tonight", name: "Tonight" }, ...STAGES, ...OTHERS];

function getStage(part) {
  return STAGES.find((stage) => stage.parts.includes(part)); // undefined when everything is done
}

// ---------- What the pages say about each stage ----------

// "Everything passed" is true only if everything was tried.
function describePassed(check) {
  const untested = check.skipped.length;
  return !check.tested ? "Nothing was tested yet" : untested ? `Nothing failed, ${untested} not tested` : "Everything passed";
}

// Returns [a few words about it, whether its sticker is earned]. A sticker means that this stage is done.
function describeStage(page) {
  const [fact, isDone] = describeFacts(page);
  return [fact, Boolean(isDone) && getStage(plan.part)?.page !== page]; // the next step belongs to it, so something is missing
}

function describeAnswers() {
  const { submission, video, brief, check, final } = plan;
  if (!submission) return null;
  const count = (list) => `${list.length} ${list.length === 1 ? "problem" : "problems"}`;
  if (!video && brief?.video_seconds !== 0 && !plan.skipped.includes("video")) return ["No video yet", false];
  if (check?.problems.length) return [`The check has ${count(check.problems)}`, false];
  if (final?.problems.length && !final.is_old) return [`${count(final.problems)} left`, false];
  return ["Answers are ready", Boolean(final) && !final.is_old];
}

function describeFacts(page) {
  const { brief, winners, rivals, idea, ideas, votes, tasks, check, evidence, ranking, video } = plan;
  const count = (number, one, many) => `${formatNumber(number)} ${number === 1 ? one : many}`;
  const done = tasks.filter((task) => task.status === "done").length;
  const proven = evidence.filter((item) => item.verified).length;
  const isLeftOut = STAGES.find((stage) => stage.page === page)?.parts.some((part) => plan.skipped.includes(part));
  const facts = {
    rules: () => brief && [`${count(brief.criteria.length, "criterion", "criteria")}, ${brief.must.length} to hand in`, true],
    research: () => (winners || rivals) && [winners ? count(rivals, "rival found", "rivals found") : `${count(rivals, "rival", "rivals")}. Next: past winners`, Boolean(winners)],
    idea: () => (idea ? [idea.name, true] : ideas.length && [`${count(ideas.length, "idea", "ideas")}${plan.solo ? "" : `, ${count(Object.keys(votes).length, "vote", "votes")}`}`, false]),
    build: () => tasks.length && [`${done} of ${tasks.length} done`, done === tasks.length],
    check: () => check && (check.is_old ? ["The code changed since", false] : check.problems.length ? [count(check.problems.length, "problem", "problems"), false] : [describePassed(check), check.tested]),
    proof: () => (evidence.length ? [`${proven} of ${evidence.length} verified`, proven === evidence.length && !tasks.some((task) => task.kind === "evidence" && task.status === "open")] : plan.proof_plan && [`${plan.proof_plan.chosen.length} chosen`, false]),
    rank: () => ranking && [`Place ${(!video && ranking.without_video || ranking).rank} of ${ranking.of}${!video && ranking.without_video ? ", no video yet" : ""}`, true],
    video: () => video && [`${Math.round(video.seconds)} seconds`, true],
    submit: describeAnswers,
    team: () => [plan.solo ? "Playing solo" : plan.people.length === 1 ? "Only you" : `${plan.people.filter((person) => ["working", "online"].includes(person.status)).length} of ${plan.people.length} here now`, false],
    agents: () => [`${plan.agents.filter((agent) => agent.here).length} on this laptop`, false],
    tonight: () => [plan.waiting.length ? `${count(plan.waiting.length, "thing waits", "things wait")} for you` : "What's next", false],
  };
  return facts[page]() || [isLeftOut ? "Left out" : "Not started", false];
}

// ---------- The list on the left ----------

function makePageLink({ page, name }) {
  const link = makeElement("a", STAGES.some((stage) => stage.page === page) ? "page-link stage" : "page-link");
  link.href = `#/${page}`;
  link.dataset.stage = page;
  const words = makeElement("span", "words");
  words.append(makeElement("b", "", name), makeElement("span", "fact"));
  link.append(makeSticker(page), words, makeElement("span", "mark"));
  return link;
}

let showsAllStages = false; // the person wants to see them before a hackathon is loaded

function showPageLinks() {
  const current = getStage(plan.part);
  find("all-stages").hidden = Boolean(plan.brief) || showsAllStages;
  find("pages").classList.toggle("early", !find("all-stages").hidden);
  for (const link of find("pages").children) {
    const [fact, isEarned] = describeStage(link.dataset.stage);
    const isCurrent = link.dataset.stage === current?.page;
    link.querySelector(".fact").textContent = fact;
    link.querySelector(".mark").textContent = isCurrent ? "Now" : "";
    link.classList.toggle("earned", isEarned);
    link.classList.toggle("current", isCurrent);
  }
}

// ---------- The top of each page ----------

function makeHeader({ page, name, lead, agents, you, get }) {
  const header = makeElement("header", "page-head");
  const more = makeElement("div", "page-more");
  more.append(makeElement("p", "state"), ...(agents ? [makeHow([["The agents", agents], ["You", you], ["You get", get]])] : []));
  header.append(makeElement("h1", "", name), makeElement("p", "lead", lead), makeSticker(page), more);
  return [header, makeElement("div", "now-slot")];
}

// People read this once, so it's folded.
function makeHow(parts) {
  const how = makeElement("details", "how");
  const list = makeElement("dl");
  for (const [title, text] of parts) {
    const part = makeElement("div");
    part.append(makeElement("dt", "", title), makeElement("dd", "", text));
    list.append(part);
  }
  how.append(makeElement("summary", "", "What happens here?"), list);
  return how;
}

// A page that isn't the current step says so, and leads there.
function showStates() {
  const current = getStage(plan.part);
  for (const { page } of STAGES) {
    const [, isEarned] = describeStage(page);
    find(`page-${page}`).classList.toggle("earned", isEarned);
    const state = document.querySelector(`#page-${page} .state`);
    state.hidden = page === current?.page;
    if (state.hidden) continue;
    const link = makeElement("a", "", current ? `Next: ${STEPS[plan.step][0].replace(/^./, (letter) => letter.toLowerCase())}` : plan.waiting.length ? "See what waits for you" : "Everything is ready");
    link.href = current ? `#/${current.page}` : "#/tonight";
    redraw(`state-${page}`, [isEarned, link.textContent], () => [isEarned ? "Done, so this stage has its sticker. " : "Not finished yet. ", link], state);
  }
}

// ---------- The shelf with the stickers ----------

function showLid() {
  const earned = STAGES.filter(({ page }) => describeStage(page)[1]).map(({ page }) => page);
  find("shelf").hidden = !plan.brief;
  redraw("lid", earned, () => STAGES.map(({ page, name }) => {
    const isEarned = earned.includes(page);
    const link = makeElement("a", isEarned ? "earned" : "");
    link.href = `#/${page}`;
    link.append(makeSticker(page), makeElement("span", "", name));
    if (!isEarned) link.append(makeElement("span", "for-readers", " (not earned yet)"));
    const item = makeElement("li");
    item.dataset.stage = page;
    item.append(link);
    return item;
  }));
  find("lid-text").textContent = earned.length === STAGES.length ? "All nine stickers. Ship it, and get some sleep."
    : `${earned.length} of ${STAGES.length} stickers. A stage gets its sticker when it's done.`;
}

find("pages").append(...PAGES.map(makePageLink));
find("all-stages").addEventListener("click", () => {
  showsAllStages = true;
  showPageLinks();
  find("pages").querySelector(".stage").focus();
});
for (const page of [...STAGES, ...OTHERS]) {
  find(`page-${page.page}`).dataset.stage = page.page;
  find(`page-${page.page}`).prepend(...makeHeader(page));
}
