// The page "Settings", with the models: which one, and how much effort, each agent uses for each kind of work and for single steps.

// ---------- The short boxes ----------

function showSettings() {
  const { repository, solo, has_team: hasTeam, installed, autopilot: pilot, lessons } = plan;
  find("autopilot-text").textContent = `${pilot.on ? "It's on." : "It's off."} ${describeLimits(pilot.scope)}`;
  find("autopilot-change").hidden = typeof openPilotSettings !== "function";
  find("repository-name").textContent = repository || "This project is only on this laptop";
  find("repository-detail").textContent = repository ? "The project's repository" : "Your teammates need it on GitHub before they can join.";
  find("repository-open").textContent = repository ? "Rename" : "Create it on GitHub";

  find("solo").hidden = !solo && !hasTeam && installed.length < 2; // the question on the page People asks the same
  find("solo-text").textContent = solo ? `You work alone with ${getAgentName(solo)}. Your other agents get no work here.`
    : hasTeam ? "This project is shared with a team. To work alone, first leave the team in a terminal: allnighter team off"
    : "The plan gets smaller, nobody has to vote, and only the agent that you choose works.";
  redraw("solo-buttons", [solo, hasTeam, installed], () => (hasTeam ? [] : solo ? [makeButton("Work with a team", leaveSolo)]
    : installed.map((agent) => makeButton(`Work alone with ${getAgentName(agent)}`, () => act("solo", { on: true, agent })))));
  redraw("learned", lessons, () => (lessons.length ? shorten("learned", makeItems(lessons), 3) : [makeElement("li", "nobody", "Nothing yet. After this hackathon, write down what you would do differently.")]));
}

function showRoles() {
  const own = plan.roles.filter((role) => !["builder", "reviewer"].includes(role.name));
  redraw("roles", own, () => (own.length ? own.map((role) => {
    const row = makeElement("li", "row"), words = makeElement("div", "words");
    words.append(makeElement("b", "", role.name), makeElement("span", "detail", role.can_edit ? role.text : `${role.text} It can't edit files.`));
    row.append(words, makeButton("Remove", async () => {
      if (await askPerson(`Remove the role "${role.name}" for the whole team?`, "Remove the role")) act("role/remove", { name: role.name });
    }, "quiet"));
    return row;
  }) : [makeElement("li", "nobody", "None yet. An agent is a builder, or a reviewer that can't edit files.")]));
}

find("autopilot-change").addEventListener("click", () => openPilotSettings());
find("repository-open").addEventListener("click", openRepository);
find("role-open").addEventListener("click", () => openForm("role-dialog"));
find("learn-open").addEventListener("click", () => openForm("learn-dialog"));
connectForm("role-form", "plan/role", (fields) => ({ name: fields.name.value, text: fields.text.value, can_edit: fields.can_edit.checked }), "Saved. Give it to an agent on the page Agents.");
connectForm("learn-form", "plan/learn", (fields) => ({ text: fields.text.value }), "Saved. Your next hackathon starts with it.");

// The other pages and the first page of the Windows app have addresses of their own, so they don't know the look.
find("all-projects").addEventListener("click", () => {
  const address = new URL(find("all-projects").href);
  address.searchParams.set("look", document.documentElement.dataset.theme);
  find("all-projects").href = address;
});

// ---------- Models and effort ----------

let models = null; // asked for once, because the agents' programs need some seconds to list them
const EFFORTS = { low: "Low", medium: "Medium", high: "High", xhigh: "Extra high", max: "Maximum" };
const OTHER = "?"; // no model has this name

async function showModels() {
  if (models || !find("models-box").open) return;
  models = { kinds: [], agents: [] };
  try {
    models = JSON.parse(await ask("/api/models"));
  } catch (error) {
    models = null; // the next refresh tries again
    return;
  }
  drawModels();
}

function drawModels() {
  find("step-models-box").hidden = !models.agents.length;
  if (!models.agents.length) return find("models").replaceChildren(makeElement("p", "hint", "No agent is installed on this laptop yet."));
  find("models").replaceChildren(...models.kinds.map((kind) => {
    const part = makeElement("section");
    part.append(makeElement("h3", "", kind.name), makeElement("p", "detail", kind.text), ...models.agents.map((agent) => makeChoice(agent, kind)));
    return part;
  }));
  drawStepModels();
}

function drawStepModels() {
  find("step-models").replaceChildren(...models.stages.map((stage) => {
    const part = makeElement("section");
    part.append(makeElement("h3", "", stage.name), ...stage.steps.map((step) => {
      const row = makeElement("div", "step-model");
      row.append(makeElement("b", "", step.name), ...models.agents.map((agent) => makeChoice(agent, step)));
      return row;
    }));
    return part;
  }));
}

find("models-box").addEventListener("toggle", showModels);

// What counts for a step until the person chooses something for it: their choice for its kind of work, or our default.
function getBefore(agent, kind) {
  return { ...agent.defaults[kind.kind || kind.id], ...(kind.kind && agent.chosen[kind.kind]) };
}

function makeChoice(agent, kind, said = "", isBad = false) {
  const row = makeElement("div", "choice");
  const [chosen, defaults] = [agent.chosen[kind.id], getBefore(agent, kind)];
  const result = makeElement("p", isBad ? "result bad" : "result", said);
  result.setAttribute("role", "status");

  const names = Object.fromEntries(agent.models.map(({ id, name }) => [id, name]));
  const listed = Object.entries({ ...(chosen.model && { [chosen.model]: chosen.model }), ...names });
  const usual = defaults.model ? names[defaults.model] || defaults.model : agent.models.find((model) => model.default)?.name;
  const menus = {
    model: [["", usual ? `Default: ${usual}` : "Default"], ...listed, [OTHER, "Another one..."]],
    effort: [["", defaults.effort ? `Default: ${EFFORTS[defaults.effort].toLowerCase()}` : "Default"], ...agent.efforts.map((effort) => [effort, EFFORTS[effort]])],
  };

  async function choose(name, value) {
    if (value === OTHER) value = await askForText(`The model's name, as ${agent.name} knows it`, "Try this model") || chosen[name] || "";
    const next = { ...chosen, [name]: value };
    for (const menu of row.querySelectorAll("select")) menu.disabled = true;
    result.className = "result";
    result.textContent = next.model || next.effort ? `${agent.name} is trying it. This can take half a minute.` : "Saving...";
    let newRow; // its menus show what counts now
    try {
      const { said } = await sendToAllnighter("plan/model", { agent: agent.id, kind: kind.id, ...next });
      agent.chosen[kind.id] = Object.fromEntries(Object.entries(next).filter(([, value]) => value));
      newRow = makeChoice(agent, kind, said);
    } catch (error) {
      newRow = makeChoice(agent, kind, error.message, true);
    }
    row.replaceWith(newRow);
    if (!kind.kind) drawStepModels(); // their defaults show what counts for them now
    newRow.querySelector(name === "model" ? "label select" : "label + label select").focus(); // people who use the keyboard stay at their place
  }

  row.append(makeElement("b", "", agent.name));
  for (const [name, options] of Object.entries(menus)) {
    const label = makeElement("label", "", name === "model" ? "Model" : "Effort");
    label.append(makeMenu(`${name === "model" ? "Model" : "Effort"} of ${agent.name}: ${kind.name}`, options, chosen[name], (value) => choose(name, value)));
    label.classList.toggle("own", Boolean(chosen[name]));
    row.append(label);
  }
  row.append(result);
  return row;
}
