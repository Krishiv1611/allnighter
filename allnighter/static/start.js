// The first page of the Windows app: choose a project, and see what is missing on this laptop.

const COLOURS = ["rules", "idea", "build", "proof", "video", "submit"]; // each project keeps the colour of its place in the list

async function openProject(folder, startGit = false) {
  find("open-result").textContent = "";
  document.body.classList.add("opening");
  try {
    const answer = await sendToAllnighter("start/open", { folder, start_git: startGit });
    if (answer.address) {
      location.href = answer.address;
      return;
    }
    if (confirm(`"${answer.needs_git}" isn't a Git project yet. Start one in it? Allnighter needs that to save your work step by step. Your files stay as they are.`)) {
      await openProject(folder, true);
      return;
    }
  } catch (error) {
    find("open-result").textContent = error.message;
    window.scrollTo(0, 0);
  }
  document.body.classList.remove("opening");
  refresh();
}

function makeProject(project, index) {
  const item = makeElement("li", "project-card");
  item.dataset.stage = COLOURS[index % COLOURS.length];
  const facts = [project.idea, project.hackathon, project.deadline && `Submit by ${formatTime(project.deadline, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`].filter(Boolean);
  item.append(makeElement("h3", "vinyl", project.name), ...facts.map((text) => makeElement("p", "", text)), makeElement("p", "detail", project.exists ? project.folder : `${project.folder} doesn't exist any more.`));
  const buttons = makeElement("div", "inline");
  if (project.exists) buttons.append(makeButton(project.is_open ? "Go back to it" : "Open", () => openProject(project.folder), "main"));
  buttons.append(makeButton("Take off this list", async () => {
    try {
      await sendToAllnighter("start/forget", { folder: project.folder });
    } catch (error) {
      find("open-result").textContent = error.message;
    }
    refresh();
  }, "quiet"));
  item.append(buttons);
  return item;
}

function makeTool(tool) {
  const item = makeElement("li");
  const states = { ready: ["working", "Ready"], missing: ["invited", "Missing"], "signed out": ["Outdated", "Not signed in"] };
  const [style, text] = states[tool.state];
  const words = makeElement("div");
  words.append(makeElement("b", "", tool.name), makeElement("span", `status ${style}`, text), makeElement("span", "detail", tool.state === "ready" && tool.can_open && tool.id !== "gh" ? "If it's new here, open it once to sign in." : tool.why));
  item.append(words);
  const press = (action, said) => async () => {
    try {
      await sendToAllnighter(`start/${action}`, { tool: tool.id });
      find("tools-result").textContent = said;
    } catch (error) {
      find("tools-result").textContent = error.message;
    }
  };
  const addButton = (text, ...rest) => {
    const button = makeButton(text, ...rest);
    button.setAttribute("aria-label", `${text} ${tool.name}`);
    item.append(button);
  };
  if (tool.state === "missing") addButton("Install", press("install", `A window installs ${tool.name}. It may ask you a question. This page notices when it's done.`));
  else if (tool.can_open && !(tool.id === "gh" && tool.state === "ready")) addButton(tool.state === "ready" ? "Open" : "Sign in", press("open-tool", `${tool.name} opens in a window of its own. Close it when you're signed in.`), "quiet");
  return item;
}

function showStart({ projects, tools, version, friends }) {
  find("new-friends").defaultValue = friends.join(", "); // the browser keeps what the person has typed
  redraw("projects", projects, () => (projects.length ? projects.map(makeProject) : [makeElement("li", "nobody", "No project yet. The ones that you open appear here.")]));
  const agents = tools.filter((tool) => ["claude", "codex", "antigravity"].includes(tool.id) && tool.state === "ready");
  const missing = tools.filter((tool) => tool.state !== "ready" && !["claude", "codex", "antigravity"].includes(tool.id));
  find("tools-text").textContent = !agents.length ? "Install at least one agent. It does the work."
    : missing.length ? `You can start. Still open: ${missing.map((tool) => tool.name).join(", ")}.` : "Everything is here.";
  redraw("tools", tools, () => tools.map(makeTool));
  find("version").textContent = `Allnighter ${version}`;
}

const CLOSED = "Allnighter was closed. Start it again from the Start menu.";

async function refresh() {
  const response = await fetch("/api/start").catch(() => null);
  if (!response) {
    find("open-result").textContent = CLOSED;
    return;
  }
  if (find("open-result").textContent === CLOSED) find("open-result").textContent = ""; // it's back
  if (response.ok) showStart(await response.json());
}

// A new, a chosen or a copied project: each of them ends in the open project, or says why not.
async function begin(action, data) {
  if (document.body.classList.contains("opening")) return; // one after another
  find("open-result").textContent = "";
  document.body.classList.add("opening");
  try {
    const { address, folder } = await sendToAllnighter(`start/${action}`, data);
    if (folder) return openProject(folder);
    if (address) {
      location.href = address;
      return;
    }
  } catch (error) {
    find("open-result").textContent = error.message;
  }
  document.body.classList.remove("opening");
}

find("pick").addEventListener("click", () => begin("pick", {}));
find("new-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const { name, repository, on_github: onGitHub, friends } = event.target.elements;
  begin("new", { name: name.value, repository: repository.value, on_github: onGitHub.checked, friends: friends.value });
});
find("new-form").elements.on_github.addEventListener("change", (event) => {
  find("new-friends").disabled = !event.target.checked;
});
find("copy-form").addEventListener("submit", (event) => {
  event.preventDefault();
  begin("copy", { link: event.target.elements.link.value });
});

async function keepRefreshing() {
  if (!document.hidden) await refresh();
  setTimeout(keepRefreshing, 4000);
}
keepRefreshing();
