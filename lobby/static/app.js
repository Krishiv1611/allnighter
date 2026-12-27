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
  handoff: "picked up the handoff",
};

let chosenAgent = "codex";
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

function showProof(tests) {
  const proven = tests.filter((test) => test.status === "Proven").length;
  if (tests.length === 0) {
    find("proof-title").textContent = "No tests have run yet";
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
    rows.push(makeElement("li", "none", "Until a test runs, everything an agent says is only a claim."));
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
  const item = makeElement("li", event.kind === "handoff" ? "handoff-step" : "");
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

  if (event.kind !== "handoff") {
    const isCode = event.kind === "command" || event.kind === "edit";
    const text = makeElement("div", event.text.length > 300 ? "text long" : "text");
    text.append(makeElement(isCode ? "code" : "span", "", event.text));
    item.append(text);
  }
  if (event.output) item.append(makeOutput(event));
  return item;
}

function showCommand() {
  find("command").textContent = `lobby continue ${chosenAgent}`;
  for (const button of find("agents").children) {
    button.setAttribute("aria-pressed", button.dataset.agent === chosenAgent);
  }
}

function showAgents(agents) {
  if (find("agents").children.length === 0) {
    for (const agent of agents) {
      const button = makeElement("button", "", agent.name);
      button.type = "button";
      button.dataset.agent = agent.id;
      button.addEventListener("click", () => {
        chosenAgent = agent.id;
        showCommand();
      });
      find("agents").append(button);
    }
  }
  showCommand();
}

function showProject(project) {
  const isEmpty = project.timeline.length === 0;
  document.title = `${project.name} - Lobby`;
  find("project-name").textContent = project.name;
  find("empty").hidden = !isEmpty;
  find("content").hidden = isEmpty;
  if (isEmpty) return;

  showGoal(project.requests);
  showProof(project.tests);
  find("timeline").replaceChildren(...project.timeline.map(makeTimelineItem));
  showAgents(project.agents);
  find("handoff").textContent = project.handoff;
}

async function refresh() {
  try {
    const response = await fetch("/api/project");
    if (!response.ok) throw new Error(`The server answered ${response.status}`);
    const answer = await response.text();
    if (answer !== lastAnswer) { // only redraw when something changed
      showProject(JSON.parse(answer));
      lastAnswer = answer;
    }
    find("connection").textContent = "Up to date";
    find("connection").className = "connection";
  } catch (error) {
    find("connection").textContent = "Lobby stopped. Run: lobby open";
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
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
keepRefreshing();
