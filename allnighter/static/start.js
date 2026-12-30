// The first page of the Windows app: choose a project, begin a new one, and see what is missing on this laptop.

const AGENTS_WITH_STEPS = ["claude", "antigravity"]; // one of them is enough

// The reason stands where the person looks: in the open dialog, or on the page.
function sayProblem(text) {
  const place = document.querySelector("dialog[open] .result") || find("open-result");
  for (const result of document.querySelectorAll(".result")) result.textContent = "";
  place.className = "result bad";
  place.textContent = text;
  if (text) place.scrollIntoView({ block: "nearest" });
}

// Each project has an address of its own, so it doesn't know the look of this page.
function goToProject(address, link = "") {
  const theme = localStorage.getItem("theme");
  location.href = address + (link && `&link=${encodeURIComponent(link)}`) + (theme ? `&look=${theme}` : "");
}

async function openProject(folder, startGit = false) {
  sayProblem("");
  document.body.classList.add("opening");
  try {
    const answer = await sendToAllnighter("start/open", { folder, start_git: startGit });
    if (answer.address) return goToProject(answer.address);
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

// A new, a chosen or a copied project: each of them ends in the open project, or says why not.
async function begin(action, data, link = "") {
  if (document.body.classList.contains("opening")) return; // one after another
  sayProblem("");
  document.body.classList.add("opening");
  try {
    const { address, folder } = await sendToAllnighter(`start/${action}`, data);
    if (folder) return openProject(folder);
    if (address) return goToProject(address, link); // the next page reads the link
  } catch (error) {
    sayProblem(error.message);
  }
  document.body.classList.remove("opening");
  refresh(); // the project can be there although GitHub said no
}

// ---------- The projects ----------

// "4 h 51 min left", and the date if that is far away.
function describeTime(deadline) {
  const minutes = Math.floor((deadline - Date.now() / 1000) / 60);
  if (minutes < 0) return "Time is up";
  if (minutes >= 72 * 60) return `Submit by ${formatDate(deadline)}`;
  return minutes >= 60 ? `${Math.floor(minutes / 60)} h ${minutes % 60} min left` : `${minutes} min left`;
}

async function forgetProject(project) {
  try {
    await sendToAllnighter("start/forget", { folder: project.folder });
    showToast(`${project.name} is off this list. Its folder stays.`);
  } catch (error) {
    sayProblem(error.message);
  }
  refresh();
}

// The end of a long path says which folder it is: "...\\hackathons\\kiro\\menu-guard".
function shortenPath(folder) {
  const parts = folder.split(/(?=[\\/])/);
  return parts.length > 4 ? `...${parts.slice(-3).join("")}` : folder;
}

function makeProject(project, index, projects) {
  const row = makeElement("li", "row"), words = makeElement("div", "words"), title = makeElement("div", "project-name");
  title.append(makeElement("b", "", project.name), ...(project.autopilot ? [makeLabel("Autopilot is on", "good", "play")] : []));
  const facts = [project.hackathon, project.idea].filter((text) => text && text !== project.name).join(", ");
  const hasTwin = projects.some((other) => other !== project && other.name === project.name); // two copies of one repository
  words.append(title, makeElement("span", project.exists ? "detail" : "detail tone-warn", project.exists ? [facts || "No hackathon yet", project.deadline && describeTime(project.deadline), hasTwin && shortenPath(project.folder)].filter(Boolean).join(". ") : "Its folder isn't there any more"));
  words.title = project.folder;
  row.append(words);
  if (project.exists) {
    const button = makeButton(project.is_open ? "Go back to it" : "Open", () => openProject(project.folder));
    button.setAttribute("aria-label", `${button.textContent}: ${project.name}`);
    row.append(button);
  }
  row.append(makeMore(`More for ${project.name}`, () => [{ name: "Take off this list", detail: `The folder stays: ${project.folder}`, icon: "close", work: () => forgetProject(project) }]));
  return row;
}

// ---------- The tools ----------

async function useTool(action, tool, said) {
  try {
    await sendToAllnighter(`start/${action}`, { tool: tool.id });
    showToast(said);
  } catch (error) {
    sayProblem(error.message);
  }
}

function makeTool(tool) {
  const row = makeElement("li", "row"), words = makeElement("div", "words"), isReady = tool.state === "ready";
  const [icon, tone, state] = { ready: ["done", "good", "Ready"], missing: ["plus", "muted", "Missing"], "signed out": ["warn", "warn", "Not signed in"] }[tool.state];
  const mark = makeIcon(icon);
  mark.classList.add(`tone-${tone}`);
  words.append(makeElement("b", "", tool.name), makeElement("span", "detail", `${state}. ${isReady && tool.can_open && tool.id !== "gh" ? "If it's new here, open it once to sign in." : tool.why}`));
  row.append(mark, words);
  const addButton = (text, work) => {
    const button = makeButton(text, work);
    button.setAttribute("aria-label", `${text} ${tool.name}`);
    row.append(button);
  };
  if (tool.state === "missing") addButton("Install", () => useTool("install", tool, `A window installs ${tool.name}. It may ask you a question. This page notices when it's done.`));
  else if (tool.can_open && !(tool.id === "gh" && isReady)) addButton(isReady ? "Open" : "Sign in", () => useTool("open-tool", tool, `${tool.name} opens in a window of its own. Close it when you're signed in.`));
  return row;
}

// One agent is enough, and nobody needs the ones that get no steps.
function listMissing(tools) {
  const hasAgent = tools.some((tool) => AGENTS_WITH_STEPS.includes(tool.id) && tool.state === "ready");
  return tools.filter((tool) => tool.state !== "ready" && tool.id !== "codex" && !(hasAgent && AGENTS_WITH_STEPS.includes(tool.id)));
}

// ---------- The page ----------

function showStart({ projects, tools, version, friends }) {
  const missing = listMissing(tools);
  find("new-friends").defaultValue = friends.join(", "); // the browser keeps what the person has typed
  describeGithub();
  find("projects-box").hidden = !projects.length;
  find("projects-empty").hidden = projects.length > 0;
  find("new-project").hidden = !projects.length; // the empty page has this button in the middle
  redraw("projects", [projects, Math.floor(Date.now() / 60000)], () => (projects.length ? shorten("projects", projects.map(makeProject), 8) : []));
  find("tools-box").hidden = !missing.length;
  redraw("tools-missing", missing, () => missing.map(makeTool));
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

// ---------- A new project ----------

// What happens on GitHub is said before the person presses the button, also while the fields for it are folded.
function describeGithub() {
  const { on_github: onGitHub, friends } = find("new-form").elements, names = friends.value.trim();
  friends.disabled = !onGitHub.checked;
  find("new-summary").textContent = !onGitHub.checked ? "Only on this laptop" : names ? `Private on GitHub, and GitHub invites ${names}` : "Private on GitHub, and only for you";
}

function openKind(dialog) {
  find("kind-dialog").close();
  sayProblem("");
  openForm(dialog);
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
  find("new-name-hint").textContent = `Is this its name? Correct it if it isn't. The next page has the link already: ${link}`;
}

for (const [id, work] of [["new-project", () => openForm("kind-dialog")], ["kind-new", () => openKind("new-dialog")], ["kind-join", () => openKind("join-dialog")], ["pick", () => begin("pick", {})], ["tools-all", () => openForm("tools-dialog")]]) {
  find(id).addEventListener("click", work);
}
find("new-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const { name, repository, on_github: onGitHub, friends } = event.target.elements;
  begin("new", { name: name.value, repository: repository.value, on_github: onGitHub.checked, friends: friends.value }, hackathonLink);
});
find("new-name").addEventListener("change", takeLink); // also right before the form is sent
find("new-name").addEventListener("input", (event) => { if (event.inputType === "insertFromPaste") takeLink(); });
find("new-form").addEventListener("input", describeGithub);
find("copy-form").addEventListener("submit", (event) => {
  event.preventDefault();
  begin("copy", { link: event.target.elements.link.value });
});

function changeLook() {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("theme", next);
  document.documentElement.dataset.theme = next;
}

find("page-acts").append(makeMore("More", () => [
  { name: "Tools on this laptop", detail: "Git, GitHub, agents and video", icon: "terminal", work: () => openForm("tools-dialog") },
  document.documentElement.dataset.theme === "dark" ? { name: "Light look", icon: "sun", work: changeLook } : { name: "Dark look", icon: "moon", work: changeLook },
]));
find("projects-empty").append(makeBlank("plan", "What are you building tonight?", "Start with a hackathon, join your team, or open a folder that you have already.", makeButton("New project", () => openForm("kind-dialog"), "main")));
if (location.hash === "#tools") openForm("tools-dialog"); // the page Agents sends people here to install one

async function keepRefreshing() {
  if (!document.hidden) await refresh();
  setTimeout(keepRefreshing, 4000);
}
keepRefreshing();
