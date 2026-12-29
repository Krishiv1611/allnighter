// Which model and how much effort each agent uses: for each kind of work, and for single steps.

let models = null; // asked for once, because the agents' programs need some seconds to list them
const EFFORTS = { low: "Low", medium: "Medium", high: "High", xhigh: "Extra high", max: "Maximum" };
const OTHER = "?"; // no model has this name

async function showModels() {
  if (getPage() !== "agents" || models) return;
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
    part.append(makeElement("h4", "", stage.name), ...stage.steps.map((step) => {
      const row = makeElement("div", "step-model");
      row.append(makeElement("b", "", step.name), ...models.agents.map((agent) => makeChoice(agent, step)));
      return row;
    }));
    return part;
  }));
}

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
