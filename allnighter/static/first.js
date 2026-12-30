// The button "Go for first place", what the team does right now, and what just happened.

function describePerson(name) {
  return name === plan.me ? "You" : name;
}

// ---------- First place ----------

function showFirst() {
  const { goal, brief, people, join, old, job } = plan;
  const isOurs = isJobRunning() && job.name === "first";
  find("first").hidden = !brief || (!goal && brief.phase !== "build");
  if (find("first").hidden) return;
  find("first-title").textContent = !goal ? "Go for first place" : { leading: "We lead, in our own estimate", stuck: "The agents are stuck", over: "The race for features is over" }[goal.state] || "On the way to first place";
  find("first-text").textContent = goal ? goal.text
    : `All your agents research, build, test and compare, round after round, until our own ranking puts us first. It ends when new features stop (${formatDate(brief.freeze_time)}), at the limits below, or when you stop it.`;
  const inIt = people.filter((person) => person.work.length).map((person) => describePerson(person.name));
  redraw("first-facts", [goal, inIt], () => (goal ? makeFacts([
    ["Started by", `${describePerson(goal.by)}, ${formatDate(goal.time)}`], ["At work now", inIt.join(", ") || "Nobody"],
    ["Found out so far", goal.findings && `${goal.findings} ${goal.findings === 1 ? "thing" : "things"}`], ["Without a better score", goal.idle > 1 && `${goal.idle} rankings in a row`],
  ]) : []));
  find("first-old").hidden = !old.length;
  find("first-old").textContent = `${old.join(" and ")} must install the new Allnighter first. The old one doesn't see who does what, so two agents would do the same work.`;
  find("first-form").hidden = isOurs || (goal && goal.state === "over");
  find("first-button").textContent = goal ? "Join with my agents" : "Go for first place: work until we lead";
  find("first-button").disabled = !plan.agents.some((agent) => agent.here) || (!goal && old.length > 0);
  find("first-stop").hidden = !goal;
  find("first-join").checked = Boolean(join.hours);
  find("first-join-row").hidden = Boolean(plan.solo) || !plan.has_team;
}

connectForm("first-form", "plan/start", (fields) => ({ what: "first", hours: fields.hours.value, tokens: readNumber(fields.tokens) }), (answer) => answer.said || "Your agents have started.");
find("first-stop").addEventListener("click", async () => {
  if (await askPerson("Stop this for the whole team?", "Stop it for everybody", "Every agent finishes the step that it is doing.")) act("first/stop", {});
});
find("first-join").addEventListener("change", () => {
  const { hours, tokens } = find("first-form").elements;
  act("first/join", { on: find("first-join").checked, hours: hours.value, tokens: readNumber(tokens) });
});

// ---------- The team, right now ----------

function describeWork({ agent, step, title, what }) {
  return `${getAgentName(agent)}: ${title || STEPS[step.split("-")[0]]?.[0] || what || "in a session of its own"}`;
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
  find("events-title").hidden = !plan.events.length;
  redraw("events", [plan.events, Math.floor(Date.now() / 60000)], () => shorten("events", plan.events.map((event) => {
    const item = makeElement("li");
    const link = makeElement("a", "", `${describePerson(event.person)} ${nameSteps(event.text)}`);
    link.href = `#/${event.page}`;
    item.append(link, makeElement("span", "detail", describeAgo(event.time)));
    return item;
  }), 4));
}
