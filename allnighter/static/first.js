// The team's way to first place, and what just happened.

function describePerson(name) {
  return name === plan.me ? "You" : name;
}

// ---------- First place ----------

// Autopilot begins it, with "The whole plan, then keep improving". Then the whole team sees here how it goes.
async function startFirst() {
  const { tokens, decides } = plan.autopilot;
  if (await askPerson("Go for first place?", "Go for it", `Autopilot finishes the plan, compares you with the rivals, and improves your weakest point until you lead in its own estimate. ${describeLimits("win")} Your team sees it, and can join.`)) await savePilot({ on: true, scope: "win", tokens, decides });
}

// What the strongest rivals show us, in at most three lines. The page Score has everything.
function listRivalNews(ranking, leaders) {
  if (!ranking) return [];
  const [title, text] = findBiggestGap(ranking, ranking.judges_said.filter(Boolean)), taken = (leaders?.items || []).filter(({ verdict }) => verdict === "take");
  return [`${title}. ${text}`, ...taken.map(({ feature, who }) => `We take from ${who[0]}: ${feature}`), ...ranking.missing.map((name) => `Strong rivals have this and we don't: ${name}`)].slice(0, 3);
}

function showFirst() {
  const { goal, people, join, old, autopilot: pilot, ranking, rivals } = plan, news = listRivalNews(ranking, plan.leaders_have);
  find("first-join").checked = Boolean(join.hours);
  find("first-join-row").hidden = Boolean(plan.solo) || !plan.has_team;
  find("first").hidden = !goal && !rivals;
  redraw("first-gaps", news, () => news.map((text) => makeElement("li", "", text)));
  find("first-gaps").hidden = !news.length;
  find("first-link").href = ranking ? "#/rank" : "#/research";
  for (const element of [find("first-details"), firstMore]) element.hidden = !goal;
  if (!goal) {
    find("first-title").textContent = "You and your rivals";
    find("first-text").textContent = ranking ? `${ranking.field ? "About place" : "Place"} ${ranking.place.rank} of ${ranking.place.of}. It's an AI's estimate, not the jury's.` : `${rivals === 1 ? "1 rival" : `${formatNumber(rivals)} rivals`} found. Your agents compare you with them as soon as the main path works.`;
    find("first-old").hidden = find("first-button").hidden = true;
    return;
  }
  find("first-title").textContent = { leading: "We lead, in our own estimate", stuck: "The agents are stuck", over: "The race for features is over" }[goal.state] || "On the way to first place";
  find("first-text").textContent = goal.text;
  const inIt = people.filter((person) => person.work.length).map((person) => describePerson(person.name));
  redraw("first-facts", [goal, inIt], () => makeFacts([
    ["Started by", `${describePerson(goal.by)}, ${formatDate(goal.time)}`], ["At work now", inIt.join(", ") || "Nobody"],
    ["Found out so far", goal.findings && `${goal.findings} ${goal.findings === 1 ? "thing" : "things"}`], ["Without a better score", goal.idle > 1 && `${goal.idle} rankings in a row`],
  ]));
  find("first-old").hidden = !old.length;
  find("first-old").textContent = `${old.join(" and ")} must install the new Allnighter first. The old one doesn't see who does what, so two agents would do the same work.`;
  find("first-button").hidden = goal.state === "over" || (pilot.on && pilot.scope === "win");
  find("first-button").disabled = !getChosenAgent();
}

async function stopFirst() {
  if (await askPerson("Stop this for the whole team?", "Stop it for everybody", "Every agent finishes the step that it is doing.")) act("first/stop", {});
}

find("first-button").addEventListener("click", () => startPilot("win"));
const firstMore = makeMore("More about first place", () => [{ name: "Stop it for the whole team", icon: "stop", danger: true, work: stopFirst }]);
find("first-head").append(firstMore);
find("first-join").addEventListener("change", () => act("first/join", { on: find("first-join").checked, hours: 24, tokens: plan.autopilot.tokens }));

// ---------- What agents do, in words ----------

function nameWork({ step, title, what }) {
  return title || STEPS[step.split("-")[0]]?.[0] || what || "in a session of its own"; // "test-user" is one part of the step "test"
}

function describeWork(work) {
  return `${getAgentName(work.agent)}: ${nameWork(work)}`;
}

// "The hackathon's step 'fix'" is its name in our records. People know it by the name on this page.
function nameSteps(text) {
  return text.replace(/The hackathon's step '(\w+)'/, (name, step) => STEPS[step]?.[0] || name);
}

// ---------- What happened ----------

function showEvents() {
  const events = plan.events.slice(0, 4);
  redraw("events", [events, Math.floor(Date.now() / 60000)], () => (events.length ? events.map((event) => {
    const item = makeElement("li", "row"), words = makeElement("div", "words"), link = makeElement("a", "", `${describePerson(event.person)} ${nameSteps(event.text)}`);
    link.href = `#/${event.page}`;
    link.title = link.textContent;
    words.append(link);
    item.append(makeFace(event.person), words, makeElement("span", "when", describeAgo(event.time)));
    return item;
  }) : [makeElement("li", "nobody", "Nothing yet. Finished tasks, checks and decisions appear here.")]));
}
