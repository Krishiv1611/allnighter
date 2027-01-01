// The page "Agents": which agents can work now, and what they did last in this project.

const MEANINGS = { // {what a test is: [what that means, its colour, its icon]}
  Proven: ["Passed on the current code", "good", "done"],
  Outdated: ["Passed, but the code changed since", "warn", "clock"],
  Failed: ["The newest run failed", "bad", "bad"],
  Unknown: ["The result wasn't clear", "", "help"],
};

const ACTIONS = {
  prompt: "was asked",
  command: "ran",
  edit: "edited",
  claim: "said",
  plan: "planned",
  stopped: "was stopped by",
  joined: "picked up this task",
  received: "sent this work from a friend",
};

let chosenAgent = "claude"; // for the optional command
let chosenTask = null; // the page keeps showing this task until you choose another one
let shownTask = null;
let shownGoal = "";
let codeIsUnpushed = false;

function showGoal(requests) {
  const goal = requests[0] || "No request recorded";
  find("goal").textContent = goal;
  find("goal").className = goal.length > 140 ? "long" : "";
  find("later-requests").replaceChildren(...makeItems(requests.slice(1).slice(-3)));
}

function showProof(tests, knowsTests) {
  const proven = tests.filter((test) => test.status === "Proven").length;
  find("proof-title").className = !tests.length ? "hint" : proven === tests.length ? "tone-good" : "tone-warn";
  find("proof-title").textContent = !tests.length ? (knowsTests ? "No test ran yet, so everything that an agent says is only a claim." : 'No test ran yet. If Allnighter doesn\'t recognise yours, set it with: allnighter on --test "..."')
    : proven === tests.length ? "Every test is proven on the current code" : `${proven} of ${tests.length} tests are proven on the current code`;
  redraw("tests", tests, () => shorten("tests", [...tests].reverse().map((test) => {
    const row = makeElement("li", "row"), words = makeElement("div", "words"), [meaning, tone, icon] = MEANINGS[test.status];
    words.append(makeElement("code", "", test.command), makeElement("span", "detail", meaning));
    row.append(words, makeLabel(test.status, tone, icon));
    return row;
  }), 4));
}

function makeOutput(event) {
  const details = makeElement("details");
  details.id = `output-${event.id}`; // so that it stays open
  details.append(makeElement("summary", "", "Output"), makeElement("pre", "", event.output));
  return details;
}

function makeTimelineItem(event) {
  const item = makeElement("li", event.kind === "joined" ? "handoff-step" : "");
  const about = makeElement("div", "about");
  about.append(makeElement("b", "", event.agent), makeElement("span", "", ACTIONS[event.kind]));

  if (event.kind === "command") {
    about.append(event.passed === true ? makeLabel("Worked", "good", "done") : event.passed === false ? makeLabel("Failed", "bad", "bad") : makeLabel("Result unknown"));
  }

  const time = new Date(event.time * 1000);
  about.append(makeElement("time", "", time.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })));
  item.append(about);

  if (event.kind !== "joined") {
    const isCode = event.kind === "command" || event.kind === "edit";
    const text = makeElement("div", event.text.length > 300 ? "text long" : "text");
    text.append(makeElement(isCode ? "code" : "span", "", event.text));
    item.append(text);
  }
  if (event.output) item.append(makeOutput(event));
  return item;
}

// ---------- Which agents can work now ----------

let laptop = null; // the agents and the roles, from the last answer about this project

const WINDOWS = { five_hour: "5-hour limit", seven_day: "week's limit" };

// How much of its plan is used, as its own program says it. Only Claude Code does.
function describePlanLimits(limits) {
  return Object.entries(limits || {}).filter(([name]) => WINDOWS[name]).map(([name, { used, resets }]) => `${Math.round(used * 100)}% of its ${WINDOWS[name]} used, new ${formatDay(resets)}`).join(". ");
}

// Returns [what a person has to know, its colour].
function describeAgent(agent) {
  if (!agent.here) {
    const others = plan.people.filter((person) => person.name !== plan.me && person.agents.includes(agent.id)).map((person) => person.name);
    if (plan.solo && plan.installed.includes(agent.id)) return ["Gets no work here, because you work alone with another agent", "muted"];
    if (plan.installed.includes(agent.id)) return ["Turned off in this project", "muted"];
    if (agent.left_out) return ["Gets no steps for now, because it found far fewer mistakes than the others in our tests", "muted"];
    return [`Not installed here${others.length ? `. ${others.join(" and ")} ${others.length === 1 ? "has" : "have"} it` : ""}`, "muted"];
  }
  const { trouble, limits } = plan.agents.find(({ id }) => id === agent.id) || {}, used = describePlanLimits(limits);
  if (trouble) return [[trouble, used].filter(Boolean).join(" "), "warn"];
  if (agent.last_heard) return [[`Ready, last heard ${describeAgo(agent.last_heard)}`, used].filter(Boolean).join(". "), "good"];
  if (agent.id === "codex") return ["Needs one step from you. Open it, trust the folder, type /hooks and approve Allnighter", "warn"];
  return ["Ready, not used here yet", "good"];
}

// The first page of the Windows app has the button that installs it.
function installAgent(agent) {
  if (!startPort) return tellPerson(`Install ${agent.name} from its own website. Then start Allnighter again.`);
  find("all-projects").hash = "tools";
  find("all-projects").click();
}

async function changeRole(agent, role) {
  try {
    await sendToAllnighter("role", { agent: agent.id, role });
    showToast(`${agent.name} works as ${role} now.`);
  } catch (error) {
    tellPerson(error.message);
  }
  refreshHere();
}

const ROLE_TEXTS = { builder: "Writes code", reviewer: "Checks, and can't edit files" };

function listRoles(agent) {
  return laptop.roles.map(({ name, can_edit: canEdit }) => ({
    name: `Work as ${name}`, detail: ROLE_TEXTS[name] || (canEdit ? "A role of your own" : "A role of your own that can't edit files"), icon: "person", chosen: agent.role === name, work: () => changeRole(agent, name),
  }));
}

function makeAgent(agent, isFirstMissing) {
  const row = makeElement("li", "row"), words = makeElement("div", "words"), icon = makeIcon("spark"), [text, tone] = describeAgent(agent);
  icon.classList.add(`tone-${tone}`);
  words.append(makeElement("b", "", agent.name), makeElement("span", tone === "warn" ? "detail tone-warn" : "detail", text));
  row.append(icon, words);
  const addButton = (name, work, className) => {
    const button = makeButton(name, work, className);
    button.setAttribute("aria-label", `${name} ${agent.name}`);
    row.append(button);
  };
  if (agent.here) {
    if (agent.role !== "builder") row.append(makeLabel(agent.role[0].toUpperCase() + agent.role.slice(1)));
    addButton("Open", () => openAgent({ agent: agent.id }));
    const turnOff = { name: "Turn off in this project", detail: "Its tasks go to your other agents", icon: "stop", work: () => act("agents/use", { agent: agent.id, on: false }).then(refreshHere) };
    row.append(makeMore(`More for ${agent.name}`, () => [...listRoles(laptop.agents.find(({ id }) => id === agent.id)), ...(plan.solo || laptop.agents.filter((other) => other.here).length < 2 ? [] : [turnOff])]));
  } else if (!plan.solo && plan.installed.includes(agent.id)) addButton("Turn on", () => act("agents/use", { agent: agent.id, on: true }).then(refreshHere), "main");
  else if (!agent.left_out && !plan.installed.includes(agent.id)) addButton("Install", () => installAgent(agent), isFirstMissing ? "main" : "");
  return row;
}

// With every look at the plan, because it also says who else has an agent, and what failed.
function showAgents() {
  if (!laptop) return;
  const { agents } = laptop, here = agents.filter((agent) => agent.here);
  redraw("agents", [laptop, plan.people.map((person) => [person.name, person.agents]), plan.installed, plan.solo, plan.agents, Math.floor(Date.now() / 60000)], () => agents.map((agent, index) => makeAgent(agent, !here.length && !index)));
  tellHead("agents", "Agents", here.length ? `${here.map((agent) => agent.name).join(" and ")} can work on this laptop` : "No agent can work on this laptop yet. Install one of them");
}

PAGE_MENUS.agents = () => [
  { name: "Models and effort", icon: "settings", work: () => goTo("settings", () => {
    find("models-box").open = true;
    return find("models-box").firstElementChild;
  }) },
  { name: "Make a role of your own", icon: "plus", work: () => openForm("role-dialog") },
];

// Our laptop saves its work for the team. The page says something on top only if that doesn't work.
function showTeam(team) {
  find("team").hidden = !team?.problem;
  find("handoff-saved").textContent = !team ? "" : `Your team has it too, in ${team.repository}: ${team.last_saved ? `last saved ${formatDay(team.last_saved)}` : "nothing saved yet"}.`;
  if (!team?.problem) return;
  const isGits = /\b(fatal|error|remote):/i.test(team.problem); // Git's own words help only whoever knows Git
  redraw("team", team, () => {
    if (!isGits) return [`Team: not up to date. ${team.problem}`];
    const more = makeElement("details");
    more.append(makeElement("summary", "", "What Git said"), makeElement("p", "detail", team.problem));
    return ["Team: not up to date. This laptop couldn't reach the team's repository on GitHub. Check the internet, and that you may still open it. Allnighter tries again by itself.", more];
  });
}

// ---------- What they did last ----------

function showTasks(tasks, currentId) {
  if (document.activeElement === find("tasks")) return;
  find("task-choice").hidden = tasks.length < 2;
  find("tasks").replaceChildren(...tasks.map((task) => {
    return makeOption(task.id, `${task.is_question ? "Question: " : ""}${task.goal.slice(0, 90)}`, task.id === currentId);
  }));
}

function showCommand(agents) {
  find("next-agents").replaceChildren(...agents.filter((agent) => agent.here || !agent.left_out).map((agent) => {
    const button = makeElement("button", "", agent.name);
    button.type = "button";
    button.setAttribute("aria-pressed", agent.id === chosenAgent);
    button.addEventListener("click", () => {
      chosenAgent = agent.id;
      showCommand(agents);
    });
    return button;
  }));
  const role = agents.find((agent) => agent.id === chosenAgent).role;
  const roleText = role === "builder" ? "" : ` --role ${role}`;
  find("command").textContent = `allnighter continue ${chosenAgent} --task ${shownTask}${roleText}`;
}

// ---------- The room ----------

function makeRow(title, detail, buttonText, onClick) {
  const row = makeElement("li");
  const detailText = makeElement("span", "detail", detail);
  row.append(makeElement("b", "", title), detailText);
  if (buttonText) {
    const button = makeElement("button", "", buttonText);
    button.type = "button";
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await onClick(button);
        refresh();
      } catch (error) {
        detailText.textContent = error.message;
      }
      button.disabled = false;
    });
    row.append(button);
  }
  return row;
}

function describeMember(member) {
  if (!member.active) return "Not connected right now";
  const branch = member.branch ? `On ${member.branch}` : "Connected";
  if (member.files.length === 0) return `${branch}, nothing uncommitted`;
  const names = member.files.slice(0, 4).join(", ");
  const more = member.files.length > 4 ? ` and ${member.files.length - 4} more` : "";
  return `${branch}, changing ${names}${more}`;
}

function showRoom(room) {
  find("room").hidden = room === null;
  find("share").hidden = room === null;
  if (room === null) return;

  find("room-title").textContent = room.members.length === 1 ? "Room: just you so far" : `Room: ${room.members.length} people`;
  find("room-problem").hidden = room.online;
  find("room-problem").textContent = room.problem;

  find("overlaps").replaceChildren(...room.overlaps.map((overlap) =>
    makeElement("li", "", `You and ${overlap.name} are both changing ${overlap.files.join(", ")}`)));

  find("join-requests").replaceChildren(...room.requests.map((person) =>
    makeRow(`${person.name} wants to join`, `Approve only if they tell you this number: ${person.number}`,
      "Approve", () => sendToAllnighter("room/approve", { number: person.number }))));

  find("members").replaceChildren(...room.members.map((member) => {
    const isMe = member.name === room.me;
    const canRemove = room.is_host && !isMe;
    return makeRow(isMe ? `${member.name} (you)` : member.name, describeMember(member),
      canRemove ? "Remove" : "", async () => {
        if (await askPerson(`Remove ${member.name} from the room?`, `Remove ${member.name}`)) await sendToAllnighter("room/remove", { name: member.name });
      });
  }));

  codeIsUnpushed = room.unpushed;
  const fromFriends = room.handoffs.filter((handoff) => handoff.from !== room.me);
  find("shared-title").hidden = fromFriends.length === 0;
  find("shared-hint").hidden = fromFriends.length === 0;
  find("shared-handoffs").replaceChildren(...fromFriends.map((handoff) =>
    makeRow(`${handoff.from}, #${handoff.id}`, `${handoff.goal.slice(0, 160)} (branch: ${handoff.branch || "unknown"})`)));
}

async function shareHandoff() {
  const task = shownTask; // the page can show another one by the time the person says yes
  const missing = codeIsUnpushed ? "\n\nSome of your code isn't on GitHub yet, so friends may be missing it." : "";
  if (!await askPerson("Share this task with the room?", "Share the task", `Everyone in the room will see it:\n\n"${shownGoal.slice(0, 200)}"${missing}`)) return;
  try {
    const answer = await sendToAllnighter("room/share", { task });
    find("share-result").textContent = `Shared as handoff #${answer.id}.`;
  } catch (error) {
    find("share-result").textContent = error.message;
  }
}

function showProject(project) {
  laptop = { agents: project.agents, roles: project.roles };
  showAgents();
  showRoom(project.room);
  showTeam(project.team);

  const task = project.task;
  find("empty").hidden = task !== null;
  find("content").hidden = task === null;
  if (task === null) return;

  chosenTask = shownTask = task.id;
  shownGoal = task.requests[0] || "this task";
  showTasks(project.tasks, task.id);
  showGoal(task.requests);
  showProof(task.tests, project.knows_tests);
  redraw("timeline", task.timeline, () => shorten("timeline", task.timeline.map(makeTimelineItem), 5));
  find("handoff").textContent = task.handoff;
  const last = task.timeline.find((event) => event.kind !== "received"); // the newest comes first
  find("open-conversation").hidden = !last;
  find("open-conversation").textContent = `Open this conversation in ${last?.agent}`;
  showCommand(project.agents);
}

async function copyCommand() {
  const button = find("copy");
  try {
    await navigator.clipboard.writeText(find("command").textContent);
    button.textContent = "Copied";
  } catch (error) {
    button.textContent = "Can't copy";
  }
  setTimeout(() => { button.textContent = "Copy"; }, 1500);
}

find("copy").addEventListener("click", copyCommand);
find("share").addEventListener("click", shareHandoff);
find("open-conversation").addEventListener("click", () => openAgent({ task: shownTask }));
find("tasks").addEventListener("change", (event) => {
  chosenTask = event.target.value;
  event.target.blur();
  refresh();
});
find("empty").append(makeBlank("terminal", "Nothing recorded yet", "Open an agent and give it a task. Its work appears here, and the others hear about it."));
