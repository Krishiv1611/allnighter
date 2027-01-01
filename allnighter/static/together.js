// What each teammate does right now, on the Overview, and where our changes don't fit together, on top of every page.
// News from another laptop takes about a minute, so each line says how old it is.

const OLD_NEWS = 3 * 60; // seconds. Every minute is normal
const FITTED_IN = 3 * 3600; // seconds in which Autopilot joins the same lines by itself

// The text gets older by itself, without drawing the list again.
function makeAge(time) {
  const age = makeElement("span", "age", describeAgo(time));
  age.dataset.time = time;
  return age;
}

function showAges() {
  for (const age of document.querySelectorAll("[data-time]")) age.textContent = describeAgo(age.dataset.time);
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

// What somebody does right now, in one line.
function describeDoing(person, mate) {
  const [work] = person.work, since = work && `${describeWork(work)}, for ${describeDuration(Date.now() / 1000 - work.since)}`;
  if (person.name === plan.me) return since || (person.doing ? `By hand: ${person.doing}` : "Nothing running");
  if (mate?.state === "no news") return `No news for ${describeDuration(Date.now() / 1000 - Math.max(mate.saved || 0, mate.seen || 0))}${work ? `. Last: ${describeWork(work)}` : ""}`;
  if (person.status === "invited") return "Has to accept GitHub's invitation first";
  if (since) return since;
  if (mate?.text) return nameSteps(mate.text);
  return person.status === "away" ? `Away${person.seen ? `, last seen ${describeAgo(person.seen)}` : ""}` : "Here, nothing running";
}

// Somebody of the team. A click shows which files they changed and what their agent did last.
function makeMate(person, mate) {
  const item = makeElement("li", mate?.state || ""), words = makeElement("span", "words"), name = makeElement("b", "", person.name === plan.me ? "You" : person.name);
  words.append(name, makeElement("span", "detail doing", describeDoing(person, mate)));
  if (mate?.state === "stopped") name.after(makeLabel("stopped", "warn"));
  const hasMore = mate && (mate.files.length || mate.last), row = makeElement(hasMore ? "summary" : "div", "mate");
  row.append(makeFace(person.name), words);
  if (!hasMore) item.append(row);
  else {
    const details = makeElement("details"), more = makeElement("p", "detail more-words");
    if (mate.last) more.append(`Their agent ${mate.last}. `);
    if (mate.files.length) more.append(`Changed, and you don't have it yet: ${mate.files.join(", ")}${mate.more ? ` and ${mate.more} more` : ""}. `);
    if (mate.saved) more.append("Saved ", makeAge(mate.saved), ".");
    details.append(row, more);
    item.append(details);
  }
  if (mate?.task) item.append(makeButton("Go on with it", (button) => goOnWith(mate, button)));
  return item;
}

function showTogether() {
  const { teammates, news, shares } = plan.together, minute = Math.floor(Date.now() / 60000);
  const clashes = plan.together.clashes.filter(({ saved }) => !plan.autopilot.on || Date.now() / 1000 - saved > FITTED_IN); // Autopilot's agents hear about it with their next step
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
  const age = Date.now() / 1000 - news;
  find("together-old").textContent = plan.has_team && news && age > OLD_NEWS ? `No contact with GitHub for ${describeDuration(age)}. What you see here can be old.` : "";
  find("together").hidden = Boolean(plan.solo) || (!clashes.length && !find("together-old").textContent);

  find("mates-block").hidden = !hasTeammates();
  redraw("mates", [teammates, plan.people, minute], () => plan.people.filter(({ name }) => name !== plan.me).map((person) => makeMate(person, teammates.find(({ name }) => name === person.name))));
  const doing = plan.people.find(({ name }) => name === plan.me)?.doing || "";
  find("doing-open").textContent = doing ? `Your status: ${doing}` : "Set your status"; // your own row isn't in the list
  find("doing-clear").hidden = !doing;
  showAges();
}

connectForm("doing-form", "plan/doing", (fields) => ({ text: fields.text.value }), "Your team sees it in about a minute. It ends by itself after 4 hours.");
find("doing-open").addEventListener("click", () => openForm("doing-dialog"));
find("doing-clear").addEventListener("click", async () => {
  if (await act("doing", { text: "" })) find("doing-dialog").close();
});
find("shares").addEventListener("change", () => act("quiet", { on: find("shares").checked }));
