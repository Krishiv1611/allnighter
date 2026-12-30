// Every page with its words: what the agents do there, what you do, and what you get.
// The tabs, the top of each page and the steps on the page Overview are made from it.

const STAGES = [
  {
    page: "rules", parts: ["read"], name: "Rules", lead: "What this hackathon asks for",
    agents: "Read the hackathon's pages, and save how judges decide, the deadline and what must be handed in.",
    you: "Paste the links. Then compare the deadline with the real page once.",
    get: "A countdown and a checklist that every agent works with.",
  },
  {
    page: "research", parts: ["hunt", "research"], name: "Research", lead: "What wins here, and who else is building",
    agents: "Hunt for everybody who takes part, and study past winners and the judges.",
    you: "Read the lessons before you choose an idea.",
    get: "Patterns that win, ideas that are too common, and a list of rivals.",
  },
  {
    page: "idea", parts: ["idea"], name: "Idea", lead: "What you build, and for whom",
    agents: "Read what the rivals build, think of about 20 ideas, and test the best three: real people's words, the closest rivals, a first try.",
    you: "Say what you know well, or which idea you have already. Then compare, and choose one.",
    get: "One idea with one user, one clear path and proof you can collect.",
  },
  {
    page: "build", parts: ["plan", "build"], name: "Tasks", lead: "Who does what",
    agents: "Split the idea into tasks, take the next free one, test it, and save it as a commit.",
    you: "Give tasks to people, and do the ones that no agent can.",
    get: "One path that works from start to end, and then everything around it.",
  },
  {
    page: "check", parts: ["check"], name: "Tests", lead: "Does it work, and what breaks it?",
    agents: "Try to break it: as a real user, as an attacker, and in the code. Before that, Python builds it, runs the tests and clicks through the demo. Every bug is repaired and tried again.",
    you: "Look at the pictures. Would a judge understand them in five seconds?",
    get: "A list of what works and what doesn't, and bugs that are found before a judge finds them.",
  },
  {
    page: "proof", parts: ["evidence"], name: "Proof", lead: "What you can show the judges",
    agents: "Look at the rivals and the judges, try proof in small, and collect it. Python checks pull requests and long runs.",
    you: "Ask real people, start a long run, and confirm the files that you have read.",
    get: "Claims that your video and your answers can safely repeat.",
  },
  {
    page: "rank", parts: ["rank"], name: "Rank", lead: "An estimate by AI agents, not by the judges",
    agents: "Score every project with the hackathon's own criteria, without knowing which one is yours. Then one reads the strongest rivals' code and plans what to improve.",
    you: "Look at the gaps. This is an AI's estimate, not the jury's.",
    get: "Your place, and the next thing to improve.",
  },
  {
    page: "video", parts: ["video"], name: "Video", lead: "What judges see first",
    agents: "Write the story and design a look for it. Python records the product, adds the voice and music, and builds the file.",
    you: "Choose a voice, or read the words yourself. Then watch it with sound before anyone else does.",
    get: "A finished video with captions that doesn't look like the others.",
  },
  {
    page: "submit", parts: ["submit"], name: "Entry", lead: "You submit it yourself. No agent ever does",
    agents: "Prepare the README, every answer of the form and a pitch. Python opens your links as a stranger. Then an agent plays the jury.",
    you: "Copy the answers, and submit it yourself. An hour early is best.",
    get: "A project that a stranger can open, install and understand.",
  },
];
const OTHERS = [
  { page: "team", name: "People", lead: "Everybody sees the same plan" },
  { page: "agents", name: "Agents", lead: "Who can work on this laptop" },
  { page: "activity", name: "Activity", lead: "What people and agents did, and where the tokens went" },
  { page: "chat", name: "Chat" },
  { page: "settings", name: "Settings", lead: "Autopilot, agents, GitHub and the look" },
];
const PAGES = [{ page: "tonight", name: "Overview" }, ...STAGES, ...OTHERS];
// The tabs. A tab with several pages shows them in a row below it.
const TABS = [
  { name: "Overview", icon: "home", pages: ["tonight"] }, { name: "Chat", icon: "chat", pages: ["chat"] }, { name: "Plan", icon: "plan", pages: ["rules", "research", "idea"] },
  { name: "Tasks", icon: "tasks", pages: ["build"] }, { name: "Check", icon: "check", pages: ["check", "proof", "rank"] }, { name: "Submit", icon: "submit", pages: ["video", "submit"] },
  { name: "Team", icon: "team", pages: ["team", "agents", "activity"] },
];

function getStage(part) {
  return STAGES.find((stage) => stage.parts.includes(part)); // undefined when everything is done
}

// ---------- What the pages say about each stage ----------

// "Everything passed" is true only if everything was tried.
function describePassed(check) {
  const untested = check.skipped.length;
  return !check.tested ? "Nothing was tested yet" : untested ? `Nothing failed, ${untested} not tested` : "Everything passed";
}

// Returns [a few words about it, whether this stage is done].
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
    activity: () => ["Sessions and tokens", false],
    chat: () => ["", false],
    settings: () => ["", false],
    tonight: () => [plan.waiting.length ? `${count(plan.waiting.length, "thing waits", "things wait")} for you` : "What's next", false],
  };
  return facts[page]() || [isLeftOut ? "Left out" : "Not started", false];
}

// ---------- The tabs, and the pages inside a tab ----------

function findPage(name) {
  return PAGES.find(({ page }) => page === name);
}

function getTab(page) {
  return TABS.find(({ pages }) => pages.includes(page)); // undefined for the settings
}

function makeTab({ name, icon, pages }) {
  const link = makeElement("a", "tab");
  link.dataset.tab = pages[0];
  link.append(makeIcon(icon), makeElement("span", "", name), makeElement("span", "mark"));
  return link;
}

// The number beside a tab: [text, "warn" or "", what it means].
function countTab(first) {
  const { tasks, check, talk } = plan;
  const open = tasks.filter((task) => task.status === "open").length, problems = check && !check.is_old ? check.problems.length : 0;
  if (first === "build" && open) return [String(open), "", `${open} open`];
  if (first === "check" && problems) return [String(problems), "warn", problems === 1 ? "1 problem" : `${problems} problems`];
  if (first === "chat" && talk.some(({ state }) => state === "working")) return ["", "live", "an agent is working"];
  return ["", "", ""];
}

// Everything that shows where the person is. It needs no plan, so that a click works at once.
function showPlace(shown) {
  const tab = getTab(shown), now = plan && getStage(plan.part)?.page;
  for (const link of find("pages").children) {
    const { pages } = TABS.find((one) => one.pages[0] === link.dataset.tab);
    link.href = `#/${pages.includes(now) ? now : pages[0]}`; // a tab leads to the page where the work goes on
    if (tab?.pages === pages) link.setAttribute("aria-current", "true");
    else link.removeAttribute("aria-current");
  }
  find("pages").querySelector("[aria-current]")?.scrollIntoView({ block: "nearest", inline: "center" }); // on a phone the row is longer than the screen
  const pages = tab?.pages.length > 1 ? tab.pages : [];
  find("subpages").hidden = !pages.length;
  find("subpages").setAttribute("aria-label", tab ? `Pages of ${tab.name}` : "");
  const done = plan ? pages.filter((page) => describeStage(page)[1]) : [];
  redraw("subpages", [pages, shown, done], () => {
    const row = makeElement("div", "segments");
    row.append(...pages.map((page) => {
      const link = makeElement("a", "", findPage(page).name);
      link.href = `#/${page}`;
      if (page === shown) link.setAttribute("aria-current", "page");
      if (done.includes(page)) link.append(makeIcon("done"), makeElement("span", "for-readers", " (done)"));
      return link;
    }));
    return [row];
  });
}

function showPageLinks() {
  showPlace(getPage());
  for (const link of find("pages").children) {
    const [text, tone, words] = countTab(link.dataset.tab);
    redraw(`mark-${link.dataset.tab}`, [text, tone, words], () => {
      if (!words) return [];
      const count = makeElement("span", tone === "live" ? "live" : `count ${tone}`, text);
      count.setAttribute("aria-hidden", "true");
      return [count, makeElement("span", "for-readers", ` (${words})`)];
    }, link.querySelector(".mark"));
  }
}

// ---------- The top of each page ----------

const PAGE_MENUS = {}; // what stands behind the three dots of a page. The page's own file fills it: PAGE_MENUS.rules = () => [{ name, icon, work }]

function makeHeader({ page, name, lead, agents, you, get }) {
  const header = makeElement("header", "page-head"), words = makeElement("div", "words"), acts = makeElement("div", "buttons page-acts");
  words.append(makeElement("h1", "", name), makeElement("p", "lead", lead));
  if (agents || page in PAGE_MENUS) acts.append(makeMore(`More on the page ${name}`, () => [...(PAGE_MENUS[page]?.() || []), ...(agents ? [PAGE_MENUS[page] && null, { name: "About this page", icon: "help", work: () => tellAbout(name, [["The agents", agents], ["You", you], ["You get", get]]) }] : [])].filter((item) => item !== undefined)));
  header.append(words, acts);
  return [header, makeElement("div", "now-slot")];
}

// The one main button of a page stands before its three dots. The title and the line below it can say how things are.
function addToHead(page, ...buttons) {
  find(`page-${page}`).querySelector(".page-acts").prepend(...buttons);
}

function tellHead(page, title, lead) {
  const words = find(`page-${page}`).querySelector(".page-head .words");
  words.querySelector("h1").textContent = title;
  words.querySelector(".lead").textContent = lead;
}

// People read this once, so it opens only when they ask.
function tellAbout(name, parts) {
  const list = makeElement("dl", "how");
  for (const [title, text] of parts) {
    const part = makeElement("div");
    part.append(makeElement("dt", "", title), makeElement("dd", "", text));
    list.append(part);
  }
  openDialog(`About ${name}`, "", "", list);
}

// ---------- What needs you, and the menu at the top right ----------

function showInbox() {
  const count = plan.waiting.length;
  redraw("inbox", count, () => [makeIcon("bell"), ...(count ? [makeElement("span", "count warn", String(count))] : [])]);
  find("inbox").setAttribute("aria-label", `Needs you: ${count || "nothing"}`);
  redraw("me", plan.me, () => [makeFace(plan.me, true)]);
}

find("inbox").addEventListener("click", () => openMenu(find("inbox"), plan.waiting.map((item) => {
  const [title, more] = splitWaiting(item.text);
  return { name: title, detail: more, icon: "person", work: () => goTo(item.page, () => findWaiting(item)) };
}), "Nothing needs you right now."));

// "Put the app online. Done when: Everybody can open its link" has a title and a detail.
function splitWaiting(text) {
  const [title, ...more] = text.split(/\.? Done when: /);
  return [title, more.length ? `Done when: ${more.join(" ")}` : ""];
}

const THEMES = [["light", "Light", "sun"], ["dark", "Dark", "moon"]];

function setTheme(theme) {
  localStorage.setItem("theme", theme);
  document.documentElement.dataset.theme = theme;
  showThemes();
}

function showThemes() {
  const chosen = document.documentElement.dataset.theme;
  redraw("themes", chosen, () => THEMES.map(([id, name]) => {
    const button = makeButton(name, () => setTheme(id));
    button.setAttribute("aria-pressed", id === chosen);
    return button;
  }));
}

find("me").addEventListener("click", () => {
  const [id, name, icon] = THEMES.find(([theme]) => theme !== document.documentElement.dataset.theme);
  openMenu(find("me"), [
    { name: `${name} look`, icon, work: () => setTheme(id) },
    { name: "Settings", icon: "settings", href: "#/settings" },
    { name: "How a team works together", icon: "help", work: tellAboutTeam },
  ]);
});

function tellAboutTeam() {
  tellAbout("working together", [
    ["1. One plan for everybody", "One of you puts the project on GitHub and adds the others on the page Team. Everyone presses \"Join the team\" once."],
    ["2. Share out the tasks", "On the page Tasks, one click gives each of you a fair part. You can change every name."],
    ["3. Everyone starts Autopilot", "Your agents do your tasks first. Two agents never take the same task."],
    ["4. Decide together", "What only a person can do stands under \"Needs you\" on the page Overview."],
  ]);
}

// app.js calls this at the end, when every page has filled its menu.
function buildFrame() {
  find("pages").append(...TABS.map(makeTab));
  for (const page of [...STAGES, ...OTHERS]) if (page.lead) find(`page-${page.page}`).prepend(...makeHeader(page));
  showThemes();
}
