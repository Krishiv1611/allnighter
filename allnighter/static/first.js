// The team's way to first place, what everybody does right now, and what just happened.

function describePerson(name) {
  return name === plan.me ? "You" : name;
}

// ---------- First place ----------

// Autopilot begins it, with "Everything, until we lead". Then the whole team sees here how it goes.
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

find("first-button").addEventListener("click", () => startPilot("win"));
find("first-stop").addEventListener("click", async () => {
  if (await askPerson("Stop this for the whole team?", "Stop it for everybody", "Every agent finishes the step that it is doing.")) act("first/stop", {});
});
find("first-join").addEventListener("change", () => act("first/join", { on: find("first-join").checked, hours: 24, tokens: plan.autopilot.tokens }));

// ---------- The team, right now ----------

function nameWork({ step, title, what }) {
  return title || STEPS[step.split("-")[0]]?.[0] || what || "in a session of its own"; // "test-user" is one part of the step "test"
}

function describeWork(work) {
  return `${getAgentName(work.agent)}: ${nameWork(work)}`;
}

function showBusy() {
  const here = plan.people.filter((person) => ["working", "online"].includes(person.status));
  redraw("busy", [here, Math.floor(Date.now() / 60000)], () => here.map((person) => {
    const item = makeElement("li");
    item.append(makeElement("b", "", describePerson(person.name)));
    for (const work of person.work) {
      item.append(makeElement("span", "doing", describeWork(work)), makeElement("span", "detail", `for ${describeDuration(Date.now() / 1000 - work.since)}`));
    }
    if (!person.work.length) item.append(makeElement("span", "detail", "Here, but no agent is working."));
    return item;
  }));
  const isSilent = ({ name }) => plan.together.teammates.some((mate) => mate.name === name && mate.state === "no news");
  const working = plan.people.filter((person) => person.work.length && !isSilent(person));
  find("side-team").textContent = working.length ? `${working.length} working: ${working.map((person) => describePerson(person.name)).join(", ")}` : "";
  redraw("events", [plan.events, Math.floor(Date.now() / 60000)], () => !plan.events.length ? [makeElement("li", "nobody", "Nothing yet. Finished tasks, checks and decisions appear here.")] : shorten("events", plan.events.map((event) => {
    const item = makeElement("li");
    const link = makeElement("a", "", `${describePerson(event.person)} ${nameSteps(event.text)}`);
    link.href = `#/${event.page}`;
    item.append(link, makeElement("span", "detail", describeAgo(event.time)));
    return item;
  }), 4));
}
