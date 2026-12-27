// The pages "Plan", "Rivals" and "Proof and video". Every teammate sees the same plan here.

const PATH_NAMES = {
  read: "Read", research: "Research", idea: "Idea", plan: "Plan", build: "Build", check: "Check",
  rank: "Rank", evidence: "Evidence", video: "Video", submit: "Submit",
};
const STEPS = {
  read: ["Read the hackathon's page", "An agent saves how judges decide, the deadline and what you must hand in."],
  research: ["Find out what wins here", "An agent studies past winners and scans GitHub for rival projects."],
  idea: ["Choose what to build", "An agent suggests three ideas that fit the criteria, the time and the gaps between rivals."],
  council: ["Let the agents attack the ideas", "Every agent on this laptop judges the ideas once, in a fresh session, and says why each could lose."],
  choose: ["Choose what to build", "The ideas are below. Vote, talk about them, and choose one."],
  plan: ["Split the work", "An agent makes tasks that don't touch the same files, so all of you can work at once."],
  build: ["Build", "The agent takes the next free task, and starts with yours."],
  check: ["Check that everything works", "Builds the project, runs its tests, tries the demo and looks for leaked keys. This needs no AI."],
  fix: ["Fix what the check found", "An agent repairs these problems."],
  rank: ["Compare us with the rivals", "An agent scores every project with the hackathon's own criteria, without knowing which one is ours."],
  improve: ["Improve our weakest point", "An agent works on the gap that costs the most points."],
  evidence: ["Collect real proof", "This part needs you, because it often involves other people or a long run. It can go on while your agents work. Ideas for this project:"],
  video: ["Make the video", "An agent writes the story and designs a look for it. Python records the product and builds the file."],
  submit: ["Write the submission", "An agent prepares the README and every answer of the form. You submit it yourself."],
  final: ["Look at it as a judge would", "Opens the public repository and every link, and installs a fresh copy. This needs no AI."],
  done: ["Ready to submit", "Watch the video once more, copy the answers below, and submit it yourself. An hour early is best."],
  over: ["The deadline has passed", "Judges may still open your links, so keep the project online. Then get some sleep."],
};
const JOB_NAMES = {
  step: "An agent is doing this step", loop: "The agents are working alone", read: "Reading the hackathon", check: "Checking everything",
  rank: "Comparing us with the rivals", scan: "Looking for rivals", preview: "Making preview pictures", video: "Making the video",
  council: "The agents judge the ideas", final: "Looking at it as a judge would",
};
const WITHOUT_AGENT = { check: "Run the check", rank: "Compare us now", council: "Ask the council", final: "Look as a judge would" }; // Python starts these itself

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

// ---------- The night: from the start to the deadline ----------

function getPlace(time) {
  const { started, deadline_time: end } = plan.brief;
  return Math.min(1, Math.max(0, (time - started) / (end - started)));
}

function makeStar(id, time, isBright) {
  const star = makeElement("i", isBright ? "bright" : "");
  let height = 0; // the same star is always at the same height
  for (const letter of id) height = (height * 31 + letter.charCodeAt(0)) % 997;
  star.style.left = `${getPlace(time) * 100}%`;
  star.style.top = `${8 + (height / 997) * 50}%`;
  return star;
}

function showNight() {
  const brief = plan.brief;
  find("night").hidden = !brief;
  if (!brief) return;
  const now = Date.now() / 1000;
  const place = getPlace(now);
  find("night").style.setProperty("--now", place);
  find("night").style.setProperty("--freeze", getPlace(brief.freeze_time));
  find("time-left").textContent = now < brief.deadline_time ? `${describeDuration(brief.deadline_time - now)} left` : "Time is up";
  find("time-left").classList.toggle("before", place > 0.55);
  find("lamp").classList.toggle("lit", isAnyoneWorking());

  const short = { weekday: "short", hour: "2-digit", minute: "2-digit" };
  const long = { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" };
  find("mark-start").textContent = `Started ${formatTime(brief.started, long)}`;
  find("mark-freeze").textContent = brief.phase === "build" ? `New features stop ${formatTime(brief.freeze_time, short)}` : "New features stopped";
  find("mark-end").textContent = `Submit by ${formatTime(brief.deadline_time, long)}`;

  const done = plan.tasks.filter((task) => task.status === "done");
  const proven = plan.evidence.filter((item) => item.verified);
  redraw("stars", [done, proven], () => [
    ...done.map((task) => makeStar(task.id, task.changed, false)),
    ...proven.map((item) => makeStar(item.id, item.time, true)),
  ]);
  find("star-text").textContent = done.length + proven.length
    ? `${done.length} finished ${done.length === 1 ? "task" : "tasks"} and ${proven.length} verified ${proven.length === 1 ? "proof" : "proofs"} shine above. The lamp is lit while an agent works.`
    : "Each finished task becomes a star. The lamp is lit while an agent works.";
}

function isAnyoneWorking() {
  return Boolean(plan.holder || plan.tasks.some((task) => task.holder) || isJobRunning());
}

function showPath() {
  const current = plan.path.indexOf(plan.part);
  redraw("path", plan.part, () => plan.path.map((name, index) => {
    const isDone = current === -1 || index < current;
    const item = makeElement("li", isDone ? "done" : "", PATH_NAMES[name]);
    if (index === current) item.setAttribute("aria-current", "step");
    if (isDone) item.append(makeElement("span", "for-readers", " (done)"));
    return item;
  }));
}

// ---------- What is next ----------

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
  const list = { evidence: plan.idea?.evidence, fix: plan.check?.problems, improve: plan.ranking?.missing.map((name) => `Strong rivals have this and we don't: ${name}`) }[step] || [];
  redraw("now-list", list, () => makeItems(list));

  const canStart = !["choose", "evidence", "done", "over"].includes(step) && !(step === "read" && !plan.has_sources);
  const isBusy = isJobRunning() || Boolean(plan.holder);
  find("read-form").hidden = step !== "read";
  find("read-button").disabled = isBusy || !getChosenAgent();
  find("about-form").hidden = step !== "idea";
  const known = Object.entries(plan.about).map(([person, text]) => `${person === "me" ? "You" : person}: ${text}`);
  if (step === "idea") redraw("now-list", known, () => makeItems(known));
  find("start").hidden = !canStart && step !== "evidence";
  find("start-step").hidden = !canStart;
  find("free-step").hidden = !plan.holder || isJobRunning();
  find("skip-step").hidden = !plan.can_skip || isBusy;
  find("agent-choice").hidden = step in WITHOUT_AGENT || (!canStart && step !== "read");
  find("start-step").textContent = WITHOUT_AGENT[step] || "Do this step";
  find("start-step").disabled = isBusy || !getChosenAgent();
  find("alone").hidden = (!canStart && step !== "evidence") || step === "read";
  showAgentChoice();
  find("waiting-block").hidden = plan.waiting.length === 0;
  redraw("waiting", plan.waiting, () => makeItems(plan.waiting));
}

// Everybody sees the answers, so any of you can submit them.
function showSubmission() {
  const { submission, video, pictures } = plan;
  find("submission-block").hidden = !submission?.text;
  if (!submission?.text) return;
  if (find("submission").textContent !== submission.text) find("submission").textContent = submission.text;
  find("submission-video").textContent = !video ? "There is no video yet."
    : pictures.video ? "The video is on this laptop: .allnighter/video/final.mp4" : `The video is on ${video.person}'s laptop.`;
}

// ---------- Ideas ----------

function makeIdea(idea) {
  const item = makeElement("article", "idea");
  const voters = Object.entries(plan.votes).filter(([, name]) => name === idea.name).map(([person]) => person);
  const facts = makeElement("dl");
  const add = (name, text) => text && facts.append(makeElement("dt", "", name), makeElement("dd", "", text));
  add("For", idea.user);
  add("How it helps", idea.main_path);
  add("What rivals can't do", idea.different);
  add("Proof we can get", idea.evidence.join("; "));
  add("Time to a working version", idea.hours && `${idea.hours} hours`);
  add("Biggest risk", idea.risk);
  const council = plan.council[idea.name];
  add("The council's score", council && `${council.total} of 100, an estimate`);
  const join = (word) => [...new Set((council?.said || []).map((said) => said[word]).filter(Boolean))].join("; ");
  add("Why it could lose", join("loses"));
  add("Exists already", join("exists"));
  add("Test this first", join("test_first"));
  const buttons = makeElement("div", "inline");
  buttons.append(
    makeButton(voters.includes(plan.me) ? "Your vote" : "Vote", () => act("vote", { name: idea.name })),
    makeButton("Build this one", () => {
      if (confirm(`Build "${idea.name}"? The agents will plan the work for it next.`)) act("choose", { name: idea.name });
    }),
  );
  buttons.firstChild.setAttribute("aria-pressed", voters.includes(plan.me));
  item.append(
    makeElement("h3", "", idea.name), makeElement("p", "", idea.one_line), facts,
    makeElement("p", "voters", voters.length ? `Votes: ${voters.map((name) => (name === "me" ? "you" : name)).join(", ")}` : "No votes yet"), buttons,
  );
  return item;
}

function showIdeas() {
  find("ideas-block").hidden = Boolean(plan.idea) || plan.ideas.length === 0;
  redraw("ideas", [plan.ideas, plan.votes, plan.council], () => plan.ideas.map(makeIdea));
}

// ---------- Tasks ----------

async function act(path, data) {
  try {
    await sendToAllnighter(`plan/${path}`, data);
  } catch (error) {
    alert(error.message);
  }
  document.activeElement.blur();
  await refresh();
}

function makeMenu(label, options, value, onChange) {
  const menu = makeElement("select");
  menu.setAttribute("aria-label", label);
  menu.append(...options.map(([id, text]) => makeOption(id, text, id === (value || ""))));
  menu.addEventListener("change", () => onChange(menu.value));
  return menu;
}

function makeTask(task) {
  const item = makeElement("li", task.status);
  const about = makeElement("div", "about");
  about.append(makeElement("b", "", task.title));
  if (task.status === "done") {
    about.append(makeElement("span", "detail", task.result || "Done"));
    item.append(about, makeButton("Open again", () => act("task/change", { id: task.id, status: "open" })));
    return item;
  }
  about.append(makeElement("span", "detail", `Done when: ${task.done_when}`));
  if (task.holder) about.append(makeElement("span", "holder", `${describeHolder(task.holder)} is on it`));
  if (task.by_hand && task.notes) about.append(makeElement("span", "detail", task.notes));
  const change = (name) => (value) => act("task/change", { id: task.id, [name]: value });
  const people = [...new Set([...plan.people.map((person) => person.name), task.person].filter(Boolean))];
  const controls = makeElement("div", "inline");
  controls.append(
    makeMenu(`Who does "${task.title}"`, [["", "Anyone"], ...people.map((name) => [name, name])], task.person, change("person")),
    makeMenu(`Which agent does "${task.title}"`, [["", "Any agent"], ...plan.agents.map((agent) => [agent.id, agent.name])], task.agent, change("agent")),
    makeButton("Done", () => act("task/change", { id: task.id, status: "done", result: `Marked as done by ${plan.me}` })),
    ...(task.by_hand ? [makeButton("Give it to the agents", () => act("task/change", { id: task.id, by_hand: false }))] : []),
    ...(task.holder ? [makeButton("Free this task", () => { if (confirm("Has this agent stopped? Then others may take the task.")) act("free", { name: task.id }); })] : []),
    makeButton("Drop", () => { if (confirm(`Drop the task "${task.title}"?`)) act("task/change", { id: task.id, status: "dropped" }); }),
  );
  item.append(about, controls);
  return item;
}

function showPlanTasks() {
  const { tasks } = plan;
  find("tasks-block").hidden = !plan.idea;
  const groups = [
    ["Being done now", tasks.filter((task) => task.holder)],
    ["Only a person can do these", tasks.filter((task) => task.status === "open" && !task.holder && task.by_hand)],
    ["Free to take", tasks.filter((task) => task.status === "open" && !task.holder && !task.by_hand)],
    ["Done", tasks.filter((task) => task.status === "done")],
  ].filter(([, group]) => group.length);
  redraw("task-list", [groups, plan.people.map((person) => person.name)], () => groups.flatMap(([title, group]) => {
    const list = makeElement("ul", "tasks");
    list.append(...group.map(makeTask));
    return [makeElement("h3", "", `${title} (${group.length})`), list];
  }));
}

// ---------- Team, decisions and rules ----------

function showPeople() {
  redraw("people", [plan.people, Math.floor(Date.now() / 60000)], () => plan.people.map((person) => {
    const item = makeElement("li");
    const agents = person.agents.map((agent) => getAgentName(agent)).join(", ") || "No agent yet";
    const used = Object.values(person.tokens).reduce((sum, tokens) => sum + tokens, 0);
    item.append(
      makeElement("b", "", person.name === "me" ? "You" : person.name === plan.me ? `${person.name} (you)` : person.name), makeElement("span", "detail", agents),
      makeElement("span", "detail", used ? `${used.toLocaleString()} new tokens used` : "No tokens used by the loop yet"),
    );
    return item;
  }));
  find("no-team").hidden = plan.has_team;
}

function showNotes() {
  redraw("notes", plan.notes, () => plan.notes.map((note) => {
    const item = makeElement("li", "", note.text);
    item.append(makeElement("span", "detail", `${note.person === "me" ? "You" : note.person}, ${formatTime(note.time, { weekday: "short", hour: "2-digit", minute: "2-digit" })}`));
    return item;
  }));
}

function showRules() {
  const { brief } = plan;
  find("rules-block").hidden = !brief;
  if (!brief) return;
  const missing = brief.unconfirmed || [];
  find("unconfirmed").hidden = missing.length === 0;
  find("unconfirmed").textContent = `Check these yourself, because no saved page confirms them: ${missing.join("; ")}`;
  redraw("criteria", brief.criteria, () => brief.criteria.map((item) => {
    const row = makeElement("li");
    row.append(makeElement("b", "", item.name), makeElement("span", "weight", `Weight ${item.weight}`));
    if (item.means) row.append(makeElement("span", "detail", item.means));
    return row;
  }));
  const met = plan.submission?.must || {};
  redraw("must", [brief.must, met], () => makeItems(brief.must.map((item) => (met[item] ? `${item}: ${met[item]}` : item))));
}

// ---------- Rivals ----------

const SVG = "http://www.w3.org/2000/svg";

function makeShape(tag, attributes, text) {
  const shape = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) shape.setAttribute(name, value);
  if (text) shape.textContent = text;
  return shape;
}

// One line: our score from 0 to 100. Move along it, or use the arrow keys, to read each comparison.
function makeChart(history, width) {
  const [height, left, right, top, bottom] = [220, 36, 44, 16, 28];
  const x = (index) => left + (history.length === 1 ? 0.5 : index / (history.length - 1)) * (width - left - right);
  const y = (total) => top + (1 - total / 100) * (height - top - bottom);
  const last = history.at(-1);
  const svg = makeShape("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", tabindex: 0, "aria-label": `Our score over ${history.length} comparisons, now ${last.total} of 100 points` });
  for (const total of [0, 50, 100]) {
    svg.append(makeShape("line", { class: "grid", x1: left, x2: width - right, y1: y(total), y2: y(total) }), makeShape("text", { class: "tick", x: left - 8, y: y(total) + 4, "text-anchor": "end" }, String(total)));
  }
  svg.append(
    makeShape("text", { class: "tick", x: x(0), y: height - 6, "text-anchor": history.length === 1 ? "middle" : "start" }, formatTime(history[0].time, { weekday: "short", hour: "2-digit", minute: "2-digit" })),
    makeShape("polyline", { class: "line", points: history.map((entry, index) => `${x(index)},${y(entry.total)}`).join(" ") }),
    makeShape("circle", { class: "dot", cx: x(history.length - 1), cy: y(last.total), r: 5 }),
    makeShape("text", { class: "value", x: x(history.length - 1) + 12, y: y(last.total) + 5 }, String(last.total)),
  );
  if (history.length > 1) svg.append(makeShape("text", { class: "tick", x: x(history.length - 1), y: height - 6, "text-anchor": "end" }, formatTime(last.time, { weekday: "short", hour: "2-digit", minute: "2-digit" })));

  const cross = makeShape("line", { class: "cross", y1: top, y2: height - bottom });
  const tip = makeElement("p", "tip");
  tip.setAttribute("role", "status");
  let chosen = history.length - 1;
  const show = (index) => {
    chosen = Math.min(history.length - 1, Math.max(0, index));
    const entry = history[chosen];
    cross.setAttribute("x1", x(chosen));
    cross.setAttribute("x2", x(chosen));
    svg.append(cross);
    tip.replaceChildren(makeElement("b", "", `${entry.total} points`), ` Place ${entry.rank}, ${formatTime(entry.time, { weekday: "short", hour: "2-digit", minute: "2-digit" })}`);
  };
  const hide = () => { cross.remove(); tip.textContent = ""; };
  svg.addEventListener("pointermove", (event) => {
    const box = svg.getBoundingClientRect();
    const place = ((event.clientX - box.left) / box.width) * width;
    show(Math.round(((place - left) / (width - left - right)) * (history.length - 1)));
  });
  svg.addEventListener("pointerleave", hide);
  svg.addEventListener("focus", () => show(chosen));
  svg.addEventListener("blur", hide);
  svg.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (step) { event.preventDefault(); show(chosen + step); }
  });
  return [svg, tip];
}

function makeCells(cells) {
  const row = makeElement("tr");
  row.append(...cells.map(([text, className]) => makeElement("td", className, String(text))));
  return row;
}

function showRivals() {
  const { ranking, rivals, brief } = plan;
  find("rank-block").hidden = !ranking;
  find("start-rank").disabled = isJobRunning() || !rivals;
  find("start-scan").disabled = isJobRunning() || !brief;
  if (!ranking) {
    find("rank-title").textContent = rivals ? `${rivals} rivals found, not compared yet` : "No rivals found yet";
    find("rank-text").textContent = brief ? "Comparing needs a README of our project, because that's what judges read first." : "First read the hackathon's page on the Plan page.";
    return;
  }
  find("rank-title").textContent = `Place ${ranking.rank} of ${ranking.of}`;
  const old = ranking.is_old ? " The code changed since then." : "";
  const next = ranking.reached ? " We reached our target." : ranking.stuck ? " The last rounds didn't help, so real proof matters more now." : "";
  find("rank-text").textContent = `${ranking.total} of 100 points. This is an AI's estimate from READMEs and file lists, not the jury's.${old}${next}`;
  const width = Math.min(860, find("chart").clientWidth); // 0 while another page is shown
  if (width) redraw("chart", [plan.history, width], () => makeChart(plan.history, width));
  redraw("gaps", ranking.gaps, () => ranking.gaps.map((gap) => makeCells([[gap.criterion], [gap.weight, "number"], [gap.ours.toFixed(1), "number"], [gap.best.toFixed(1), "number"]])));
  const weak = [...new Set(ranking.judges_said.filter(Boolean)), ...ranking.missing.map((name) => `Strong rivals have this and we don't: ${name}`)];
  redraw("weak", weak, () => makeItems(weak.length ? weak : ["The judge found nothing specific."]));
  redraw("rivals", ranking.table, () => ranking.table.map((entry, index) => {
    const isUs = entry.name === "us";
    const row = makeCells([[index + 1, "number"], [""], [entry.total, "number"], [entry.best || ""]]);
    if (isUs) row.className = "us";
    if (isUs) row.children[1].append(makeElement("b", "", "Our project"));
    else {
      const link = makeElement("a", "", entry.name);
      Object.assign(link, { href: `https://github.com/${entry.name}`, target: "_blank", rel: "noopener noreferrer" });
      row.children[1].append(link);
    }
    return row;
  }));
}

// ---------- Proof and video ----------

function makeChecked(status, statusText, title, detail) {
  const item = makeElement("li");
  item.append(makeElement("span", `status ${status}`, statusText), makeElement("b", "", title));
  if (detail) item.append(makeElement("span", "detail", detail));
  return item;
}

function makePicture(name, alt) {
  const image = makeElement("img");
  Object.assign(image, { src: `/api/file/${name}?${plan.pictures[name]}`, alt, loading: "lazy" });
  return image;
}

function showProofPage() {
  const { evidence, check, video, pictures, idea } = plan;
  redraw("evidence", evidence, () => (evidence.length
    ? evidence.map((item) => {
      const [status, text] = item.verified ? ["Proven", "Verified"] : item.running ? ["Outdated", "Running"] : item.attached ? ["Outdated", "Attached"] : ["Failed", "Not verified"];
      const row = makeChecked(status, text, item.claim, `${item.how}. ${item.proof}`);
      if (item.attached && !item.verified) row.append(makeButton("I read it, and it shows this", () => act("evidence/confirm", { id: item.id })));
      return row;
    })
    : [makeElement("li", "detail", "Nothing yet. One strong proof beats ten claims.")]));
  find("wanted-block").hidden = !idea;
  redraw("wanted", idea?.evidence || [], () => makeItems(idea?.evidence || []));

  find("start-check").disabled = isJobRunning();
  find("check-text").textContent = !check ? "Not checked yet." : check.is_old ? "The code changed since the last check." : check.problems.length ? "" : "Everything passed on the current code.";
  const { final } = plan;
  find("start-final").disabled = isJobRunning();
  find("final-text").textContent = !final ? "Not done yet. It opens your public repository and every link, and installs a fresh copy."
    : final.is_old ? "The code changed since the last look." : final.problems.length ? "" : "A stranger can open, install and test everything.";
  redraw("final-list", final, () => (final?.problems || []).map((text) => makeChecked("Failed", "Problem", text)));
  redraw("check-list", check, () => (check ? [
    ...check.problems.map((text) => makeChecked("Failed", "Problem", text)),
    ...(check.person || []).map((text) => makeChecked("Outdated", "For you", text)),
    ...check.passed.map((text) => makeChecked("Proven", "Passed", text)),
    ...check.skipped.map((text) => makeElement("li", "detail", `Skipped: ${text}`)),
  ] : []));
  redraw("shots", [pictures.desktop, pictures.phone], () => [
    ...(pictures.desktop ? [makePicture("desktop", "Our project on a computer")] : []),
    ...(pictures.phone ? [makePicture("phone", "Our project on a phone")] : []),
  ]);

  find("start-preview").disabled = find("start-video").disabled = isJobRunning();
  find("video").hidden = !pictures.video;
  const address = pictures.video ? `/api/file/video?${pictures.video}` : "";
  if (address && find("video").getAttribute("src") !== address) find("video").src = address;
  find("video-text").textContent = pictures.video ? [`${video?.seconds} seconds.`, video?.music && `Music: ${video.music}.`].filter(Boolean).join(" ")
    : video ? `The video is on ${video.person}'s laptop. Ask them for the file.` : "An agent writes the story first. That's the step Video on the Plan page.";
  find("overview-link").hidden = !pictures.overview;
  if (pictures.overview) find("overview").src = `/api/file/overview?${pictures.overview}`;
}

function showRoles() {
  const own = plan.roles.filter((role) => !["builder", "reviewer"].includes(role.name));
  redraw("roles", own, () => own.map((role) => {
    const row = makeElement("li");
    row.append(
      makeElement("b", "", role.name), makeElement("span", "detail", role.can_edit ? role.text : `${role.text} It can't edit files.`),
      makeButton("Remove", () => { if (confirm(`Remove the role "${role.name}" for the whole team?`)) act("role/remove", { name: role.name }); }),
    );
    return row;
  }));
}

// ---------- Long work ----------

function isJobRunning() {
  return Boolean(plan.job && !plan.job.ended);
}

function showJob() {
  const { job } = plan;
  find("job").hidden = !job;
  if (!job) return;
  const ends = { finished: "Finished", stopped: "Stopped", failed: "It didn't work" };
  const time = describeDuration((job.ended || Date.now() / 1000) - job.started);
  find("job").className = `job ${job.ended ? job.result : "running"}`;
  find("job-title").textContent = job.ended ? `${ends[job.result]} after ${time}` : `${JOB_NAMES[job.name]}, ${time}`;
  find("job-last").textContent = job.lines.findLast((line) => line.trim()) || "";
  find("job-stop").hidden = Boolean(job.ended);
  const text = job.lines.join("\n");
  const log = find("job-log");
  if (log.textContent === text) return;
  const isAtEnd = log.scrollTop + log.clientHeight >= log.scrollHeight - 20;
  log.textContent = text;
  if (isAtEnd) log.scrollTop = log.scrollHeight;
}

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

// ---------- Everything together ----------

function showPlan(newPlan) {
  plan = newPlan;
  document.title = `${plan.name} - Allnighter`;
  find("project-name").textContent = plan.name;
  find("hack-name").textContent = plan.brief ? plan.brief.name : "Which hackathon is it?";
  find("hack-idea").textContent = plan.idea ? `${plan.idea.name}: ${plan.idea.one_line}` : plan.brief ? "No idea chosen yet." : "Paste its link. From there, this page always shows what's next.";
  showJob();
  showNight();
  showPath();
  showNow();
  showSubmission();
  showIdeas();
  showPlanTasks();
  showPeople();
  showNotes();
  showRules();
  showRivals();
  showProofPage();
  showRoles();
}

connectForm("read-form", "plan/read", (fields) => ({ links: fields.links.value, pasted: fields.pasted.value, agent: getChosenAgent() }), "Reading it now.");
connectForm("about-form", "plan/about", (fields) => ({ text: fields.text.value }), "Saved. Now let an agent suggest ideas.");
connectForm("loop-form", "plan/start", (fields) => ({ what: "loop", hours: fields.hours.value, tokens: fields.tokens.value }), "Started.");
connectForm("task-form", "plan/task", (fields) => ({ title: fields.title.value, done_when: fields.done_when.value, kind: fields.kind.value, by_hand: fields.by_hand.checked }), "Added.");
connectForm("deadline-form", "plan/deadline", (fields) => ({ deadline: new Date(fields.deadline.value).toISOString() }), "Saved. Every agent works towards the new deadline.");
connectForm("note-form", "plan/note", (fields) => ({ text: fields.text.value }), "Saved.");
connectForm("evidence-form", "plan/evidence", (fields) => ({ claim: fields.claim.value, proof: fields.proof.value }), "Checked and saved. See the result above.");
connectForm("role-form", "plan/role", (fields) => ({ name: fields.name.value, text: fields.text.value, can_edit: fields.can_edit.checked }), "Saved. Now give it to an agent above.");
connectStart("start-step", "start-result", () => ({ what: plan.step in WITHOUT_AGENT ? plan.step : "step", agent: getChosenAgent() }));
connectStart("start-rank", "rank-result", () => ({ what: "rank" }));
connectStart("start-scan", "rank-result", () => ({ what: "scan" }));
connectStart("start-check", "check-result", () => ({ what: "check" }));
connectStart("start-final", "check-result", () => ({ what: "final" }));
connectStart("start-preview", "video-result", () => ({ what: "preview" }));
connectStart("start-video", "video-result", () => ({ what: "video" }));
find("job-stop").addEventListener("click", () => act("stop", {}));
find("free-step").addEventListener("click", () => {
  const name = plan.holder && plan.step;
  if (confirm("Has this agent stopped? Then others may do this step.")) act("free", { name });
});
find("skip-step").addEventListener("click", () => {
  if (confirm(`Go on without the step "${PATH_NAMES[plan.part]}"? The whole team goes on without it.`)) act("skip", { step: plan.step });
});
find("copy-submission").addEventListener("click", async () => {
  await navigator.clipboard.writeText(plan.submission.text);
  find("copy-result").textContent = "Copied.";
});
