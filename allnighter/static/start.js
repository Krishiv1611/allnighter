// The first page of the Windows app: choose a project, and see what is missing on this laptop.

// The person may have scrolled down to the button that didn't work.
function sayProblem(text) {
  find("open-result").textContent = text;
  if (text) find("open-result").scrollIntoView({ block: "center" });
}

async function openProject(folder, startGit = false) {
  sayProblem("");
  document.body.classList.add("opening");
  try {
    const answer = await sendToAllnighter("start/open", { folder, start_git: startGit });
    if (answer.address) {
      location.href = answer.address;
      return;
    }
    if (await askPerson(`"${answer.needs_git}" isn't a Git project yet. Start one in it?`, "Start a Git project", "Allnighter needs that to save your work step by step. Your files stay as they are.")) {
      await openProject(folder, true);
      return;
    }
  } catch (error) {
    sayProblem(error.message);
  }
  document.body.classList.remove("opening");
  refresh();
}

// The end of a long path says which folder it is: "...\\hackathons\\kiro\\menu-guard".
function shortenPath(folder) {
  const parts = folder.split(/(?=[\\/])/);
  return parts.length > 4 ? `...${parts.slice(-3).join("")}` : folder;
}

function makeProject(project, index) {
  const item = makeElement("li");
  const words = makeElement("div"), folder = makeElement("p", "detail", project.exists ? shortenPath(project.folder) : `${project.folder} doesn't exist any more.`);
  folder.title = project.folder;
  const name = makeElement("h3", "", project.name);
  if (project.autopilot) name.append(" ", makeElement("span", "status working", "Autopilot on"));
  words.append(name, folder);
  const facts = makeElement("div");
  facts.append(makeElement("p", "", [project.idea, project.hackathon].filter(Boolean).join(", ")), makeElement("p", "detail", project.deadline && `Submit by ${formatDate(project.deadline)}`));
  const buttons = makeElement("div", "buttons");
  if (project.exists) buttons.append(makeButton(project.is_open ? "Go back to it" : "Open", () => openProject(project.folder), index ? "" : "main")); // the newest one is most likely the next one
  buttons.append(makeButton("Take off this list", async () => {
    try {
      await sendToAllnighter("start/forget", { folder: project.folder });
    } catch (error) {
      sayProblem(error.message);
    }
    refresh();
  }, "quiet"));
  item.append(words, facts, buttons);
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
  redraw("projects", projects, () => (projects.length ? shorten("projects", projects.map(makeProject), 4) : [makeElement("li", "nobody", "No project yet. Start a hackathon below, and it appears here.")]));
  find("new-button").className = projects.length ? "" : "main";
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
async function begin(action, data, link = "") {
  if (document.body.classList.contains("opening")) return; // one after another
  sayProblem("");
  document.body.classList.add("opening");
  try {
    const { address, folder } = await sendToAllnighter(`start/${action}`, data);
    if (folder) return openProject(folder);
    if (address) {
      location.href = address + (link && `&link=${encodeURIComponent(link)}`); // the next page reads it
      return;
    }
  } catch (error) {
    sayProblem(error.message);
  }
  document.body.classList.remove("opening");
}

const GENERIC = /^(www|events?|hackathons?|hacks?|competitions?|challenges?|compete|overview|rules|details|home|register|index.*)$/i;

// "https://kiro-hack.devpost.com/rules" is probably about "Kiro Hack". The person sees this name, and can correct it.
function guessName(link) {
  const { hostname, pathname } = new URL(link);
  const host = hostname.split(".").filter((part) => !GENERIC.test(part));
  const path = pathname.split("/").filter((part) => /[a-z]{3}/i.test(part) && !GENERIC.test(part));
  return (host.length > 2 ? host[0] : path.at(-1) || host[0]).replace(/[-_]+/g, " ").replace(/(^| )[a-z]/g, (letter) => letter.toUpperCase());
}

let hackathonLink = "";
function takeLink() {
  const field = find("new-name"), text = field.value.trim();
  if (!/^(https?:\/\/|www\.)\S+$|^\S+\.[a-z]{2,}\/\S*$/i.test(text)) return;
  const link = /^https?:/i.test(text) ? text : `https://${text}`;
  try {
    field.value = guessName(link);
  } catch {
    return; // no address at all, and Python says what is wrong
  }
  hackathonLink = link;
  find("new-name-hint").textContent = `Is this its name? Correct it if it isn't. The next page already has the link: ${link}`;
}

find("pick").addEventListener("click", () => begin("pick", {}));
find("new-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const { name, repository, on_github: onGitHub, friends } = event.target.elements;
  begin("new", { name: name.value, repository: repository.value, on_github: onGitHub.checked, friends: friends.value }, hackathonLink);
});
find("new-name").addEventListener("change", takeLink); // also right before the form is sent
find("new-name").addEventListener("input", (event) => { if (event.inputType === "insertFromPaste") takeLink(); });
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
