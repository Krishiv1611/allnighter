// Autopilot: its switch at the top of every page, the card with the next step or with what runs now, its settings, and the first steps of a new project.

const PILOT_STATES = { // the word beside the switch, its colour, and what the card says about it
  off: ["Off", "", "Autopilot is off"], working: ["Working", "working", "Autopilot is working"], ending: ["Finishing", "Outdated", "Autopilot stops after this step"],
  waiting: ["Waiting", "invited", "Autopilot waits"], paused: ["Paused", "Outdated", "Autopilot takes a break"], limit: ["Daily limit", "Outdated", "Autopilot has used today's limit"],
};
const SCOPE_TEXTS = {
  mine: "Only tasks with your name, and a check that they work. Best if you share the work with a team.",
  plan: "Every step until the entry is ready: rules, idea, tasks, tests, video, answers.",
  win: "The same, and then it compares you with the rivals and improves until you lead.",
};

function getPilotState() {
  const { on, state } = plan.autopilot;
  if (on && isJobRunning() && plan.job.name === "autopilot") return "working"; // also in the seconds before the app has looked
  return !on ? (isJobRunning() && plan.job.name === "autopilot" ? "ending" : "off") : PILOT_STATES[state] ? state : "waiting";
}

// What our own agent does in the plan right now, or nothing.
function findOwnWork() {
  return plan.people.find((person) => person.name === plan.me)?.work.find((work) => work.step && !work.beside);
}

// ---------- The card while something runs ----------

// What the person has when it's done. They shouldn't need to read a file to know it.
function describeGoal({ step, title }) {
  return step === "build" ? plan.tasks.find((task) => task.title === title && task.status === "open")?.done_when || "" : GOALS[step] || "";
}

function describeRunning(name) {
  const { job } = plan, isPilot = job.name === "autopilot", work = findOwnWork(), since = (time) => describeDuration(Date.now() / 1000 - time);
  if (isPilot) return {
    label: [name, getPilotState() === "ending" ? "warn" : "good", "turning"], lines: [], title: work ? nameWork(work) : "Choosing the next step",
    text: work ? `${getAgentName(work.agent)}, for ${since(work.since)}` : "It looks at the plan. This takes a moment.", goal: work && describeGoal(work),
  };
  const title = job.step === "read" ? JOB_NAMES.read : STEPS[job.step]?.[0] || JOB_NAMES[job.name] || "Work in progress"; // the title of "read" is a question
  return { label: ["Working", "good", "turning"], lines: [], title, text: `For ${since(job.started)}. You can stop it at the bottom of this page.${plan.autopilot.on ? " Autopilot goes on after it." : ""}` };
}

function makeDoing(text, icon, tone = "") {
  const row = makeElement("li", tone);
  row.append(icon === "turning" ? makeElement("span", "turning") : makeIcon(icon), makeElement("span", "", text));
  return row;
}

const SHOWN_TODO = 7;

// What the agent wants to do in this step, with ticks: around the point where it is now.
function listTodo(doing) {
  const { todo } = plan, now = todo.findIndex(({ state }) => state !== "completed"), first = Math.max(0, Math.min((now < 0 ? todo.length : now) - 2, todo.length - SHOWN_TODO));
  const looks = { completed: ["done", "did"], in_progress: ["turning", "now-doing"], pending: ["todo", ""] };
  return todo.slice(first, first + SHOWN_TODO).map(({ text, state }) => [state === "in_progress" && doing ? `${text}: ${doing}` : text, ...looks[state]]);
}

const TEST_WORDS = { passed: ["done", "did", "Passed"], failed: ["warn", "tone-warn", "Failed. Your agents repair it next"], lost: ["warn", "", "Was cut off. The next agent hears it"] };

// Long tests that run while the agents build.
function showTests() {
  const tests = getPage() === "tonight" ? plan.tests : [], lasts = (test) => describeDuration(Date.now() / 1000 - test.since);
  find("background").hidden = !tests.length;
  redraw("background-list", tests.map((test) => [test, test.state === "running" && lasts(test)]), () => tests.map((test) => {
    const [icon, tone, words] = TEST_WORDS[test.state] || ["turning", "", `For ${lasts(test)}`], row = makeDoing(test.what, icon, tone);
    row.lastChild.append(makeElement("span", "detail", words));
    if (test.state === "running") row.append(Object.assign(makeButton("Stop", () => act("later/stop", { id: test.id }), "quiet push"), { ariaLabel: `Stop the test: ${test.what}` }));
    return row;
  }));
}

// Its last doings with ticks, what it does now, and which tasks come next.
function showProgress() {
  const { autopilot: pilot, tasks, queue, me } = plan, doings = isJobRunning() ? pilot.doings.slice(-4) : [];
  const isHere = isJobRunning() && plan.job.name === "autopilot" && getPage() === "tonight", now = findOwnWork()?.title;
  const next = !isHere || !pilot.on ? [] : queue.map((id) => tasks.find((task) => task.id === id)).filter((task) => task && !task.holder && task.title !== now && (pilot.scope !== "mine" || task.person === me)).slice(0, 3).map((task) => task.title);
  const todo = isJobRunning() ? listTodo(doings.at(-1)) : []; // its own list says more than its last commands
  redraw("pilot-doings", [doings, todo], () => todo.length ? todo.map((row) => makeDoing(...row)) : doings.map((text, index) => (index === doings.length - 1 ? makeDoing(text, "turning", "now-doing") : makeDoing(text, "done", "did"))));
  showTests();
  find("pilot-coming").hidden = !next.length;
  redraw("pilot-next", next, () => next.map((title) => makeDoing(title, "todo")));
  const share = Math.min(1, pilot.today / pilot.tokens);
  find("pilot-tokens-today").hidden = !(pilot.on && getPage() === "tonight" && (isHere || getPilotState() === "limit"));
  find("pilot-used").textContent = `${formatNumber(pilot.today)} of ${formatNumber(pilot.tokens)} new tokens today`;
  find("pilot-bar").style.width = `${share * 100}%`;
  find("pilot-bar").classList.toggle("full", share >= 1);
}

// ---------- The buttons of the card ----------

const startAgain = () => savePilot({ on: true, scope: plan.autopilot.scope, tokens: plan.autopilot.tokens, decides: plan.autopilot.decides });
const PILOT_ACTS = { // the one button for each state. While it works or waits, nobody has to press anything
  off: ["Start Autopilot", () => startPilot()], paused: ["Try it now", startAgain], limit: ["Change the limit", () => openPilotSettings("pilot-tokens")], ending: ["Keep it going", startAgain],
};

// Can an agent do this step, without a person who gives a link, chooses or submits?
function canStartStep() {
  return Boolean(getChosenAgent()) && !isJobRunning() && !needsLink() && !["choose", "done", "over", "early"].includes(plan.step);
}

// The card with the next step stands on Now, and on the page of this step.
function isCardShown() {
  return ["tonight", getStage(plan.part)?.page].includes(getPage());
}

// On the page Tasks, Autopilot does the tasks with your name, if there are any.
function getPilotAct() {
  const state = getPilotState();
  if (state !== "off" || getPage() !== "build") return PILOT_ACTS[state] || [];
  const isMine = listFreeTasks().some((task) => task.person === plan.me);
  return [`Start Autopilot on ${isMine ? "my" : "the"} tasks`, () => startPilot(isMine ? "mine" : "plan")];
}

function showActs() {
  const state = getPilotState(), isWorking = isJobRunning() && plan.job.name === "autopilot", [name] = getPilotAct();
  const toggle = find("pilot-toggle");
  toggle.hidden = !name || (state === "off" && !canStartStep());
  toggle.textContent = name || "";
  toggle.className = state === "ending" ? "" : "main large";
  find("pilot-watch").hidden = !isWorking;
  find("pilot-finish").hidden = state !== "working" || !isWorking;
  find("now-hint").textContent = state === "waiting" && !isJobRunning() ? plan.autopilot.text : "";
  find("now-more").hidden = needsLink() || !listActs().length;
}

// Only this step, and then it stops.
async function doStep(queueNext = false) {
  const { step } = plan;
  await startFrom(find("now-more"), find("start-result"), () => ({ what: !queueNext && step in WITHOUT_AGENT ? step : "step", agent: getChosenAgent() }));
  find("now-more").disabled = false;
}

async function skipStep() {
  const { step } = plan;
  if (await act("skip", { step })) showToast(`Skipped for the whole team: ${STEPS[step][0]}.`, () => act("skip", { step, undo: true }));
}

async function takeOver() {
  const { step, holder } = plan; // the page goes on while the person reads the question
  if (await askPerson(`Has ${describeHolder(holder).replace("Your", "your")} stopped?`, "Take over this step", "Then the step is free again, and you can start it here.")) act("free", { name: step, holder });
}

async function stopNow() {
  if (await askPerson("Stop the agent in the middle of its step?", "Stop it now", "Finished tasks stay. What it is doing right now can be lost.")) await savePilot({ on: false, finish: false });
}

// Everything else that a person can do about this step.
function listActs() {
  const { step, skipped, brief, autopilot: pilot, can_skip: canSkip, holder } = plan, agent = getChosenAgent() && getAgentName(getChosenAgent());
  const canStart = canStartStep() && !holder, needsOne = !(step in WITHOUT_AGENT), isFree = !isJobRunning() && !holder;
  const leftOut = skipped.filter((name) => name !== "video" || brief?.video_seconds !== 0); // a hackathon without a video needs none
  const stage = getStage(plan.part);
  const about = [
    getPilotState() === "working" && { name: "Stop now", detail: "In the middle of the step", icon: "stop", work: stopNow },
    isJobRunning() && !pilot.on && agent && !holder && !needsLink() && !["choose", "done", "over", "early"].includes(step) &&
      { name: "Queue the next step", detail: "Run one step when this laptop is free", icon: "play", work: () => doStep(true) },
    canStart && { name: "Only this step", detail: needsOne ? `${agent} does it, then stops` : "Then it stops", icon: "play", work: () => doStep() },
    canStart && needsOne && { name: "Work on it together in a terminal", detail: `${agent} asks you first, and you can type anything`, icon: "terminal", work: () => openAgent({ agent: getChosenAgent(), together: true }) },
    canStart && ["adopt", "explore", "idea"].includes(step) && { name: "Tell the agents what you know", detail: "And who could try the project", icon: "edit", work: () => openForm("about-dialog") },
    !needsLink() && step === "read" && !isJobRunning() && agent && { name: "Use another link", icon: "link", work: () => { wantsLink = true; showNow(); find("links").focus(); } },
    needsOne && canStart && plan.agents.filter((one) => one.here).length > 1 && { name: "Choose the agent", detail: `Now: ${agent}`, icon: "agents", work: () => openForm("agent-dialog") },
    holder && !isJobRunning() && { name: "Take over this step", detail: "If its agent has stopped", icon: "refresh", work: takeOver },
    canSkip && isFree && { name: "Skip this step", detail: "For the whole team", icon: "right", work: skipStep },
    ...leftOut.map((name) => ({ name: `Do it after all: ${STEPS[name][0].toLowerCase()}`, icon: "undo", work: () => act("skip", { step: name, undo: true }) })),
    stage && getPage() !== stage.page && { name: `Open ${stage.name}`, icon: "expand", href: `#/${stage.page}` },
  ].filter(Boolean);
  const canPilot = !pilot.on && agent && find("pilot-toggle").hidden && !needsLink();
  return [...about, ...(about.length && agent ? [null] : []), ...(canPilot ? [{ name: "Start Autopilot", detail: "It goes on as soon as it can", icon: "spark", work: () => startPilot() }] : []),
    ...(pilot.on && getPilotState() !== "working" ? [{ name: "Turn off Autopilot", icon: "stop", work: turnPilotOff }] : []), ...(agent ? [{ name: "Autopilot settings", icon: "settings", work: () => openPilotSettings() }] : [])];
}

// ---------- The switch and the settings ----------

function showPilot() {
  showProgress();
  showPilotForm();
}

function describeLimits(scope) {
  const { autopilot: pilot, pace } = plan;
  const { name } = pilot.scopes.find(({ id }) => id === scope), care = pace.choices.find(({ id }) => id === pace.chosen).name.toLowerCase();
  return `It does: ${name.replace(/^./, (letter) => letter.toLowerCase())}. At most ${formatNumber(pilot.tokens)} new tokens a day, ${care} pace.`;
}

function showPilotForm() {
  const { autopilot: pilot, pace, tasks, me } = plan;
  find("pilot-save").textContent = pilot.on ? "Save" : "Save and start Autopilot";
  find("pilot-save").disabled = !getChosenAgent();
  const mine = tasks.filter((task) => task.status === "open" && !task.by_hand && task.person === me).length;
  redraw("pilot-scopes", [pilot.scopes, pilot.scope, mine], () => [makeElement("legend", "", "What should it do?"), ...pilot.scopes.map(({ id, name }) => makeOptionBox("scope", id, id === "mine" && mine ? `${name} (${mine} open)` : name, SCOPE_TEXTS[id], id === pilot.scope))]);
  redraw("pilot-paces", pace, () => [makeElement("legend", "", "How thorough? This counts for the whole team"), ...pace.choices.map(({ id, name, text }) => makeOptionBox("pace", id, name, text, id === pace.chosen))]);
  const saved = JSON.stringify([pilot.tokens, pilot.decides]);
  if (isInUse(find("pilot-form")) || find("pilot-form").dataset.saved === saved) return;
  find("pilot-tokens").value = formatNumber(pilot.tokens);
  find("pilot-decides").checked = pilot.decides;
  find("pilot-form").dataset.saved = saved;
}

// A choice as a box with its name and one sentence.
function makeOptionBox(group, id, name, text, isChosen) {
  const label = makeElement("label", "option"), input = makeElement("input"), words = makeElement("span");
  Object.assign(input, { type: "radio", name: group, value: id, checked: isChosen, defaultChecked: isChosen });
  words.append(makeElement("b", "", name), makeElement("span", "detail", text));
  label.append(input, words);
  return label;
}

// Every page may call it. field: the id of what the person wants to change.
function openPilotSettings(field) {
  find("pilot-form").reset(); // what somebody chose and didn't save
  delete find("pilot-form").dataset.saved;
  showPilotForm();
  openForm("pilot-dialog");
  (find(field) || find("pilot-scopes").querySelector("input:checked")).focus();
}

async function savePilot(data) {
  const answer = await act("autopilot", data);
  if (answer?.said) showToast(answer.said);
  return Boolean(answer);
}

// The first time it says what it will do and how much it may use. After that, one press is enough.
async function startPilot(scope = plan.autopilot.scope) {
  const { tokens, decides, since } = plan.autopilot;
  const more = `${describeLimits(scope)} ${plan.pushes ? "Finished work goes to GitHub. " : ""}It never submits or posts anything. You can turn it off at any time.`;
  if (since || await askPerson("Start Autopilot?", "Start it", more)) await savePilot({ on: true, scope, tokens, decides });
}

// An agent in the middle of a step can lose up to an hour of work, so the person decides about that.
async function turnPilotOff() {
  if (getPilotState() !== "working") return savePilot({ on: false });
  const row = makeElement("label", "check"), box = makeElement("input");
  Object.assign(box, { type: "checkbox", checked: true });
  row.append(box, "Let the agent finish the step that it is doing");
  if (await openDialog("Turn Autopilot off?", "Finished work stays. You can turn it on again at any time.", "Turn it off", row)) await savePilot({ on: false, finish: box.checked });
}

find("pilot-toggle").addEventListener("click", () => getPilotAct()[1]());
find("pilot-finish").addEventListener("click", () => savePilot({ on: false, finish: true }));
find("now-hint").before(Object.assign(makeMore("More for this step", listActs), { id: "now-more" }));
find("pilot-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const { scope, pace, tokens, decides } = event.target.elements, button = find("pilot-save");
  const chosen = { on: true, scope: scope.value, tokens: readNumber(tokens), decides: decides.checked }; // before the page draws itself again
  button.disabled = true;
  if (pace.value !== plan.pace.chosen) await act("pace", { pace: pace.value });
  if (await savePilot(chosen)) find("pilot-dialog").close();
  button.disabled = false;
});

// ---------- The first steps ----------

function listSetup() {
  const { agents, has_team: hasTeam, solo, brief, autopilot } = plan;
  return { agent: agents.some((agent) => agent.here), rules: Boolean(brief), team: hasTeam || Boolean(solo), pilot: autopilot.since > 0 };
}

// They stand under the field for the link, until the rules are read. The question about the team has its two buttons in its row.
function showSetup() {
  const isDone = listSetup(), current = Object.keys(isDone).find((name) => !isDone[name]);
  find("setup").hidden = !isFirstUse();
  for (const row of find("setup-steps").children) {
    const name = row.dataset.step, state = isDone[name] ? "done" : name === current ? "current" : "";
    row.className = state;
    redraw(`setup-${name}`, state, () => [makeIcon({ done: "finished", current: "doing" }[state] || "todo"), makeElement("span", "for-readers", { done: "Done:", current: "Now:" }[state] || "Later:")], row.querySelector(".state"));
  }
}
