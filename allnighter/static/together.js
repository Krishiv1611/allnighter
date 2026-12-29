// The strip on top of every page: what each teammate does right now, and where our changes don't fit together.
// News from another laptop takes about a minute, so each line says how old it is.

const OLD_NEWS = 3 * 60; // seconds. Every minute is normal
const STATES = { working: "working", here: "here", away: "away", stopped: "stopped", invited: "invited", "no news": "no news" };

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
  return work ? describeWork(work) : nameSteps(mate.text);
}

// "The hackathon's step 'fix'" is its name in our records. People know it by the name on this page.
function nameSteps(text) {
  return text.replace(/The hackathon's step '(\w+)'/, (name, step) => STEPS[step]?.[0] || name);
}

// What the teammate's agent did last on this task: "edited menu.py", 2 min ago.
function addLast(element, holder) {
  const [person, agent] = holder.split("/");
  const mate = plan.together.teammates.find((one) => one.name === person && one.agent === agent && one.last);
  if (mate) element.append(`. It ${mate.last} `, makeAge(mate.saved));
}

async function goOnWith(mate, button) {
  const agent = getChosenAgent();
  if (!agent) return tellPerson("Install an agent on this laptop first. The page Agents says what to do.");
  const count = mate.files.length + mate.more;
  const what = `${getAgentName(agent)} begins where ${mate.name}'s ${getAgentName(mate.agent)} stopped${mate.saved ? `, with what was saved ${describeAgo(mate.saved)}` : ""}${count ? ` (${count} changed ${count === 1 ? "file" : "files"})` : ""}.`;
  if (!await askPerson(`Go on with ${mate.name}'s work: ${nameSteps(mate.goal)}?`, "Go on with it", `${what} It works in a new folder beside this project, so your own files stay as they are. When it works and its tests pass, the agent joins it into the team's code. The others see that you have it.`)) return;
  await waitWith(button, "Getting it...", () => openAgent({ agent, person: mate.name, continue_task: mate.task }));
}

async function fitIn(clash) {
  const agent = getChosenAgent();
  if (!agent) return tellPerson("Install an agent on this laptop first. The page Agents says what to do.");
  if (await act("talk", { text: clash.wish, page: getPage(), agent })) openTalk(true); // there the person sees what it does
}

function goBackTo(folder, button) {
  const agent = getChosenAgent();
  if (!agent) return tellPerson("Install an agent on this laptop first. The page Agents says what to do.");
  return waitWith(button, "Opening it...", () => openAgent({ agent, folder }));
}

async function waitWith(button, text, work) {
  const before = button.textContent;
  button.disabled = true;
  button.textContent = text;
  await work();
  button.disabled = false;
  button.textContent = before;
}

function makeMate(mate) {
  const item = makeElement("li", mate.state);
  const details = makeElement("details");
  const summary = makeElement("summary");
  // The first line says who and when, the second line what. A long text is cut there, and whole after a click.
  const files = mate.files.join(", ") + (mate.more ? ` and ${mate.more} more` : ""), time = mate.saved || mate.seen;
  summary.append(makeElement("b", "", mate.name), makeElement("span", `status ${mate.state}`, STATES[mate.state]), makeElement("span", "files", files), ...(time ? [makeAge(time)] : []), makeElement("span", "words", describeMate(mate)));
  const facts = [
    mate.last && `Their agent ${mate.last}.`,
    mate.files.length ? "These files have changes that you don't have yet." : mate.shares ? "No changes that you don't have." : "They don't show what they change.",
    mate.state === "invited" && "They have to accept GitHub's invitation first.",
  ];
  details.append(summary, makeElement("p", "detail", facts.filter(Boolean).join(" ")));
  item.append(details);
  if (mate.task) item.append(makeButton("Go on with it", (button) => goOnWith(mate, button)));
  return item;
}

function showTogether() {
  const { teammates, clashes, news, shares } = plan.together;
  find("together").hidden = Boolean(plan.solo) || !teammates.length;
  find("shares-row").hidden = !plan.has_team;
  find("shares").checked = shares;
  const isAskedFor = (clash) => plan.talk.some((message) => message.text === clash.wish && message.state === "working");
  redraw("clashes", [clashes, clashes.map(isAskedFor)], () => clashes.map((clash) => {
    const item = makeElement("li"), words = makeElement("div", "", `${clash.text} `);
    words.append(makeAge(clash.saved), ...(isAskedFor(clash) ? [" Your agent is on it."] : []));
    item.append(words);
    if (clash.wish && !isAskedFor(clash)) item.append(makeButton("Let my agent fit it in", (button) => waitWith(button, "Asking...", () => fitIn(clash))));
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
