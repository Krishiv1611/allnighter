// The page "Agents": what each agent did in this project, and what is proven.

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
  details.id = `output-${event.id}`; // so that it stays open
  details.append(makeElement("summary", "", "Output"), makeElement("pre", "", event.output));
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

function describeAgent(agent) {
  if (agent.left_out && !agent.here) return "Left out for now: it found far fewer mistakes than the others in our tests, so it gets no steps.";
  if (agent.last_heard) {
    const time = new Date(agent.last_heard * 1000);
    const day = time.toDateString() === new Date().toDateString() ? "" : `${time.toLocaleDateString()} `;
    return `Connected, last heard ${day}${time.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
  }
  if (!agent.here) return "Not on this laptop. Allnighter's first page can install it, or you do it from its own website.";
  if (agent.id === "codex") return "Nothing received yet. Open it, trust the folder, type /hooks and approve Allnighter.";
  return "Nothing received yet. Open it and send a message.";
}

const ROLE_TEXTS = { builder: "Builder: writes code", reviewer: "Reviewer: checks, can't edit" };

function makeRoleMenu(agent, roles) {
  const menu = makeElement("select");
  menu.setAttribute("aria-label", `Role of ${agent.name}`);
  for (const role of roles) {
    const name = role.name[0].toUpperCase() + role.name.slice(1);
    menu.append(makeOption(role.name, ROLE_TEXTS[role.name] || (role.can_edit ? name : `${name}: can't edit`), agent.role === role.name));
  }
  menu.addEventListener("change", async () => {
    try {
      await sendToAllnighter("role", { agent: agent.id, role: menu.value });
    } catch (error) {
      menu.value = agent.role; // what still counts
      tellPerson(error.message);
    }
    refreshHere();
  });
  return menu;
}

function showAgents(agents, roles) {
  redraw("agents", [agents, roles], () => agents.map((agent) => {
    const row = makeElement("li");
    row.append(
      makeElement("b", "", agent.name),
      makeElement("span", agent.last_heard ? "detail connected" : "detail", describeAgent(agent)),
      ...(agent.here ? [makeButton("Open", () => openAgent({ agent: agent.id }))] : []),
      makeRoleMenu(agent, roles),
    );
    return row;
  }));
}

function showTeam(team) {
  find("team").hidden = team === null;
  if (team === null) return;
  const time = team.last_saved ? new Date(team.last_saved * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : null;
  const saved = time ? `last saved ${time}` : "nothing saved yet";
  const isGits = /\b(fatal|error|remote):/i.test(team.problem); // Git's own words help only whoever knows Git
  redraw("team", team, () => {
    if (!team.problem) return [`Team ${team.repository}: ${saved}`];
    if (!isGits) return [`Team: not up to date. ${team.problem}`];
    const more = makeElement("details");
    more.append(makeElement("summary", "", "What Git said"), makeElement("p", "detail", team.problem));
    return ["Team: not up to date. This laptop couldn't reach the team's repository on GitHub. Check the internet, and that you may still open it. Allnighter tries again by itself.", more];
  });
  find("team").className = team.problem ? "careful" : "hint";
}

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
  showAgents(project.agents, project.roles);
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
  redraw("timeline", task.timeline, () => shorten("timeline", task.timeline.map(makeTimelineItem), 8));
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
