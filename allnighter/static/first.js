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

function showFirst() {
  const { goal, people, join, old, autopilot: pilot } = plan;
  find("first-join").checked = Boolean(join.hours);
  find("first-join-row").hidden = Boolean(plan.solo) || !plan.has_team;
  find("first").hidden = !goal;
  if (!goal) return;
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
find("first-head").append(makeMore("More about first place", () => [{ name: "Stop it for the whole team", icon: "stop", danger: true, work: stopFirst }]));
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
