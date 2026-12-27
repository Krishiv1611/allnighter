// The page asks for the newest record every few seconds and shows it.

const REFRESH_EVERY = 4000; // milliseconds

const MEANINGS = {
  Proven: "Passed on the current code",
  Outdated: "Passed, but the code changed since",
  Failed: "The newest run failed",
  Unknown: "The result wasn't clear",
};

const ACTIONS = {
  prompt: "was asked",
  command: "ran",
  edit: "edited",
  claim: "said",
  joined: "picked up this task",
  received: "sent this work from a friend",
};

let chosenAgent = "codex"; // for the optional command
let chosenTask = null; // the page keeps showing this task until you choose another one
let shownTask = null;
let shownGoal = "";
let codeIsUnpushed = false;
let lastAnswer = "";
const openOutputs = new Set(); // remembers which outputs the person opened

function find(id) {
  return document.getElementById(id);
}

// We always use textContent, so recorded text can never run as HTML.
function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

function showGoal(requests) {
  const goal = requests[0] || "No request recorded";
  find("goal").textContent = goal;
  find("goal").className = goal.length > 140 ? "long" : "";
  const later = requests.slice(1).slice(-3).map((text) => makeElement("li", "", text));
  find("later-requests").replaceChildren(...later);
}

function showProof(tests, knowsTests) {
  const proven = tests.filter((test) => test.status === "Proven").length;
  if (tests.length === 0) {
    find("proof-title").textContent = "Nothing is proven yet";
  } else if (proven === tests.length) {
    find("proof-title").textContent = "Every recorded test is proven on the current code";
  } else {
    find("proof-title").textContent = `${proven} of ${tests.length} recorded tests proven on the current code`;
  }

  const newestFirst = [...tests].reverse();
  const rows = newestFirst.map((test) => {
    const row = makeElement("li");
    row.append(
      makeElement("span", `status ${test.status}`, test.status),
      makeElement("code", "", test.command),
      makeElement("span", "meaning", MEANINGS[test.status]),
    );
    return row;
  });
  if (rows.length === 0) {
    rows.push(makeElement("li", "none", knowsTests
      ? "Until a test runs, everything an agent says is only a claim."
      : 'Allnighter hasn\'t recognised a test yet. Set yours with: allnighter on --test "..."'));
  }
  find("tests").replaceChildren(...rows);
}

function makeOutput(event) {
  const details = makeElement("details");
  details.open = openOutputs.has(event.id);
  details.append(makeElement("summary", "", "Output"), makeElement("pre", "", event.output));
  details.addEventListener("toggle", () => {
    if (details.open) openOutputs.add(event.id);
    else openOutputs.delete(event.id);
  });
  return details;
}

function makeTimelineItem(event) {
  const item = makeElement("li", event.kind === "joined" ? "handoff-step" : "");
  const about = makeElement("div", "about");
  about.append(makeElement("b", "", event.agent), makeElement("span", "", ACTIONS[event.kind]));

  if (event.kind === "command") {
    if (event.passed === true) about.append(makeElement("span", "result-good", "Worked"));
    else if (event.passed === false) about.append(makeElement("span", "result-bad", "Failed"));
    else about.append(makeElement("span", "", "Result unknown"));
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

// ---------- Agents and tasks ----------

async function sendToAllnighter(path, data) {
  const response = await fetch(`/api/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Allnighter": "1" },
    body: JSON.stringify(data),
  });
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.detail);
  return answer;
}

function describeAgent(agent) {
  if (agent.last_heard) {
    const time = new Date(agent.last_heard * 1000);
    const day = time.toDateString() === new Date().toDateString() ? "" : `${time.toLocaleDateString()} `;
    return `Connected, last heard ${day}${time.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
  }
  if (agent.id === "codex") return "Nothing received yet. Open Codex here, trust the folder, type /hooks and approve Allnighter.";
  return "Nothing received yet. Open it here and send a message.";
}

function makeRoleMenu(agent) {
  const menu = makeElement("select");
  menu.setAttribute("aria-label", `Role of ${agent.name}`);
  for (const [role, text] of [["builder", "Builder: writes code"], ["reviewer", "Reviewer: checks, can't edit"]]) {
    const option = makeElement("option", "", text);
    option.value = role;
    option.selected = agent.role === role;
    menu.append(option);
  }
  menu.addEventListener("change", async () => {
    menu.blur();
    await sendToAllnighter("role", { agent: agent.id, role: menu.value });
    refresh();
  });
  return menu;
}

// Don't replace a menu while someone is using it.
function isInUse(id) {
  return find(id).contains(document.activeElement);
}

function showAgents(agents) {
  if (isInUse("agents")) return;
  find("agents").replaceChildren(...agents.map((agent) => {
    const row = makeElement("li");
    row.append(
      makeElement("b", "", agent.name),
      makeElement("span", agent.last_heard ? "detail connected" : "detail", describeAgent(agent)),
      makeRoleMenu(agent),
    );
    return row;
  }));
}

function showTeam(team) {
  find("team").hidden = team === null;
  if (team === null) return;
  const time = team.last_saved ? new Date(team.last_saved * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : null;
  const saved = time ? `last saved ${time}` : "nothing saved yet";
  find("team").textContent = team.problem ? `Team: not up to date. ${team.problem}` : `Team ${team.repository}: ${saved}`;
  find("team").className = team.problem ? "notice" : "hint";
}

function showTasks(tasks, currentId) {
  if (document.activeElement === find("tasks")) return;
  find("task-choice").hidden = tasks.length < 2;
  find("tasks").replaceChildren(...tasks.map((task) => {
    const option = makeElement("option", "", `${task.is_question ? "Question: " : ""}${task.goal.slice(0, 90)}`);
    option.value = task.id;
    option.selected = task.id === currentId;
    return option;
  }));
}

function showCommand(agents) {
  find("next-agents").replaceChildren(...agents.map((agent) => {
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
  const roleText = role === "reviewer" ? " --role reviewer" : "";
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
        if (confirm(`Remove ${member.name} from the room?`)) await sendToAllnighter("room/remove", { name: member.name });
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
  const missing = codeIsUnpushed ? "Some of your code isn't on GitHub yet, so friends may be missing it.\n\n" : "";
  if (!confirm(`${missing}Everyone in the room will see this task:\n\n"${shownGoal.slice(0, 200)}"\n\nShare it?`)) return;
  try {
    const answer = await sendToAllnighter("room/share", { task: shownTask });
    find("share-result").textContent = `Shared as handoff #${answer.id}.`;
  } catch (error) {
    find("share-result").textContent = error.message;
  }
}

function showProject(project) {
  document.title = `${project.name} - Allnighter`;
  find("project-name").textContent = project.name;
  find("project-name").title = project.folder;
  showAgents(project.agents);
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
  find("timeline").replaceChildren(...task.timeline.map(makeTimelineItem));
  find("handoff").textContent = task.handoff;
  showCommand(project.agents);
}

async function refresh() {
  try {
    const response = await fetch(chosenTask ? `/api/project?task=${chosenTask}` : "/api/project");
    if (response.status === 404) chosenTask = null; // this task was deleted
    if (!response.ok) throw new Error(`The server answered ${response.status}`);
    const answer = await response.text();
    if (answer !== lastAnswer) { // only redraw when something changed
      showProject(JSON.parse(answer));
      lastAnswer = answer;
    }
    find("connection").textContent = "Up to date";
    find("connection").className = "connection";
  } catch (error) {
    find("connection").textContent = "Allnighter stopped. Run: allnighter open";
    find("connection").className = "connection lost";
  }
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

async function keepRefreshing() {
  if (!document.hidden) await refresh();
  setTimeout(keepRefreshing, REFRESH_EVERY);
}

find("copy").addEventListener("click", copyCommand);
find("share").addEventListener("click", shareHandoff);
find("tasks").addEventListener("change", (event) => {
  chosenTask = event.target.value;
  event.target.blur();
  refresh();
});
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
keepRefreshing();
