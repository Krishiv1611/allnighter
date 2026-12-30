// Talk to an agent from every page. It answers, changes the plan, or does what you want.

const WISHES = { // an example for each page, so that you see what you can say there
  tonight: "What should we do next, and why?",
  rules: "May we use code that we wrote last month?",
  research: "What does the strongest rival do better than us?",
  idea: "Make it for teachers instead of parents",
  build: "Add an export as CSV, before the other tasks",
  check: "The button at the top does nothing on my phone",
  proof: "Can we also show how fast it is?",
  rank: "Why did we lose points for design?",
  video: "Make the opening shorter, and show the search first",
  submit: "Say more about the sponsor's tool in the answers",
  team: "Give the design tasks to asha",
  agents: "What did Antigravity change in the last hour?",
  activity: "Do all the tasks with my name, one after the other",
};
let seenAnswers = Number(localStorage.getItem("seen-answers")); // the time of the newest answer that the person has seen

function makeMessage(message) {
  const item = makeElement("li");
  item.append(makeElement("p", "said", message.text));
  const reply = makeElement("div", `reply ${message.state}`);
  const name = getAgentName(message.agent);
  if (message.state === "working") {
    reply.append(makeElement("b", "", `${name} is on it`), makeElement("p", "detail", message.doing || "It starts with your plan."));
    reply.append(makeButton("Stop", () => act("talk/stop", { id: message.id }), "quiet"));
  } else {
    reply.append(makeElement("b", "", name), makeElement("p", "", message.answer));
  }
  item.append(reply);
  return item;
}

function showTalk() {
  const { talk } = plan;
  const newest = Math.max(0, ...talk.map((message) => message.ended || 0));
  const isOpen = !find("talk").hidden;
  if (isOpen && newest > seenAnswers) {
    seenAnswers = newest;
    localStorage.setItem("seen-answers", newest);
  }
  const unseen = talk.filter((message) => message.ended > seenAnswers).length;
  const busy = talk.filter((message) => message.state === "working").length;
  find("talk-open").textContent = unseen ? `${unseen} new ${unseen === 1 ? "answer" : "answers"}` : busy ? "An agent is on it" : "Talk to an agent";
  find("talk-open").classList.toggle("has-news", unseen > 0);
  find("talk-text").placeholder = WISHES[getPage()];
  const list = find("talk-list");
  const wasAtEnd = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
  redraw("talk-list", talk, () => talk.map(makeMessage));
  if (wasAtEnd) list.scrollTop = list.scrollHeight;
  find("talk-empty").hidden = talk.length > 0;
  redraw("talk-agent", [plan.agents, getChosenAgent()], () => plan.agents.filter((agent) => agent.here).map((agent) => makeOption(agent.id, agent.name, agent.id === getChosenAgent())));
}

function openTalk(isOpen) {
  if (isOpen && !find("terminal").hidden) hideTerminal(); // both have the same place
  find("talk").hidden = !isOpen;
  find("talk-open").setAttribute("aria-expanded", isOpen);
  if (plan) showTalk();
  if (isOpen) {
    find("talk-list").scrollTop = find("talk-list").scrollHeight;
    find("talk-text").focus();
  } else {
    find("talk-open").focus();
  }
}

connectForm("talk-form", "plan/talk", (fields) => fields.text.value.trim() && { text: fields.text.value, agent: fields.agent.value, page: getPage() });
find("talk-open").addEventListener("click", () => openTalk(find("talk").hidden));
find("talk-close").addEventListener("click", () => openTalk(false));
find("talk").addEventListener("keydown", (event) => {
  if (event.key === "Escape") openTalk(false);
});
find("talk-text").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  find("talk-form").requestSubmit();
});
