// From the first link to the tasks: the pages "Tonight", "Rules", "Research", "Idea", "Build" and "Team".
// Every teammate sees the same plan here.

const STEPS = {
  read: ["Which hackathon is it?", "Paste its link. An agent saves how judges decide, the deadline and what you must hand in."],
  research: ["Find out what wins here", "An agent studies past winners and scans GitHub for rival projects."],
  idea: ["Choose what to build", "An agent suggests three ideas that fit the criteria, the time and the gaps between rivals."],
  council: ["Let the agents attack the ideas", "Every agent on this laptop judges the ideas once, in a fresh session, and says why each could lose."],
  choose: ["Choose what to build", "Compare the ideas, vote, talk about them, and choose one."],
  plan: ["Split the work", "An agent makes tasks that don't touch the same files, so all of you can work at once."],
  build: ["Build the next task", "The agent takes the next free task, and starts with yours."],
  check: ["Check that everything works", "Builds the project, runs its tests, tries the demo and looks for leaked keys. This needs no AI."],
  fix: ["Fix what the check found", "An agent repairs these problems."],
  rank: ["Compare us with the rivals", "An agent scores every project with the hackathon's own criteria, without knowing which one is ours."],
  improve: ["Improve our weakest point", "An agent works on the gap that costs the most points."],
  evidence: ["Choose the proof that convinces", "An agent suggests proof for this project. Python chooses by the criteria, the time left and what strong rivals show, and turns it into tasks."],
  eyes: ["Let a stranger look at it", "An agent that knows nothing about the project sees only its pictures, and says what it doesn't understand."],
  video: ["Make the video", "An agent writes the story and designs a look for it. Python records the product and builds the file."],
  submit: ["Write the submission", "An agent prepares the README and every answer of the form. You submit it yourself."],
  final: ["Look at it as a judge would", "Opens the public repository and every link, and installs a fresh copy. This needs no AI."],
  done: ["Ready to submit", "Watch the video once more, copy the answers for the form, and submit it yourself. An hour early is best."],
  over: ["The deadline has passed", "Judges may still open your links, so keep the project online. Then get some sleep."],
};
const JOB_NAMES = {
  step: "An agent is doing this step", loop: "The agents are working alone", read: "Reading the hackathon", check: "Checking everything",
  rank: "Comparing us with the rivals", scan: "Looking for rivals", preview: "Making preview pictures", video: "Making the video",
  council: "The agents judge the ideas", evidence: "Choosing the proof", final: "Looking at it as a judge would",
  eyes: "A stranger looks at it", team: "Sharing this project with your team",
};
const WITHOUT_AGENT = { check: "Run the check", rank: "Compare us now", council: "Ask the council", evidence: "Choose the proof", eyes: "Let a stranger look", final: "Look as a judge would" }; // Python starts these itself

let plan = null;

// ---------- Small texts ----------

function describeDuration(seconds) {
  if (seconds < 60) return `${Math.max(0, Math.floor(seconds))} s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes >= 72 * 60) return `${Math.floor(minutes / 60 / 24)} days`;
  return minutes >= 60 ? `${Math.floor(minutes / 60)} h ${minutes % 60} min` : `${minutes} min`;
}

function describeAgo(seconds) {
  const past = Date.now() / 1000 - seconds;
  return past < 90 ? "just now" : `${describeDuration(past)} ago`;
}

function getAgentName(id) {
  return plan.agents.find((agent) => agent.id === id)?.name || id;
}

// "krish/claude" becomes "krish's Claude Code", or "Your Claude Code".
function describeHolder(holder) {
  const [person, agent] = holder.split("/");
  return person === plan.me ? `Your ${getAgentName(agent)}` : `${person}'s ${getAgentName(agent)}`;
}

function makeItems(texts) {
  return texts.map((text) => makeElement("li", "", text));
}

function makeFacts(facts) {
  return facts.filter(([, text]) => text).flatMap(([name, text]) => {
    const row = makeElement("div");
    row.append(makeElement("dt", "", name), makeElement("dd", "", String(text)));
    return [row];
  });
}

const DAY_AND_TIME = { weekday: "short", hour: "2-digit", minute: "2-digit" };
const DATE_AND_TIME = { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" };

// ---------- Tonight: the time ----------

function getPlace(time) {
  const { started, deadline_time: end } = plan.brief;
  return Math.min(1, Math.max(0, (time - started) / (end - started)));
}

function makeStar(time, isBright, title) {
  const star = makeElement("i", isBright ? "bright" : "");
  star.style.left = `${getPlace(time) * 100}%`;
  star.title = title;
  return star;
}

function showTime() {
  const { brief, idea } = plan;
  find("side-time").hidden = find("line").hidden = !brief;
  find("hack-name").textContent = brief ? brief.name : "Welcome to your next hackathon";
  find("hack-idea").textContent = idea ? `${idea.name}: ${idea.one_line}` : brief ? "No idea chosen yet." : "Paste its link below. From there, this page always shows the time, what's next and what waits for you.";
  if (!brief) {
    find("time-left").textContent = "Let's win one";
    return;
  }
  const now = Date.now() / 1000;
  const isOver = now >= brief.deadline_time;
  const left = describeDuration(brief.deadline_time - now);
  find("time-left").textContent = isOver ? "Time is up" : `${left} left`;
  find("side-left").textContent = isOver ? "Time is up" : `${left} left`;
  find("side-bar").style.width = `${getPlace(now) * 100}%`;
  find("line").style.setProperty("--now", getPlace(now));
  find("line").style.setProperty("--freeze", getPlace(brief.freeze_time));
  find("line").classList.toggle("working", isAnyoneWorking());
  find("mark-start").textContent = `Started ${formatTime(brief.started, DAY_AND_TIME)}`;
  find("mark-freeze").textContent = brief.phase === "build" ? `New features stop ${formatTime(brief.freeze_time, DAY_AND_TIME)}` : "New features have stopped";
  find("mark-end").textContent = `Submit by ${formatTime(brief.deadline_time, DATE_AND_TIME)}`;

  const done = plan.tasks.filter((task) => task.status === "done");
  const proven = plan.evidence.filter((item) => item.verified);
  redraw("stars", [done, proven, brief.deadline_time], () => [
    ...done.map((task) => makeStar(task.changed, false, task.title)), ...proven.map((item) => makeStar(item.time, true, item.claim)),
  ]);
}

function isAnyoneWorking() {
  return Boolean(plan.holder || plan.tasks.some((task) => task.holder) || isJobRunning());
}

function showBusy() {
  const rows = plan.tasks.filter((task) => task.holder).map((task) => [describeHolder(task.holder), task.title]);
  if (plan.holder) rows.unshift([describeHolder(plan.holder), STEPS[plan.step][0]]);
  for (const person of plan.people) {
    for (const { agent, step } of person.work) if (!step) rows.push([describeHolder(`${person.name}/${agent}`), "In a session of its own"]);
  }
  redraw("busy", rows, () => (rows.length ? rows.map(([who, what]) => {
    const item = makeElement("li");
    item.append(makeElement("b", "", who), makeElement("span", "", what));
    return item;
  }) : [makeElement("li", "nobody", "Nobody is working right now.")]));
}

// ---------- The next step ----------

function getChosenAgent() {
  const here = plan.agents.filter((agent) => agent.here).map((agent) => agent.id);
  const saved = localStorage.getItem("agent");
  return here.includes(saved) ? saved : here[0];
}

function showAgentChoice() {
  redraw("agent-choice", [plan.agents, getChosenAgent()], () => [
    makeElement("legend", "", "Who does it?"),
    ...plan.agents.map((agent) => {
      const label = makeElement("label");
      const input = makeElement("input");
      Object.assign(input, { type: "radio", name: "agent", value: agent.id, checked: agent.id === getChosenAgent(), disabled: !agent.here });
      input.addEventListener("change", () => {
        localStorage.setItem("agent", agent.id);
        input.blur();
      });
      label.append(input, makeElement("span", "", agent.here ? agent.name : `${agent.name} (not on this laptop)`));
      return label;
    }),
  ]);
}

function describeNow() {
  const { step, tasks, brief } = plan;
  const [title, text] = STEPS[step];
  if (plan.holder && !isJobRunning()) return [title, `${describeHolder(plan.holder)} is doing this right now.`];
  if (step === "read" && plan.has_sources) return [title, "The page is saved. Now an agent has to write down what it asks for."];
  if (step === "done" && plan.waiting.length) return ["Almost ready to submit", "The agents are done. Look at what still waits for one of you, then submit it yourself. An hour early is best."];
  if (step === "choose" && plan.solo) return [title, "Compare the ideas, sleep on it if you can, and choose one."];
  if (step === "build") {
    const open = tasks.filter((task) => task.status === "open" && !task.by_hand).length;
    const frozen = brief.phase === "build" ? "" : " Only fixes and proof are left, because the deadline is near.";
    return [title, `${open} of ${tasks.length} tasks are open. ${text}${frozen}`];
  }
  return [title, text];
}

function showNow() {
  const { step } = plan;
  const [title, text] = describeNow();
  find("now-title").textContent = title;
  find("now-text").textContent = text;
  const list = { fix: plan.check?.problems, improve: plan.ranking?.missing.map((name) => `Strong rivals have this and we don't: ${name}`) }[step] || [];
  const known = Object.entries(plan.about).map(([person, text]) => `${person === "me" ? "You" : person}: ${text}`);
  const shown = step === "idea" ? known : list;
  redraw("now-list", shown, () => makeItems(shown));

  const canStart = !["choose", "done", "over"].includes(step) && !(step === "read" && !plan.has_sources);
  const isBusy = isJobRunning() || Boolean(plan.holder);
  find("read-form").hidden = step !== "read";
  find("read-button").disabled = isBusy || !getChosenAgent();
  find("solo-hint").hidden = step !== "read" || Boolean(plan.solo) || plan.has_team || plan.people.length > 1;
  find("about-form").hidden = step !== "idea";
  find("start-step").hidden = !canStart;
  find("free-step").hidden = !plan.holder || isJobRunning();
  find("skip-step").hidden = !plan.can_skip || isBusy;
  find("agent-choice").hidden = step in WITHOUT_AGENT || (!canStart && step !== "read");
  find("start-step").textContent = WITHOUT_AGENT[step] || "Do this step";
  find("start-step").disabled = isBusy || !getChosenAgent();
  find("alone").hidden = !canStart || step === "read";
  showAgentChoice();
  const leftOut = plan.skipped.filter((name) => name !== "video" || plan.brief?.video_seconds !== 0); // a hackathon without a video needs none
  redraw("left-out", leftOut, () => leftOut.map((name) => makeButton(`Do it after all: ${STEPS[name][0].toLowerCase()}`, () => act("skip", { step: name, undo: true }), "quiet")));
  const stage = getStage(plan.part) || STAGES.at(-1);
  find("open-step").textContent = `Open ${stage.name}`;
  find("open-step").href = `#/${stage.page}`;
  redraw("waiting", plan.waiting, () => (plan.waiting.length ? plan.waiting.map((item) => {
    const row = makeElement("li", "", `${item.text} `);
    const link = makeElement("a", "", `Open ${PAGES.find(({ page }) => page === item.page).name}`);
    link.href = `#/${item.page}`;
    row.append(link);
    return row;
  }) : [makeElement("li", "nobody", "Nothing right now. The agents have all they need.")]));
}

// ---------- Rules ----------

function showRules() {
  const { brief } = plan;
  find("rules-block").hidden = !brief;
  find("rules-empty").hidden = Boolean(brief);
  if (!brief) return;
  const missing = brief.unconfirmed || [];
  find("unconfirmed").hidden = missing.length === 0;
  find("unconfirmed").textContent = `Check these yourself, because no saved page confirms them: ${missing.join("; ")}`;
  const sum = brief.criteria.reduce((total, item) => total + item.weight, 0);
  redraw("criteria", brief.criteria, () => brief.criteria.map((item) => {
    const share = Math.round((item.weight / sum) * 100);
    const row = makeElement("li");
    const bar = makeElement("div", "bar");
    bar.append(makeElement("i"));
    bar.firstChild.style.width = `${share}%`;
    row.append(makeElement("b", "", item.name), makeElement("span", "share", `${share}%`), bar);
    if (item.means) row.append(makeElement("span", "detail", item.means));
    return row;
  }));
  redraw("must", brief.must, () => brief.must.map((item) => makeElement("li", "", item)));
  const list = (value) => (Array.isArray(value) ? value.join("; ") : value);
  redraw("rules-more", brief, () => makeFacts([
    ["How judging works", brief.judging], ["Prizes", list(brief.tracks)], ["Tools of the sponsors", list(brief.sponsor_tools)],
    ["Code from before the start", brief.old_code], ["AI judges", brief.ai_judges], ["Video", brief.video_seconds && `At most ${brief.video_seconds} seconds`],
    ["Will judges see a user interface?", brief.frontend ? "Yes, so design counts" : "No"], ["Read from", list(brief.sources)],
  ]));
  find("deadline-text").textContent = formatTime(brief.deadline_time, DATE_AND_TIME);
}

// ---------- Research ----------

function showResearch() {
  const { winners, rival_list: rivals, brief } = plan;
  const fill = (id, items, empty) => redraw(id, items || [], () => (items?.length ? makeItems(items) : [makeElement("li", "nobody", empty)]));
  fill("lessons", winners?.lessons, "An agent hasn't studied past winners yet.");
  fill("open", winners?.open, "Nothing saved yet.");
  fill("crowded", winners?.crowded, "Nothing saved yet.");
  const projects = (winners?.projects || []).filter((project) => project.name);
  redraw("winners", projects, () => (projects.length ? [makeElement("h3", "", "They won before"), ...projects.map((project) => {
    const item = makeElement("p", "winner");
    item.append(makeElement("b", "", project.name), ` ${project.what || ""}`, makeElement("span", "detail", [project.prize, project.event].filter(Boolean).join(", ")));
    return item;
  })] : []));
  find("start-scan").disabled = isJobRunning() || !brief;
  find("scan-first").hidden = Boolean(brief);
  find("found-title").textContent = plan.rivals ? `${plan.rivals} rivals` : "No rivals found yet";
  if (plan.coverage) find("coverage").textContent = plan.coverage;
  redraw("closed-lists", plan.closed_lists, () => {
    find("list-paste").open = plan.closed_lists.length > 0;
    return [makeElement("b", "", "This list doesn't let programs read it. Open it and copy it for us: "), ...plan.closed_lists.map((place) => makeLink(place, place))];
  });
  find("closed-lists").hidden = !plan.closed_lists.length;
  const shown = allRivals.length >= plan.rivals ? allRivals : rivals;
  find("all-rivals").hidden = shown.length >= plan.rivals;
  find("all-rivals").textContent = `Show all ${plan.rivals} rivals`;
  redraw("found", shown, () => shown.map(makeRival));
}

let allRivals = []; // the page asks for them only when a person wants to see everybody
let copiedLinks = "";
const HOW_SURE = { listed: ["working", "On the list"], named: ["working", "Names it"], likely: ["Outdated", "Maybe"], similar: ["invited", "Similar idea"] };

function makeRival(rival) {
  const item = makeElement("li");
  const [style, text] = HOW_SURE[rival.sure] || HOW_SURE.similar;
  item.append(rival.page ? makeLink(rival.page, rival.name) : makeProjectLink(rival.name), " ", makeElement("span", `status ${style}`, text));
  item.append(makeElement("span", "detail", rival.description || rival.title || "No description"));
  return item;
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

function makeProjectLink(name) {
  return makeLink(`https://github.com/${name}`, name);
}

function makeLink(address, text) {
  const link = makeElement("a", "", text);
  if (/^https?:\/\//.test(address)) Object.assign(link, { href: address, target: "_blank", rel: "noopener noreferrer" });
  return link;
}

// ---------- Idea ----------

function describeCouncil(name) {
  const council = plan.council[name];
  const join = (word) => [...new Set((council?.said || []).map((said) => said[word]).filter(Boolean))].join("; ");
  return { total: council?.total, loses: join("loses"), exists: join("exists"), test_first: join("test_first") };
}

function makeIdea(idea) {
  const item = makeElement("article", "idea");
  const voters = Object.entries(plan.votes).filter(([, name]) => name === idea.name).map(([person]) => person);
  const council = describeCouncil(idea.name);
  const facts = makeElement("dl", "facts");
  facts.append(...makeFacts([["For", idea.user], ["How it helps", idea.main_path], ["Time to a working version", idea.hours && `${idea.hours} hours`], ["Why it could lose", council.loses || idea.risk]]));
  const more = makeElement("details");
  const moreFacts = makeElement("dl", "facts");
  moreFacts.append(...makeFacts([
    ["What rivals can't do", idea.different], ["Exists already", council.exists], ["Biggest risk", idea.risk], ["Test this first", council.test_first], ["Proof we can get", idea.evidence.join("; ")],
  ]));
  more.append(makeElement("summary", "", "Rivals, risk and proof"), moreFacts);
  const buttons = makeElement("div", "inline");
  buttons.append(
    makeButton("Build this one", () => {
      if (confirm(`Build "${idea.name}"? The agents will plan the work for it next.`)) act("choose", { name: idea.name });
    }, "main"),
  );
  if (!plan.solo) {
    buttons.append(makeButton(voters.includes(plan.me) ? "Your vote" : "Vote", () => act("vote", { name: idea.name })));
    buttons.lastChild.setAttribute("aria-pressed", voters.includes(plan.me));
  }
  item.append(makeElement("h3", "vinyl", idea.name), makeElement("p", "", idea.one_line));
  const score = makeElement("div", "score"); // empty without a council, so that all cards keep the same rows
  if (council.total !== undefined) {
    const bar = makeElement("div", "bar");
    bar.append(makeElement("i"));
    bar.firstChild.style.width = `${council.total}%`;
    score.append(makeElement("b", "", String(Math.round(council.total))), makeElement("span", "", "of 100, the council's estimate"), bar);
  }
  item.append(score, facts, more, makeElement("p", "voters", plan.solo ? "" : voters.length ? `Votes: ${voters.map((name) => (name === "me" ? "you" : name)).join(", ")}` : "No votes yet"), buttons);
  return item;
}

function showIdeas() {
  const { idea, ideas } = plan;
  find("ideas-empty").hidden = Boolean(idea) || ideas.length > 0;
  find("ideas-block").hidden = Boolean(idea) || ideas.length === 0;
  find("ideas-hint").textContent = plan.solo ? "Take your time here. No other choice matters as much." : "Everyone can vote on their own laptop. Then one of you decides.";
  redraw("ideas", [ideas, plan.votes, plan.council, plan.solo], () => ideas.map(makeIdea));
  find("chosen").hidden = !idea;
  if (!idea) return;
  const others = ideas.filter(({ name }) => name !== idea.name);
  find("change-idea").hidden = others.length === 0;
  redraw("other-ideas", [others, idea.name], () => others.map((other) => {
    const item = makeElement("li", "", `${other.name}: ${other.one_line} `);
    item.append(makeButton("Build this one instead", () => {
      if (confirm(`Stop building "${idea.name}" and build "${other.name}"? Open tasks are dropped, and the plan, proof, rank and video start again. The code stays.`)) act("choose", { name: other.name, change: true });
    }, "quiet"));
    return item;
  }));
  find("chosen-by").textContent = `Chosen by ${idea.approved_by === "me" ? "you" : idea.approved_by}. Every agent builds this:`;
  find("chosen-name").textContent = idea.name;
  find("chosen-line").textContent = idea.one_line;
  const council = describeCouncil(idea.name);
  redraw("chosen-facts", [idea, council], () => makeFacts([
    ["For", idea.user], ["The main path", idea.main_path], ["Features", idea.features.join("; ")], ["What rivals can't do", idea.different],
    ["What the AI does", idea.ai_role], ["Built with", Array.isArray(idea.stack) ? idea.stack.join(", ") : idea.stack], ["Proof we can get", idea.evidence.join("; ")],
    ["Biggest risk", idea.risk], ["Why it could lose", council.loses], ["Exists already", council.exists], ["Test this first", council.test_first],
  ]));
}

// ---------- Build ----------

async function act(path, data) {
  let answer;
  try {
    answer = await sendToAllnighter(`plan/${path}`, data);
  } catch (error) {
    alert(error.message);
  }
  document.activeElement.blur();
  await refresh();
  return answer;
}

function makeMenu(label, options, value, onChange) {
  const menu = makeElement("select");
  menu.setAttribute("aria-label", label);
  menu.append(...options.map(([id, text]) => makeOption(id, text, id === (value || ""))));
  menu.addEventListener("change", () => onChange(menu.value));
  return menu;
}

function makeTask(task) {
  const item = makeElement("li", `task ${task.kind}`);
  item.append(makeElement("b", "", task.title));
  if (task.status === "done") {
    item.append(makeElement("span", "detail", task.result || "Done"), makeButton("Open again", () => act("task/change", { id: task.id, status: "open" }), "quiet"));
    return item;
  }
  item.append(makeElement("span", "detail", `Done when: ${task.done_when}`));
  if (task.holder) item.append(makeElement("span", "holder", `${describeHolder(task.holder)} is on it`));
  if (task.by_hand && task.notes) item.append(makeElement("span", "detail", task.notes));
  const change = (name) => (value) => act("task/change", { id: task.id, [name]: value });
  const people = [...new Set([...plan.people.map((person) => person.name), task.person].filter(Boolean))];
  const owners = makeElement("div", "owners");
  owners.append(
    makeMenu(`Who does "${task.title}"`, [["", "Anyone"], ...people.map((name) => [name, name === "me" ? "You" : name])], task.person, change("person")),
    makeMenu(`Which agent does "${task.title}"`, [["", "Any agent"], ...plan.agents.map((agent) => [agent.id, agent.name])], task.agent, change("agent")),
  );
  const buttons = makeElement("div", "inline");
  buttons.append(
    makeButton("Done", () => act("task/change", { id: task.id, status: "done", result: `Marked as done by ${plan.me === "me" ? "you" : plan.me}` })),
    ...(task.by_hand ? [makeButton("Give it to the agents", () => act("task/change", { id: task.id, by_hand: false }), "quiet")] : []),
    ...(task.holder ? [makeButton("Free it", () => { if (confirm("Has this agent stopped? Then others may take the task.")) act("free", { name: task.id }); }, "quiet")] : []),
    makeButton("Drop", () => { if (confirm(`Drop the task "${task.title}"?`)) act("task/change", { id: task.id, status: "dropped" }); }, "quiet"),
  );
  if (!plan.solo) item.append(owners);
  item.append(buttons);
  return item;
}

function showPlanTasks() {
  const { tasks } = plan;
  find("tasks-block").hidden = !plan.idea;
  find("tasks-empty").hidden = Boolean(plan.idea);
  const done = tasks.filter((task) => task.status === "done");
  const open = tasks.filter((task) => task.status === "open");
  find("progress-text").textContent = tasks.length ? `${done.length} of ${tasks.length} tasks done` : "No tasks yet";
  find("progress-bar").style.width = `${tasks.length ? (done.length / tasks.length) * 100 : 0}%`;
  const groups = [
    ["Free to take", open.filter((task) => !task.holder && !task.by_hand), "Every free task is taken."],
    ["Being done now", open.filter((task) => task.holder), "Nobody has started one."],
    ["For a person", open.filter((task) => !task.holder && task.by_hand), "Nothing needs a person."],
    ["Done", done, "The first one is the hardest."],
  ];
  redraw("task-list", [groups, plan.people.map((person) => person.name), plan.solo], () => groups.map(([title, group, empty]) => {
    const column = makeElement("section");
    const list = makeElement("ul");
    list.append(...(group.length ? group.map(makeTask) : [makeElement("li", "nobody", empty)]));
    column.append(makeElement("h3", "", `${title} (${group.length})`), list);
    return column;
  }));
}

// ---------- Team ----------

function showPeople() {
  const { people, me, solo, has_team: hasTeam } = plan;
  const states = { working: "Working", online: "Online", away: "Away", invited: "Invited" };
  redraw("people", [people, plan.agents, hasTeam, Math.floor(Date.now() / 60000)], () => people.map((person) => {
    const item = makeElement("li");
    const isUs = person.name === me;
    const agents = (isUs ? plan.agents.filter((agent) => agent.here).map((agent) => agent.id) : person.agents).map(getAgentName).join(", ");
    const used = Object.values(person.tokens).reduce((sum, tokens) => sum + tokens, 0);
    const name = me === "me" && isUs ? "You" : isUs ? `${person.name} (you)` : person.name;
    const face = makeElement("span", `face ${person.status}`, name[0].toUpperCase());
    face.setAttribute("aria-hidden", "true");
    const words = makeElement("div");
    words.append(
      makeElement("b", "", name), makeElement("span", `status ${person.status}`, states[person.status]),
      ...person.work.map(({ agent, step, title }) => makeElement("span", "work", `${getAgentName(agent)}: ${title || STEPS[step]?.[0] || "in a session of its own"}`)),
    );
    if (person.status === "invited") words.append(makeElement("span", "detail", hasTeam ? "They have to accept GitHub's invitation, and run: allnighter team on" : "On your list. They can't see this plan yet."));
    else words.append(makeElement("span", "detail", [agents || "No agent yet", person.status === "away" && `here ${describeAgo(person.seen)}`, used && `${used.toLocaleString()} new tokens used by the loop`].filter(Boolean).join(", ")));
    item.append(face, words);
    if (!isUs) item.append(makeButton("Remove", async () => {
      const lose = hasTeam ? " They lose the team's private repository on GitHub." : "";
      if (!confirm(`Remove ${person.name} from the team?${lose} Their open tasks become free.`)) return;
      find("people-result").textContent = (await act("member/remove", { name: person.name }))?.said || "";
    }, "quiet"));
    return item;
  }));
  find("people-hint").hidden = !hasTeam;
  find("no-team").hidden = hasTeam || Boolean(solo);
  find("member-form").hidden = Boolean(solo);

  find("solo-text").textContent = solo ? `You're playing solo with ${getAgentName(solo)}. The plan fits one person, nobody has to vote, and your other agents get no work here.`
    : hasTeam ? "This project is shared with a team. To play it alone, first leave the team in a terminal: allnighter team off"
    : "One person and one agent. The plan gets smaller, nobody has to vote, and only the agent that you choose works.";
  redraw("solo-buttons", [solo, hasTeam, plan.installed], () => (hasTeam ? [] : solo ? [makeButton("Stop playing solo", () => act("solo", { on: false }))]
    : plan.installed.map((agent) => makeButton(`Play solo with ${getAgentName(agent)}`, () => act("solo", { on: true, agent })))));
  redraw("learned", plan.lessons, () => (plan.lessons.length ? makeItems(plan.lessons) : [makeElement("li", "nobody", "Nothing yet. After this hackathon, write down what you would do differently.")]));
}

function showNotes() {
  redraw("notes", plan.notes, () => plan.notes.map((note) => {
    const item = makeElement("li", "", note.text);
    item.append(makeElement("span", "detail", `${note.person === "me" ? "You" : note.person}, ${formatTime(note.time, { weekday: "short", hour: "2-digit", minute: "2-digit" })}`));
    return item;
  }));
}

// ---------- Forms and buttons ----------

function connectStart(buttonId, resultId, makeData) {
  find(buttonId).addEventListener("click", async () => {
    find(buttonId).disabled = true;
    find(resultId).textContent = "";
    try {
      await sendToAllnighter("plan/start", makeData());
    } catch (error) {
      find(resultId).textContent = error.message;
    }
    refresh();
  });
}

connectForm("read-form", "plan/read", (fields) => ({ links: fields.links.value, pasted: fields.pasted.value, agent: getChosenAgent() }), "Reading it now.");
connectForm("about-form", "plan/about", (fields) => ({ text: fields.text.value }), "Saved. Now let an agent suggest ideas.");
connectForm("loop-form", "plan/start", (fields) => ({ what: "loop", hours: fields.hours.value, tokens: fields.tokens.value }), "Started.");
connectForm("task-form", "plan/task", (fields) => ({ title: fields.title.value, done_when: fields.done_when.value, kind: fields.kind.value, by_hand: fields.by_hand.checked }), "Added.");
connectForm("deadline-form", "plan/deadline", (fields) => ({ deadline: new Date(fields.deadline.value).toISOString() }), "Saved. Every agent works towards the new deadline.");
connectForm("note-form", "plan/note", (fields) => ({ text: fields.text.value }), "Saved.");
connectForm("learn-form", "plan/learn", (fields) => ({ text: fields.text.value }), "Saved. Your next hackathon starts with it.");
connectForm("member-form", "plan/member/add", (fields) => {
  const name = fields.name.value.trim();
  const isSure = !plan.has_team || confirm(`Invite ${name} on GitHub? They may then change this project's repository, and read the team's private one.`);
  return isSure && { name };
});
find("start-team").addEventListener("click", async () => {
  find("start-team").disabled = true;
  find("team-result").textContent = "Asking GitHub who is in your team.";
  try {
    const { said } = await sendToAllnighter("plan/team/look", {});
    find("team-result").textContent = "";
    if (confirm(`${said}\n\nDo you agree?`)) await sendToAllnighter("plan/start", { what: "team" });
  } catch (error) {
    find("team-result").textContent = error.message;
  }
  find("start-team").disabled = false;
  refresh();
});
connectStart("start-step", "start-result", () => ({ what: plan.step in WITHOUT_AGENT ? plan.step : "step", agent: getChosenAgent() }));
connectStart("start-scan", "scan-result", () => ({ what: "scan" }));
find("list-pasted").addEventListener("paste", (event) => {
  copiedLinks = keepLinks(event.clipboardData.getData("text/html"));
});
connectForm("list-form", "plan/start", (fields) => {
  const data = { what: "scan", link: fields.link.value, pasted: fields.pasted.value && (copiedLinks || fields.pasted.value) };
  copiedLinks = "";
  return data;
}, "Reading the list now.");
find("all-rivals").addEventListener("click", async () => {
  allRivals = await (await fetch("/api/rivals")).json();
  refresh();
});
find("free-step").addEventListener("click", () => {
  if (confirm("Has this agent stopped? Then others may do this step.")) act("free", { name: plan.step });
});
find("skip-step").addEventListener("click", () => {
  if (confirm(`Go on without this step: "${STEPS[plan.step][0]}"? The whole team goes on without it.`)) act("skip", { step: plan.step });
});
