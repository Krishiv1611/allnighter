// The switch Autopilot: at the top of every page, and as a card on the page Overview. Below it, the first steps of a new project.

const PILOT_STATES = { // the word beside the switch, its colour, and the title of the card
  off: ["Off", "", "Autopilot is off"], working: ["Working", "working", "Autopilot is working"], ending: ["Finishing", "Outdated", "Autopilot finishes this step"],
  waiting: ["Waiting", "invited", "Autopilot is on, and waits"], paused: ["Paused", "Outdated", "Autopilot takes a break"], limit: ["Daily limit", "Outdated", "Autopilot has used today's limit"],
};
const SCOPE_TEXTS = {
  mine: "Only tasks with your name, and a check that they work. Best if you share the work with a team.",
  plan: "Every step until the entry is ready: rules, idea, tasks, tests, video, answers.",
  win: "The same, and then it compares you with the rivals and improves until you lead.",
};
let changesPilot = false; // the person opened its settings

function getPilotState() {
  const { on, state } = plan.autopilot;
  return !on ? (isJobRunning() && plan.job.name === "autopilot" ? "ending" : "off") : PILOT_STATES[state] ? state : "waiting";
}

// What our own agent does in the plan right now, or nothing.
function findOwnWork() {
  return plan.people.find((person) => person.name === plan.me)?.work.find((work) => work.step && !work.beside);
}

function describePilot(state) {
  const { autopilot: pilot } = plan, work = findOwnWork();
  if (state === "off") return "Turn it on, and your agents do one step after another without you. You can leave the laptop on and go: they continue after a restart, and stop only for what a person must decide.";
  if (state === "working" || state === "ending") return work ? `${describeWork(work)}, for ${describeDuration(Date.now() / 1000 - work.since)}` : "It chooses the next step.";
  return pilot.text || "It looks at the plan.";
}

function describeLimits(scope) {
  const { autopilot: pilot, pace } = plan;
  const { name } = pilot.scopes.find(({ id }) => id === scope), care = pace.choices.find(({ id }) => id === pace.chosen).name.toLowerCase();
  return `It does: ${name.replace(/^./, (letter) => letter.toLowerCase())}. At most ${formatNumber(pilot.tokens)} new tokens a day, ${care} pace.`;
}

function showPilot() {
  const { autopilot: pilot, tasks, queue, me, brief } = plan, state = getPilotState(), [word, style, title] = PILOT_STATES[state];
  find("pilot-switch").setAttribute("aria-checked", pilot.on);
  find("pilot-switch").disabled = !pilot.on && !getChosenAgent();
  find("pilot-word").textContent = word;
  find("pilot-word").className = `status ${style}`;
  find("pilot").hidden = !brief && !pilot.on; // the first steps come before it
  find("pilot").className = `pilot ${state}`;
  find("pilot-title").textContent = title;
  find("pilot-text").textContent = describePilot(state);
  redraw("pilot-doings", pilot.doings.slice(-3), () => makeItems(pilot.doings.slice(-3)));
  find("pilot-toggle").textContent = pilot.on ? "Turn off" : "Turn on Autopilot";
  find("pilot-toggle").className = pilot.on ? "" : "main";
  find("pilot-toggle").hidden = changesPilot && !pilot.on; // the form has the button then
  find("pilot-toggle").disabled = find("pilot-switch").disabled;

  find("pilot-more").hidden = !pilot.on;
  const next = queue.map((id) => tasks.find((task) => task.id === id)).filter((task) => task && !task.holder && (pilot.scope !== "mine" || task.person === me));
  redraw("pilot-next", next.slice(0, 3).map((task) => task.title), () => (next.length ? makeItems(next.slice(0, 3).map((task) => task.title)) : [makeElement("li", "nobody", "No free task. It looks at the plan for what comes next.")]));
  find("pilot-next-title").textContent = next.length > 3 ? `Next (${next.length} in the queue)` : "Next";
  const share = Math.min(1, pilot.today / pilot.tokens);
  find("pilot-used").textContent = `${formatNumber(pilot.today)} of ${formatNumber(pilot.tokens)}`;
  find("pilot-bar").style.width = `${share * 100}%`;
  find("pilot-bar").classList.toggle("full", share >= 1);
  find("pilot-how").textContent = describeLimits(pilot.scope);
  find("pilot-how").hidden = changesPilot;
  showPilotForm();
}

function showPilotForm() {
  const { autopilot: pilot, pace, tasks, me } = plan;
  find("pilot-form").hidden = !changesPilot;
  find("pilot-change").hidden = changesPilot;
  find("pilot-change").setAttribute("aria-expanded", changesPilot);
  find("pilot-save").textContent = pilot.on ? "Save" : "Save and turn on";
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

async function savePilot(data) {
  const answer = await act("autopilot", data);
  if (answer?.said) showToast(answer.said);
  return Boolean(answer);
}

// The first time it says what it will do and how much it may use. After that, one press is enough.
async function startPilot(scope = plan.autopilot.scope) {
  const { tokens, decides, since } = plan.autopilot;
  const more = `${describeLimits(scope)} ${plan.pushes ? "Finished work goes to GitHub. " : ""}It never submits or posts anything. You can turn it off at any time.`;
  if (since || await askPerson("Turn on Autopilot?", "Turn it on", more)) await savePilot({ on: true, scope, tokens, decides });
}

// An agent in the middle of a step can lose up to an hour of work, so the person decides about that.
async function turnPilotOff() {
  if (getPilotState() !== "working") return savePilot({ on: false });
  const row = makeElement("label", "check"), box = makeElement("input");
  Object.assign(box, { type: "checkbox", checked: true });
  row.append(box, "Let the agent finish the step that it is doing");
  if (await openDialog("Turn Autopilot off?", "Finished work stays. You can turn it on again at any time.", "Turn it off", row)) await savePilot({ on: false, finish: box.checked });
}

for (const id of ["pilot-switch", "pilot-toggle"]) find(id).addEventListener("click", () => (plan.autopilot.on ? turnPilotOff() : startPilot()));
find("pilot-change").addEventListener("click", () => {
  changesPilot = true;
  showPilot();
  find("pilot-scopes").querySelector("input:checked").focus();
});
find("pilot-cancel").addEventListener("click", () => {
  changesPilot = false;
  find("pilot-form").reset();
  delete find("pilot-form").dataset.saved;
  showPilot();
  find("pilot-change").focus();
});
find("pilot-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const { scope, pace, tokens, decides } = event.target.elements, button = find("pilot-save");
  const chosen = { on: true, scope: scope.value, tokens: readNumber(tokens), decides: decides.checked }; // before the page draws itself again
  button.disabled = true;
  if (pace.value !== plan.pace.chosen) await act("pace", { pace: pace.value });
  if (await savePilot(chosen)) changesPilot = false;
  button.disabled = false;
  showPilot();
});

// ---------- The first steps ----------

function listSetup() {
  const { agents, has_team: hasTeam, solo, brief, autopilot, repository } = plan;
  return [
    { name: "Connect an agent", text: "Claude Code or Antigravity, on this laptop.", isDone: agents.some((agent) => agent.here), page: "agents", action: "Open Agents", part: "agents-title" },
    { name: "With a team, or alone?", text: repository ? "Join the team, so that all of you see the same plan." : "Your teammates need this project on GitHub.", isDone: hasTeam || Boolean(solo), page: "team", action: "Choose", part: "choose-title" },
    { name: "Add the hackathon", text: "Paste its link. An agent saves the deadline and the criteria.", isDone: Boolean(brief), page: "tonight", action: "Paste the link", part: "links" },
    { name: "Turn on Autopilot", text: "The agents do the plan step by step, and you only decide.", isDone: autopilot.since > 0, page: "tonight", action: "Show me", part: "pilot-toggle" },
  ];
}

// Only the first open step has a button, so that nobody has to choose where to begin.
function showSetup() {
  const steps = listSetup(), next = steps.findIndex((step) => !step.isDone);
  find("setup").hidden = next === -1 || next === 3 || localStorage.getItem("setup-closed") === plan.name; // the card below it shows the last one
  find("setup-title").textContent = `Get started: ${steps.filter((step) => step.isDone).length} of ${steps.length} done`;
  redraw("setup-steps", [steps, next], () => steps.map(({ name, text, isDone, page, action, part }, index) => {
    const item = makeElement("li", isDone ? "done" : index === next ? "current" : ""), dot = makeElement("i");
    dot.setAttribute("aria-hidden", "true");
    dot.append(isDone ? makeIcon("done") : String(index + 1));
    const words = makeElement("div");
    words.append(makeElement("b", "", name), makeElement("span", isDone ? "for-readers" : "detail", isDone ? " (done)" : text));
    if (index === next) words.append(makeButton(action, () => goTo(page, () => find(part))));
    item.append(dot, words);
    return item;
  }));
}

find("setup-close").addEventListener("click", () => {
  localStorage.setItem("setup-closed", plan.name);
  showSetup();
});
