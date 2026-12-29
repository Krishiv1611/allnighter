// The strip on top of every page: what each teammate does right now, and where our changes don't fit together.
// News from another laptop takes about a minute, so each line says how old it is.

const OLD_NEWS = 3 * 60; // seconds. Every minute is normal
const STATES = { working: "working", here: "here", away: "away", stopped: "stopped", invited: "invited", "no news": "no news" };
const openMates = new Set(); // remembers whose details the person opened

// The text gets older by itself, without drawing the list again.
function makeAge(time) {
  const age = makeElement("span", "age", describeAgo(time));
  age.dataset.time = time;
  return age;
}

function showAges() {
  for (const age of document.querySelectorAll("[data-time]")) age.textContent = describeAgo(age.dataset.time);
}

function describeMate(mate) {
  const [work] = plan.people.find((person) => person.name === mate.name)?.work || [];
  return work ? describeWork(work) : mate.text;
}

// What the teammate's agent did last on this task: "edited menu.py", 2 min ago.
function addLast(element, holder) {
  const [person, agent] = holder.split("/");
  const mate = plan.together.teammates.find((one) => one.name === person && one.agent === agent && one.last);
  if (mate) element.append(`. It ${mate.last} `, makeAge(mate.saved));
}

async function goOnWith(mate, button) {
  const agent = getChosenAgent();
  if (!agent) return alert("Install an agent on this laptop first, on the page Agents.");
  if (!confirm(`Go on with what ${mate.name} left unfinished? It opens in a folder of its own, and the others see that you have it.`)) return;
  button.disabled = true;
  button.textContent = "Getting it...";
  await openAgent({ agent, person: mate.name, continue_task: mate.task });
  button.disabled = false;
  button.textContent = "Go on with it";
}

function makeMate(mate) {
  const item = makeElement("li", mate.state);
  const details = makeElement("details");
  const summary = makeElement("summary");
  summary.append(makeElement("b", "", mate.name), makeElement("span", `status ${mate.state}`, STATES[mate.state]), makeElement("span", "words", describeMate(mate)));
  if (mate.files.length) summary.append(makeElement("span", "files", mate.files.join(", ") + (mate.more ? ` and ${mate.more} more` : "")));
  const time = mate.saved || mate.seen;
  if (time) summary.append(makeAge(time));
  const facts = [
    mate.last && `Their agent ${mate.last}.`,
    mate.files.length ? "These files have changes that you don't have yet." : mate.shares ? "No changes that you don't have." : "They don't show what they change.",
    mate.state === "invited" && "They have to accept GitHub's invitation first.",
  ];
  details.append(summary, makeElement("p", "detail", facts.filter(Boolean).join(" ")));
  details.open = openMates.has(mate.name);
  details.addEventListener("toggle", () => openMates[details.open ? "add" : "delete"](mate.name));
  item.append(details);
  if (mate.task) item.append(makeButton("Go on with it", (button) => goOnWith(mate, button)));
  return item;
}

function showTogether() {
  const { teammates, clashes, news, shares } = plan.together;
  find("together").hidden = Boolean(plan.solo) || !teammates.length;
  find("shares-row").hidden = !plan.has_team;
  find("shares").checked = shares;
  redraw("clashes", clashes, () => clashes.map((clash) => {
    const item = makeElement("li", "", `${clash.text} `);
    item.append(makeAge(clash.saved));
    return item;
  }));
  redraw("mates", [teammates, plan.people.map((person) => person.work)], () => teammates.map(makeMate));
  const doing = plan.people[0].doing;
  find("doing-title").textContent = doing ? `You: ${doing}` : "What are you doing by hand?";
  find("doing-clear").hidden = !doing;
  const age = Date.now() / 1000 - news;
  find("together-old").textContent = plan.has_team && news && age > OLD_NEWS ? `No contact with GitHub for ${describeDuration(age)}. What you see here can be old.` : "";
  showAges();
}

connectForm("doing-form", "plan/doing", (fields) => ({ text: fields.text.value }), "Your team sees it in about a minute. It ends by itself after 4 hours.");
find("doing-clear").addEventListener("click", () => act("doing", { text: "" }));
find("shares").addEventListener("change", () => act("quiet", { on: find("shares").checked }));
