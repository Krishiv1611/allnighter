// The page "Tasks": one list of who does what, and one task beside it. The address "#/build/3f2a" keeps which one is open.

const KINDS = { feature: "Feature", design: "Design", fix: "Fix", evidence: "Evidence", submit: "Submit" };
const TASK_STATES = { // the head of its box, its icon and its colour
  person: ["For people", "person", "warn"], doing: ["In work", "doing", "link"], todo: ["Next", "todo", ""], done: ["Done", "finished", "good"],
};
let tasksShown = localStorage.getItem("tasks-shown") || "all"; // or "mine"

function getTaskState(task) {
  return task.status === "done" ? "done" : task.holder ? "doing" : task.by_hand ? "person" : "todo";
}

function isMyTask(task) {
  return task.person === plan.me || Boolean(task.holder?.startsWith(`${plan.me}/`));
}

function hasTeammates() {
  return !plan.solo && plan.people.length > 1;
}

// Whoever began this task and stopped. Their work is saved, and somebody else can go on with it.
function findLeftWork(task) {
  return !task.holder && task.status === "open" && plan.together.teammates.find((mate) => mate.planned === task.id);
}

// The titles of what agents finish first. The same rule as list_blockers in hackathon.py.
function listBlockers(task) {
  return task.status === "done" ? [] : plan.tasks.filter(({ id, status, by_hand: byHand }) => (task.after || []).includes(id) && status === "open" && !byHand).map(({ title }) => title);
}

// ---------- What a person can do with a task ----------

// One change that needs no question before it, because "Undo" takes it back. before: the values that it had.
async function changeTask(task, data, said, before) {
  const undo = before && (() => act("task/change", { id: task.id, ...before }));
  if (await act("task/change", { id: task.id, ...data })) showToast(said, undo);
}

function describeMe() {
  return plan.me === "me" ? "you" : plan.me;
}

// Whoever put the project online has its link at hand now. Later nobody remembers to write it down.
async function finishByHand(task) {
  if (task.by_hand && !plan.online && /online|deploy|\bhost|\blive\b/i.test(task.title)) {
    const field = Object.assign(makeElement("input"), { maxLength: 500, placeholder: "https://menu-guard.vercel.app" });
    field.setAttribute("aria-label", "The link");
    if (!await openDialog("What is its link?", "Judges open it, and the agents put it into the README and the answers. Leave this empty if the task has no link.", "Finish the task", field)) return;
    if (field.value.trim()) {
      const said = (await act("online", { link: field.value }))?.said;
      if (!said) return; // the page has said why
      if (!said.startsWith("Saved. ")) return tellPerson(`${said} The task stays open until then.`);
    }
  }
  await changeTask(task, { status: "done", result: `Marked as done by ${describeMe()}` }, `Done: ${task.title}`, { status: "open", result: "" });
}

async function dropTask(task) {
  if (task.holder && !await askPerson(`Drop the task "${task.title}"?`, "Drop the task", `${describeHolder(task.holder)} is on it right now, and that work would be for nothing.`)) return;
  await changeTask(task, { status: "dropped", result: `Dropped by ${describeMe()}` }, `Dropped: ${task.title}`, { status: "open", result: "" });
}

async function freeTask(task) {
  if (await askPerson("Has this agent stopped?", "Free the task", "Then others may take it.")) await act("free", { name: task.id });
}

function giveTaskTo(task, name) {
  const said = name ? `${name === plan.me ? "You have" : `${name} has`} this task now.` : "Nobody has this task now.";
  if (name !== (task.person || "")) return changeTask(task, { person: name }, said, { person: task.person || "" });
}

function giveTaskToAgent(task, agent) {
  if (agent !== (task.agent || "")) return changeTask(task, { agent }, agent ? `${getAgentName(agent)} does this task.` : "Any agent may do this task.", { agent: task.agent || "" });
}

async function doTaskNext(task) {
  if (await act("task/next", { id: task.id })) showToast("The next free agent takes this task.");
}

function askAboutTask(task) {
  closeTask();
  openTalk(true);
  const field = find("talk-text");
  field.value = `About the task "${task.title}": `;
  field.focus();
  field.setSelectionRange(field.value.length, field.value.length);
  field.dispatchEvent(new Event("input")); // the field grows, and "Send" is on
}

// The agent that this task wants, if it's on this laptop. Otherwise the one that the person uses.
function getTaskAgent(task) {
  return plan.agents.some((agent) => agent.here && agent.id === task.agent) ? task.agent : getChosenAgent();
}

function isQueuedTask(task) {
  return plan.line.waiting.some((item) => item.task === task.id);
}

function isTeammateTask(task) {
  return Boolean(task.person && task.person !== plan.me && hasTeammates());
}

function isMainPathOpen(task) {
  return !task.first && plan.tasks.some((one) => one.first && one.status === "open" && !one.by_hand);
}

async function startTask(task, button) {
  if (isTeammateTask(task) && !await askPerson(`This is ${describePerson(task.person)}'s task. Take it over?`, "Take it over")) return;
  if (isMainPathOpen(task) && !await askPerson("The main path isn't done yet. Start this anyway?", "Start anyway")) return;
  return waitWith(button, "Starting...", () => act("start", { what: "task", id: task.id, agent: getTaskAgent(task) }));
}

function listTaskActions(task) {
  if (task.status === "done") return [
    { name: "Ask about this task", icon: "chat", work: () => askAboutTask(task) },
    { name: "Open again", icon: "undo", work: () => changeTask(task, { status: "open" }, "This task is open again.", task.proof_kind ? undefined : { status: "done" }) },
  ];
  const isFree = !task.holder && !task.by_hand, hasButton = task.by_hand && (task.person || !hasTeammates());
  return [
    { name: "Ask about this task", icon: "chat", work: () => askAboutTask(task) },
    isFree && plan.queue.includes(task.id) && task.id !== plan.next_task && { name: "Do this next", detail: "The next free agent takes it", icon: "tasks", work: () => doTaskNext(task) },
    !hasButton && !task.proof_kind && { name: "Mark as done", icon: "done", work: () => finishByHand(task) },
    task.by_hand && task.kind !== "submit" && { name: "Give it to the agents", icon: "spark", work: () => changeTask(task, { by_hand: false }, "The agents do this task now.", { by_hand: true }) },
    Boolean(task.holder) && { name: "Free it", detail: "If its agent has stopped", icon: "undo", work: () => freeTask(task) },
    null,
    { name: "Drop", icon: "delete", danger: true, work: () => dropTask(task) },
  ];
}

// ---------- The list ----------

// "asha's Claude Code is on it. It edited menu.py 2 min ago". What our own agent does stands in its log.
function tellHolder(element, task) {
  const isOurJob = isJobRunning() && ["step", "autopilot"].includes(plan.job.name) && task.holder.startsWith(`${plan.me}/`);
  element.append(`${describeHolder(task.holder)} is on it`);
  if (isOurJob && plan.job.doing) element.append(`. ${plan.job.doing}`);
  else addLast(element, task.holder);
}

// One muted line below the title: the thing about it that matters most now.
function makeTaskLine(task, state) {
  const line = makeElement("span", "detail"), left = findLeftWork(task);
  if (state === "doing") {
    line.classList.add("live-words");
    tellHolder(line, task);
  } else if (left) {
    line.classList.add("notice");
    line.append(`${left.name} began this and stopped`);
  } else if (state === "done") line.append(task.result || "Done");
  else if (state === "person") line.append(task.until ? `Until ${task.until}` : task.done_when);
  else line.append(task.agent ? getAgentName(task.agent) : "Any agent");
  return line;
}

// One calm row: title in one line, owner name if any, and Build / Put in line. Kind, agent, and faces live in the panel.
function makeTask(task) {
  const item = makeElement("li", "task"), row = makeButton("", () => openTask(task.id), "row"), words = makeElement("span", "words");
  const state = getTaskState(task), left = findLeftWork(task);
  row.id = `row-${task.id}`;
  row.dataset.task = task.id;
  if (task.id === getOpenTask()) row.setAttribute("aria-current", "true");
  words.append(makeElement("b", "", task.title));
  if (state === "doing") {
    const line = makeElement("span", "detail live-words");
    tellHolder(line, task);
    words.append(line);
  } else if (left) {
    const line = makeElement("span", "detail notice");
    line.append(`${left.name} began this and stopped`);
    words.append(line);
  } else if (isQueuedTask(task)) {
    words.append(makeElement("span", "detail", "Waits its turn on this laptop"));
  } else if (listBlockers(task).length) {
    words.append(makeElement("span", "detail", `Comes after: ${listBlockers(task).join(", ")}`));
  } else if (hasTeammates() && task.person) {
    words.append(makeElement("span", "detail", describePerson(task.person)));
  } else if (state === "person" && task.until) {
    words.append(makeElement("span", "detail", `Until ${task.until}`));
  }
  row.append(words);
  item.append(row);
  if (state === "todo" && !left && getChosenAgent() && !["over", "early"].includes(plan.step) && !findDeadlineProblem(task) && !isQueuedTask(task)) {
    const label = isJobRunning() ? "Put in line" : "Build";
    item.append(makeButton(label, (button) => startTask(task, button), "quiet task-start"));
  }
  return item;
}

function makeTaskBox(state, tasks) {
  const [title] = TASK_STATES[state], list = makeElement("ul", "list"), count = makeElement("span", "count", String(tasks.length));
  list.append(...shorten(`tasks-${state}`, tasks.map(makeTask), state === "person" ? 3 : 6));
  if (state !== "done") {
    const box = makeBox(title, list);
    count.classList.add("push");
    box.firstChild.append(count);
    return box;
  }
  const box = makeElement("section", "box"), details = makeElement("details"), summary = makeElement("summary", "", `Show the ${tasks.length} finished ${tasks.length === 1 ? "task" : "tasks"}`);
  details.id = "tasks-done"; // so that it stays open when the list changes
  summary.append(count);
  details.append(summary, list);
  box.append(details);
  return box;
}

function makeNoTasks(showsMine) {
  if (!showsMine) return makeBlank("tasks", "No tasks yet", "An agent splits the idea into tasks. You can also add one yourself.");
  return makeBlank("tasks", "No task has your name", "Open a free one and make yourself its owner, or share them out.", makeButton("Show everyone's tasks", () => showTasksOf("all")));
}

function showTasksOf(who) {
  tasksShown = who;
  localStorage.setItem("tasks-shown", who);
  showPlanTasks();
}

function showTaskHead() {
  const { tasks, idea } = plan, button = find("new-task"), done = tasks.filter((task) => task.status === "done").length;
  tellHead("build", "Tasks", tasks.length ? `${done} of ${tasks.length} done` : "Who does what");
  button.hidden = !idea;
  button.className = "";
  find("task-filter").hidden = !hasTeammates() || !tasks.length;
  for (const name of ["all", "mine"]) find(`tasks-${name}`).setAttribute("aria-pressed", tasksShown === name);
  find("tasks-empty").hidden = Boolean(idea);
  redraw("tasks-empty", Boolean(idea), () => idea ? [] : [makeBlank("idea", "Choose an idea first", "Then an agent splits it into tasks, and all of you can work at once.", Object.assign(makeElement("a", getStage(plan.part)?.page === "build" ? "button" : "button main", "Open Idea"), { href: "#/idea" }))]);
}

const listFreeTasks = () => plan.tasks.filter((task) => getTaskState(task) === "todo");

// Autopilot where the tasks are, when the card with the next step stands on another page: starts it, or says what it does.
function showTasksPilot() {
  const state = getPilotState(), free = listFreeTasks(), mine = free.filter((task) => task.person === plan.me), work = findOwnWork();
  const count = (mine.length || free.length), isWorking = state === "working" && isJobRunning() && plan.job.name === "autopilot";
  const [name, press] = isWorking ? ["Watch it work", () => goTo("chat")] : getPilotAct();
  find("tasks-pilot").hidden = isCardShown() || !getChosenAgent() || state === "off" && !count;
  find("tasks-pilot-text").textContent = state === "off" ? `${count} ${count === 1 ? "task" : "tasks"} for your agents, one after the other, without you.`
    : isWorking ? (work ? `Autopilot is at work: ${nameWork(work)}` : "Autopilot chooses the next step.") : plan.autopilot.text || `${PILOT_STATES[state][2]}.`;
  const button = find("tasks-pilot-act");
  Object.assign(button, { hidden: !name, textContent: name || "", className: isWorking ? "" : "main", onclick: press });
}

function showPlanTasks() {
  const { tasks, queue } = plan, showsMine = tasksShown === "mine" && hasTeammates();
  find("push").checked = plan.pushes;
  find("reminds").checked = plan.reminds;
  showTaskHead();
  showTasksPilot();
  showTaskPanel();
  find("tasks-block").hidden = !plan.idea && !tasks.length; // what the rules ask of people is known before the idea
  const place = (task) => (queue.includes(task.id) ? queue.indexOf(task.id) : queue.length); // in the order in which our agent takes them
  const shown = showsMine ? tasks.filter(isMyTask) : tasks;
  const groups = Object.keys(TASK_STATES).map((state) => [state, shown.filter((task) => getTaskState(task) === state)]).filter(([, group]) => group.length);
  for (const [state, group] of groups) {
    if (state === "todo") group.sort((one, other) => place(one) - place(other));
    if (state === "done") group.sort((one, other) => other.changed - one.changed);
  }
  const facts = [plan.line.waiting, plan.step, plan.next_task, getOpenTask(), plan.people.map((person) => person.name), plan.solo, plan.me, plan.agents, isJobRunning() && plan.job.doing, plan.together.teammates.map((mate) => [mate.name, mate.last, mate.saved, mate.planned])];
  redraw("task-list", [groups, showsMine, facts], () => groups.length ? groups.map(([state, group]) => makeTaskBox(state, group)) : plan.idea ? [makeNoTasks(showsMine)] : []);
}

// ---------- One task, beside the list ----------

function getOpenTask() {
  return getPage() === "build" ? location.hash.split("/")[2] || "" : "";
}

// "Back" closes it. A second task takes the place of the first one, so one step back is always enough.
function openTask(id) {
  const address = `#/build/${id}`;
  if (getPage() !== "build") {
    location.hash = address; // the page changes, and then it shows the task
    return;
  }
  const isBeside = getOpenTask() || history.state?.isTask;
  history[isBeside ? "replaceState" : "pushState"](isBeside ? history.state : { isTask: true }, "", address);
  showPlanTasks();
  find("task-name").focus({ preventScroll: true });
}

// The chat and the terminals call this too, because they need the same place.
function closeTask() {
  if (!getOpenTask()) return;
  history.replaceState(history.state, "", "#/build");
  showPlanTasks();
}

function leaveTask() {
  const row = find(`row-${getOpenTask()}`);
  closeTask();
  focusRow(row?.id);
}

function focusRow(id) {
  const row = find(id);
  if (row?.checkVisibility()) row.focus();
  else (listRows()[0] || find("main")).focus({ preventScroll: true });
}

function makeRoomForTask() {
  if (!find("talk").hidden) openTalk(false);
  if (!find("terminal").hidden) hideTerminal();
}

function showTaskPanel() {
  const panel = find("task-panel"), id = getOpenTask(), task = plan.tasks.find((one) => one.id === id), wasOpen = !panel.hidden, shown = panel.dataset.task;
  if (!task) {
    const hadFocus = wasOpen && (panel.contains(document.activeElement) || document.activeElement === document.body);
    panel.hidden = true;
    if (!id) return;
    history.replaceState(history.state, "", "#/build"); // somebody dropped it, or the link is old
    if (hadFocus) find("main").focus({ preventScroll: true });
    return;
  }
  if (!wasOpen) makeRoomForTask();
  panel.hidden = false;
  panel.dataset.task = task.id;
  drawTask(task);
  if (wasOpen && shown === task.id) return;
  panel.querySelector(".panel-body").scrollTop = 0;
  find("task-name").focus({ preventScroll: true });
}

function drawTask(task) {
  const state = getTaskState(task), [title, icon, tone] = TASK_STATES[state], left = findLeftWork(task), agent = task.agent ? getAgentName(task.agent) : "Any agent";
  redraw("task-state", state, () => [makeLabel(state === "person" ? "Needs a person" : title, tone, icon)]);
  redraw("task-name", task.title, () => [task.title]);
  const last = plan.together.teammates.map((mate) => [mate.name, mate.last, mate.saved]);
  redraw("task-work", [plan.line.waiting, task, left, last, plan.step, plan.queue.includes(task.id), getTaskAgent(task), isJobRunning(), isJobRunning() && plan.job.doing, hasTeammates()], () => makeTaskWork(task, state, left));
  redraw("task-goal", [task.done_when, task.until, listBlockers(task)], () => [makeElement("h3", "", "Done when"), makeLinkedText(task.done_when), ...(task.until ? [makeElement("p", "detail", `Until ${task.until}`)] : []), ...(listBlockers(task).length ? [makeElement("p", "detail", `Comes after: ${listBlockers(task).join(", ")}. If you start it yourself, it begins anyway.`)] : [])]);
  find("task-picks").hidden = state === "done" || (!hasTeammates() && Boolean(task.by_hand));
  find("task-owner").hidden = !hasTeammates();
  find("task-agent").hidden = Boolean(task.by_hand);
  redraw("task-owner-name", [task.person, plan.me], () => [makeFace(task.person), task.person ? describePerson(task.person) : "Nobody yet", makeIcon("down")]);
  redraw("task-agent-name", agent, () => [agent, makeIcon("down")]);
  redraw("task-more-facts", [task, plan.me], () => listTaskFacts(task));
}

// What an agent prepared for a person: a link to open, or a text to copy.
function listReady(task) {
  if (!task.ready) return [];
  if (/^https?:\/\//.test(task.ready.trim())) return [Object.assign(makeElement("a", "button main large", "Open the page"), { href: task.ready.trim(), target: "_blank", rel: "noopener noreferrer" })];
  const box = makeElement("pre", "command-line", task.ready);
  const status = makeElement("span", "result");
  const copy = makeButton("Copy the text", () => copyText(box, status), task.proof_kind ? "quiet" : "main large"); // a proof has its own main button
  if (!task.proof_kind) copy.id = "task-act";
  return [box, copy, status];
}

function listPrepare(task) {
  if (!getChosenAgent()) return [];
  return [makeButton(task.ready ? "Let an agent prepare more" : "Let an agent prepare it", () => sendMessage(`Prepare everything for the task "${task.title}" (message, form answers, link, or steps) without sending, posting, signing up, or submitting anything. If people must be asked, find the people and write each one a message: allnighter how people. Then save what I need: allnighter task ${task.id} --ready "..."`, "do"), "quiet")];
}

// At most one main button: what this person can do about the task now. Otherwise a sentence that says who does it, or why nobody can.
function makeTaskWork(task, state, left) {
  const makeMain = (text, work) => Object.assign(makeButton(text, work, "main large"), { id: "task-act" }), hint = (text) => makeElement("p", "hint", text);
  if (state === "done") return [];
  if (state === "doing") {
    const box = makeElement("div", "at-work"), words = makeElement("p"), wheel = makeElement("span", "turning");
    wheel.setAttribute("aria-hidden", "true");
    tellHolder(words, task);
    box.append(wheel, words);
    return [box];
  }
  if (task.proof_kind && task.by_hand) return [...listReady(task), makeMain("Record the proof", () => { location.hash = "#/proof"; }), ...listPrepare(task), hint("The task is done when its proof stands on the page Proof.")];
  if (state === "person") {
    const buttons = [];
    if (task.everyone) {
      const members = plan.people.filter((p) => p.status !== "invited").map((p) => p.name);
      const confirmed = task.confirmed_by || [];
      const missing = members.filter((name) => !confirmed.includes(name));
      if (!confirmed.includes(plan.me)) buttons.push(makeMain("Done for me", () => act("task/confirm", { id: task.id })));
      if (missing.length) buttons.push(hint(`Still missing: ${missing.map(describePerson).join(", ")}`));
      return buttons;
    }
    if (task.ready) {
      buttons.push(...listReady(task), makeButton("Mark as done", () => finishByHand(task), "quiet"), ...listPrepare(task));
      return buttons;
    }
    const primary = task.person || !hasTeammates() ? makeMain("Mark as done", () => finishByHand(task)) : makeMain("I'll do it", () => giveTaskTo(task, plan.me));
    buttons.push(primary);
    buttons.push(...listPrepare(task));
    return buttons;
  }
  if (left) return [
    makeElement("p", "notice", `${left.name} began this and stopped${left.saved ? ` ${describeAgo(left.saved)}` : ""}.`), makeMain("Go on with it", (button) => goOnWith(left, button)), hint("Whoever takes it starts from that work."),
  ];
  if (isQueuedTask(task)) return [hint("Waits its turn on this laptop")];
  const problem = findStartProblem(task);
  if (problem) return [hint(problem)];
  const label = isJobRunning() ? "Put it in line" : isTeammateTask(task) ? "Take it and build it" : `Start with ${getAgentName(getTaskAgent(task))}`;
  return [makeMain(label, (button) => startTask(task, button))];
}

function findDeadlineProblem(task) {
  return !plan.queue.includes(task.id) && !plan.tasks.some((one) => one.first && one.status === "open" && !one.by_hand)
    ? "The deadline is near, so the agents only repair and collect proof now."
    : "";
}

// Why nobody can start this free task here, or "".
function findStartProblem(task) {
  if (!getChosenAgent()) return "No agent is installed on this laptop yet. The page Agents says what to do.";
  if (plan.step === "early") return "The hackathon hasn't begun yet, so the agents wait.";
  if (plan.step === "over") return "The deadline has passed, so no agent builds any more.";
  return findDeadlineProblem(task);
}

// A sponsor's page or a form stands in the text, and people want to press it.
function makeLinkedText(text) {
  const words = makeElement("p");
  words.append(...text.split(/(https?:\/\/[^\s<>"]+[^\s<>".,;:!?)])/).map((part, index) => (index % 2 ? makeLink(part, part) : part)));
  return words;
}

function listTaskFacts(task) {
  const part = (title, ...children) => {
    const box = makeElement("div");
    box.append(makeElement("h3", "", title), ...children);
    return box;
  };
  const files = (task.files || []).map((name) => {
    const item = makeElement("li");
    item.append(makeElement("code", "", name));
    return item;
  }), list = makeElement("ul"), isDone = task.status === "done", who = task.by || task.person;
  list.append(...files);
  return [
    isDone && task.result && part("Result", makeLinkedText(task.result)),
    isDone && part("Finished", makeElement("p", "", `${who ? `${describePerson(who)}, ` : ""}${formatDate(task.changed)}`)),
    isDone && task.commit && part("Commit", makeElement("code", "", task.commit.slice(0, 7))),
    task.brief && part("From the lead agent", makeLinkedText(task.brief)),
    files.length && part("Files", list),
    task.notes && part("Notes", makeLinkedText(task.notes)),
  ].filter(Boolean);
}

// ---------- The keyboard ----------

function listRows() {
  return [...find("task-list").querySelectorAll("button.row")].filter((row) => row.checkVisibility());
}

function moveInList(step) {
  const rows = listRows(), at = rows.indexOf(document.activeElement), open = rows.findIndex((row) => row.dataset.task === getOpenTask());
  const from = at < 0 ? open : at;
  rows[from < 0 ? 0 : Math.min(rows.length - 1, Math.max(0, from + step))]?.focus();
}

document.addEventListener("keydown", (event) => {
  if (!plan || getPage() !== "build" || event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented) return;
  if (event.target.closest("input, textarea, select, [contenteditable], .terminal-panel") || document.querySelector("dialog[open]") || find("open-menu")) return; // the person types, or something lies on top
  const isRow = event.target.matches("#task-list button.row"), steps = { j: 1, k: -1, ...(isRow && { ArrowDown: 1, ArrowUp: -1 }) }; // the arrows scroll the page otherwise
  if (event.key === "Escape" && getOpenTask()) leaveTask();
  else if (event.key in steps) {
    event.preventDefault();
    moveInList(steps[event.key]);
  } else if (event.key === "c" && plan.idea) {
    event.preventDefault(); // or the letter stands in the field
    openForm("task-dialog");
  }
});

// ---------- Rare things behind the three dots, and the buttons ----------

async function shareOutTasks() {
  const row = makeElement("label", "check"), box = makeElement("input");
  box.type = "checkbox";
  row.append(box, "Also deal out those that have a name already. What somebody does right now stays with them");
  if (!await openDialog("Share out the tasks?", "Everybody gets the same number. You can change every one afterwards.", "Share them out", row)) return;
  const said = (await act("tasks/split", { again: box.checked }))?.said;
  if (said) showToast(said);
}

function showDropped() {
  const list = makeElement("ul", "list dropped");
  list.append(...plan.dropped.map((task) => {
    const item = makeElement("li", "row"), words = makeElement("span", "words");
    words.append(makeElement("b", "", task.title), makeElement("span", "detail", task.result));
    const button = makeButton("Open again", async () => {
      list.closest("dialog").close();
      await changeTask(task, { status: "open", result: "" }, "This task is in the plan again.", { status: "dropped", result: task.result });
    });
    button.setAttribute("aria-label", `Open "${task.title}" again`);
    item.append(words, button);
    return item;
  }));
  openDialog("Dropped tasks", "", "", list);
}

PAGE_MENUS.build = () => {
  const { tasks, step, dropped } = plan, agent = getChosenAgent(), free = tasks.filter((task) => getTaskState(task) === "todo");
  return [
    // While a plan for proof or a name is still missing, building can go on already.
    agent && free.length > 0 && ["build", "evidence", "name"].includes(step) && { name: "Build only the next task", icon: "play", work: () => act("start", { what: "build", agent }) },
    hasTeammates() && free.length > 1 && { name: "Share out the tasks", detail: "Each of you gets a fair part", icon: "team", work: shareOutTasks },
    dropped.length > 0 && { name: "Show dropped tasks", icon: "delete", work: showDropped },
  ].filter(Boolean);
};

document.addEventListener("DOMContentLoaded", () => {
  const button = makeButton("New task", () => openForm("task-dialog"));
  button.id = "new-task";
  button.prepend(makeIcon("plus"));
  addToHead("build", button);
});
for (const name of ["all", "mine"]) find(`tasks-${name}`).addEventListener("click", () => showTasksOf(name));

const getShownTask = () => plan.tasks.find((task) => task.id === getOpenTask());
find("task-close").append(makeIcon("close"));
find("task-close").addEventListener("click", leaveTask);
find("task-close").before(Object.assign(makeMore("More about this task", () => listTaskActions(getShownTask())), { id: "task-more" }));
find("task-owner").addEventListener("click", () => {
  const task = getShownTask(), people = [...new Set([...plan.people.map((person) => person.name), task.person].filter(Boolean))];
  openMenu(find("task-owner"), [
    ...people.map((name) => ({ name: describePerson(name), chosen: name === task.person, work: () => giveTaskTo(task, name) })),
    null, { name: "Nobody yet", chosen: !task.person, work: () => giveTaskTo(task, "") },
  ]);
});
find("task-agent").addEventListener("click", () => {
  const task = getShownTask(), agents = plan.agents.filter((agent) => agent.here || !agent.left_out || agent.id === task.agent);
  openMenu(find("task-agent"), [
    { name: "Any agent", detail: "Whoever is free first", chosen: !task.agent, work: () => giveTaskToAgent(task, "") }, null,
    ...agents.map((agent) => ({ name: agent.name, detail: agent.here ? "" : "Not on this laptop", chosen: agent.id === task.agent, work: () => giveTaskToAgent(task, agent.id) })),
  ]);
});

connectForm("task-form", "plan/task", (fields) => ({ title: fields.title.value, done_when: fields.done_when.value, kind: fields.kind.value, by_hand: fields.by_hand.checked }), "The task is in the plan.");
find("push").addEventListener("change", () => act("push", { on: find("push").checked }));
find("reminds").addEventListener("change", () => act("remind", { on: find("reminds").checked }));
