// The plan that every teammate sees: its steps, the time, and what comes next. Every page uses the helpers in this file.

const STEPS = {
  adopt: ["Take over what you have", "An agent reads your code and your words, tries what works, and lists what is missing. Then the work goes on from there."],
  read: ["Which hackathon is it?", "Paste its link. An agent reads the rules, the deadline and how judges score."],
  reread: ["The organisers changed something", "An agent reads their pages again and corrects the deadline, the criteria and the rules here. If none of this matters, skip it."],
  hunt: ["Find everybody who takes part", "An agent leads the search for rivals: it learns what entries have in common, tries new words, and looks on the web. Python reads GitHub for it."],
  research: ["Find out what wins here, and who decides", "An agent studies past winners, and finds out who judges, how, and what they care about."],
  explore: ["Look for the idea that wins", "Agents read what the rivals build, suggest about 20 ideas from different starting points, and judge them. This takes a few minutes."],
  idea: ["Test the best ideas", "An agent looks for people who have the problem, opens the closest rivals, tries the riskiest part, and keeps three ideas."],
  council: ["Let the agents attack the ideas", "Every agent on this laptop looks on the web for what exists already, judges the ideas, says why each could lose, and who would pay for it."],
  answer: ["Answer the council", "An agent takes every point against the ideas seriously: it changes the idea, shows proof, or says what must be found out first. Then the council judges again."],
  choose: ["Choose what to build", "Compare the ideas, vote, talk about them, and choose one."],
  plan: ["Split the work", "An agent makes tasks that don't touch the same files, so all of you can work at once."],
  build: ["Build the next task", "The agent takes the next free task, and starts with yours."],
  check: ["Check that everything works", "Builds the project, runs its tests, tries the demo and looks for leaked keys. After this, agents try to break it."],
  test: ["Try to break it", "An agent that didn't build it looks for bugs: as a real user, as an attacker, or in the code. What it finds is repaired, and then agents look again."],
  fix: ["Fix what the check found", "An agent repairs these problems."],
  rank: ["Compare us with the rivals", "All your agents score every project with the hackathon's own criteria, without knowing which one is ours."],
  improve: ["Improve our weakest point", "An agent reads the code of the strongest rivals, uses our project like a judge, and plans what raises our rank the most."],
  evidence: ["Choose the proof that convinces", "An agent looks at the project, the rivals and the judges, and tries proof in small. Python chooses by the criteria, the time left and what strong rivals show."],
  eyes: ["Let a stranger look at it", "An agent that knows nothing about the project sees only its pictures, and says what it doesn't understand."],
  video: ["Make the video", "An agent writes the story and designs a look for it. Python records the product and builds the file."],
  submit: ["Write the submission", "An agent prepares the README and every answer of the form. You submit it yourself."],
  final: ["Look at it as a stranger would", "Opens the public repository and every link, and installs a fresh copy. After this, an agent plays the jury."],
  name: ["Find a real name", "An agent suggests names that no rival has. Then all of you say yes to one."],
  jury: ["Let an agent play the jury", "It follows the README in a fresh copy, watches the video, and checks every rule and every claim. What costs points is repaired."],
  done: ["Ready to submit", "Watch the video once more, copy the answers for the form, and submit it yourself. An hour early is best."],
  early: ["The hackathon hasn't begun yet", "The plan is ready. Many hackathons disqualify for code or commits from before the start, so the agents wait."],
  paper: ["Make the slides or the document", "The rules want a file. An agent writes it, and Python prints it and counts its pages. You look through it and upload it."],
  stage: ["Prepare the live final", "An agent writes the pitch for it, and the hardest questions with honest answers. Then you rehearse."],
  over: ["The deadline has passed", "Judges may still open your links, so keep the project online. Then get some sleep."],
};
const GOALS = { // what stands on the page after the step
  read: "You see the rules, how judges score, and every date.", hunt: "You see every project that takes part, and what the strongest do better than we.", research: "You know what won before, and what these judges care about.",
  explore: "You see the best ideas in order, each with the reason.", idea: "Three ideas are left that were tested on real people, rivals and code.", council: "Each idea has its score, and the reasons why it could lose.",
  answer: "Every doubt about the ideas is answered, or it is the first task.", plan: "Each of you has tasks that don't get in each other's way.", check: "You know if everything works, and what doesn't.", test: "Every bug that was found is in the list, and gets repaired.",
  fix: "The tests pass again.", rank: "You see our place among the rivals, and what costs us points.", improve: "The next tasks are the ones that raise our place the most.", evidence: "You have the list of proofs that convince these judges.",
  video: "You can watch the video.", submit: "Every answer of the form is written, ready to copy.", final: "You know what a judge would stumble over.", jury: "What would cost points is in the list, and gets repaired.",
};
const JOB_NAMES = {
  step: "An agent is doing this step", loop: "The agents are working alone", first: "Your agents go for first place", autopilot: "Autopilot", replan: "An agent makes the plan better", read: "Reading the hackathon", check: "Checking everything",
  rank: "Comparing us with the rivals", scan: "Looking for rivals", hunt: "An agent is looking for rivals", test: "Agents try to break the project", preview: "Making preview pictures", video: "Making the video",
  explore: "Looking for the idea that wins", council: "The agents judge the ideas", evidence: "Choosing the proof", final: "Looking at it as a stranger would",
  eyes: "A stranger looks at it", host: "Putting the project online", team: "Sharing this project with your team",
};
const WITHOUT_AGENT = { explore: "Look for ideas", check: "Run the check", rank: "Compare us now", council: "Ask the council", eyes: "Let a stranger look", final: "Look as a stranger would" }; // Python starts these itself

let plan = null;

// ---------- Small texts ----------

function describeDuration(seconds) {
  if (seconds < 60) return `${Math.max(0, Math.floor(seconds))} s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes >= 72 * 60) return `${formatNumber(Math.floor(minutes / 60 / 24))} days`;
  return minutes >= 60 ? `${Math.floor(minutes / 60)} h ${minutes % 60} min` : `${minutes} min`;
}

const FAR_AWAY = 30 * 24 * 3600; // seconds

// "8 h 59 min left". Nobody can picture 200 days, so a deadline that is far away gets its date.
function describeLeft(deadline) {
  const left = deadline - Date.now() / 1000;
  if (left <= 0) return "Time is up";
  return left > FAR_AWAY ? `Until ${formatTime(deadline, { day: "numeric", month: "long", year: "numeric" })}` : `${describeDuration(left)} left`;
}

function describeAgo(seconds) {
  const past = Date.now() / 1000 - seconds;
  return past < 90 ? "just now" : `${describeDuration(past)} ago`;
}

function getAgentName(id) {
  const [name] = id.split("+"); // "claude+chat" is a second thing that Claude Code does beside its step
  return plan.agents.find((agent) => agent.id === name)?.name || (name === "allnighter" ? "Allnighter" : name);
}

// "krish/claude" becomes "krish's Claude Code", or "Your Claude Code".
function describeHolder(holder) {
  const [person, agent] = holder.split("/");
  return person === plan.me ? `Your ${getAgentName(agent)}` : `${person}'s ${getAgentName(agent)}`;
}

function makeItems(texts) {
  return texts.map((text) => makeElement("li", "", text));
}

function makeFacts(facts) {
  return facts.filter(([, text]) => text).flatMap(([name, text]) => {
    const row = makeElement("div");
    row.append(makeElement("dt", "", name), makeElement("dd", "", String(text)));
    return [row];
  });
}

// ---------- The time, the idea and the nine steps ----------

function getPlace(time) {
  const { started, deadline_time: end } = plan.brief;
  return Math.min(1, Math.max(0, (time - started) / (end - started)));
}

// Before the rules are read, the Overview asks only for the hackathon.
function isFirstUse() {
  return !plan.brief;
}

function describeFreeze({ phase, freeze_time: freeze, deadline_time: deadline }) {
  return phase !== "build" ? "They have stopped" : freeze >= deadline ? "At the deadline" : formatDay(freeze);
}

function showTime() {
  const { brief } = plan;
  find("page-tonight").classList.toggle("first-use", isFirstUse());
  find("side").hidden = true;
  find("news").hidden = true;
  find("home").className = isFirstUse() ? "for-readers" : "home";
  find("home-acts").hidden = !brief;
  find("time-left").textContent = brief ? describeLeft(brief.deadline_time) : "Which hackathon?";
  const hoursLeft = brief ? (brief.deadline_time - Date.now() / 1000) / 3600 : Infinity;
  find("side-left").textContent = brief && hoursLeft > 0 && hoursLeft <= 6 ? describeLeft(brief.deadline_time) : "";
  find("side-left").classList.toggle("soon", brief && hoursLeft > 0 && hoursLeft <= 6);
  find("hack-name").textContent = brief ? `${brief.name}, submit by ${formatDay(brief.deadline_time)}` : "";
  const horizon = find("horizon");
  horizon.hidden = !brief;
  if (!brief) return;
  horizon.style.setProperty("--now", getPlace(Date.now() / 1000));
  horizon.dataset.running = String(isJobRunning());
}

function showLid() {
  const current = getStage(plan.part)?.page, problems = plan.check && !plan.check.is_old && plan.check.problems.length;
  const steps = STAGES.map(({ page, name }) => {
    const [fact, isDone] = describeStage(page);
    return { page, name, fact: fact === "Not started" ? "" : fact, state: isDone ? "done" : page === "check" && problems ? "bad" : page === current ? "current" : "" };
  });
  const looks = { done: ["finished", "tone-good", "done"], bad: ["bad", "tone-bad", "has problems"], current: ["doing", "tone-link", "now"], "": ["todo", "tone-muted", "not done yet"] };
  const done = steps.filter(({ state }) => state === "done").length;
  find("lid-text").textContent = done === steps.length ? "All nine steps are done" : `${done} of ${steps.length} steps done`;
  redraw("pieces", [done, Boolean(current)], () => steps.map((step, index) => makeElement("i", index < done ? "done" : index === done && current ? "current" : "")));
  redraw("lid", steps, () => steps.map(({ page, name, fact, state }) => {
    const item = makeElement("li"), link = makeElement("a"), [icon, tone, words] = looks[state], mark = makeIcon(icon);
    mark.classList.add(tone);
    link.href = `#/${page}`;
    link.append(mark, makeElement("span", "", name), makeElement("span", "for-readers", ` (${words})`), makeElement("span", "fact", fact));
    item.append(link);
    return item;
  }));
}

// ---------- The next step ----------

function getChosenAgent() {
  const here = plan.agents.filter((agent) => agent.here).map((agent) => agent.id);
  const saved = localStorage.getItem("agent");
  return here.includes(saved) ? saved : here[0];
}

function showAgentChoice() {
  redraw("agent-choice", [plan.agents, getChosenAgent()], () => [
    makeElement("legend", "for-readers", "Which agent"),
    ...plan.agents.filter((agent) => agent.here || !agent.left_out).map((agent) => {
      const label = makeElement("label", "check"), input = makeElement("input");
      Object.assign(input, { type: "radio", name: "agent", value: agent.id, checked: agent.id === getChosenAgent(), disabled: !agent.here });
      input.addEventListener("change", () => {
        localStorage.setItem("agent", agent.id);
        showNow(); // the menu names the agent
      });
      label.append(input, makeElement("span", "", agent.here ? agent.name : `${agent.name} (not on this laptop)`));
      return label;
    }),
  ]);
}

// Its title, and one or two sentences.
function describeNow() {
  const { step, tasks, brief, check } = plan;
  const [title, text] = STEPS[step];
  const next = !plan.solo && !plan.idea && ["adopt", "hunt", "research"].includes(step) ? " One agent is enough for it. After it comes the search for ideas, and up to 3 of you can do that at the same time. Until then, let your agent look into a question on the page Research." : "";
  if (plan.holder) return [title, `${describeHolder(plan.holder)} is doing this right now.${next}`];
  if (step === "read" && plan.has_sources) return [title, "The page is saved. Now an agent has to write down what it asks for."];
  if (plan.submitted && step === "done") return ["It's submitted", `${describePerson(plan.submitted.by)} said so on ${formatDate(plan.submitted.time)}. Keep the project online until the winners are named.`];
  if (step === "early") return [title, `It begins on ${formatDate(plan.begins)}. ${text}`];
  if (step === "over" && plan.submitted && brief.final?.time > Date.now() / 1000) return ["Rehearse for the final", `It is on ${formatDate(brief.final.time)}. Say the pitch aloud three times with a clock, and let somebody ask you the questions below.`];
  if (step === "over" && !plan.submitted) return ["The deadline has passed", "Nobody has said that your entry was submitted. Look at the hackathon's page now, and write to the organisers at once if it isn't there."];
  if (step === "done" && plan.waiting.length) return ["Almost ready to submit", "The agents are done. Look at what still needs one of you, then submit it yourself. An hour early is best."];
  if (step === "choose" && plan.ideas.length && plan.ideas.every(({ name }) => (plan.council[name]?.human ?? 100) < 40)) return ["None of these ideas is strong enough", "The agents think that judges would forget each of them. Ask for better ideas on the page Idea, or choose one if you know something that the agents don't."];
  if (step === "choose" && plan.solo) return [title, "Compare the ideas, sleep on it if you can, and choose one."];
  if (step === "fix" && check?.problems.length) {
    const count = check.problems.length;
    return [`Fix ${count} ${count === 1 ? "problem" : "problems"} from the tests`, count === 1 ? check.problems[0] : "An agent repairs these, and then the tests run again."];
  }
  if (step === "build") {
    const next = tasks.find((task) => task.id === plan.next_task);
    const open = tasks.filter((task) => task.status === "open" && !task.by_hand).length;
    const frozen = brief.phase === "build" ? "" : " Only fixes and proof are left, because the deadline is near.";
    return [next ? `Build next: ${next.title}` : title, `${open} of ${tasks.length} tasks are open for agents. Those with your name come first.${frozen}`];
  }
  return [title, text];
}

// What the step is about, one line each: the problems, or what the agents know about us.
function listForStep() {
  const { step, check, ranking, rules_changed: changed, stage, handover } = plan;
  if (["adopt", "explore", "idea", "read"].includes(step)) {
    const known = Object.entries(plan.about).map(([person, text]) => `${describePerson(person)}: ${text}`);
    return handover?.text && !plan.ours ? [`The idea so far: ${handover.text}`, ...known] : known;
  }
  return {
    fix: check?.problems.length > 1 && check.problems, improve: ranking?.missing?.map((name) => `Strong rivals have this and we don't: ${name}`),
    reread: [...(changed?.new || []), ...(changed?.lost || []).map((name) => `Gone or changed: ${name}`)], over: stage?.questions?.map(({ question, answer }) => `${question} ${answer}`),
  }[step] || [];
}

const WORK_OF_AGENTS = ["step", "read", "autopilot", "loop", "first", "replan"];

// Why the last try didn't work, or "". It counts until the person closes the message at the bottom, or the plan goes on.
function findFailure() {
  const { job, step } = plan;
  const isAbout = job?.ended && job.result === "failed" && job.started !== closedJob && WORK_OF_AGENTS.includes(job.name) && (!job.step || job.step === step);
  const reason = isAbout ? job.lines.findLast((line) => line.trim()) || "" : "";
  return reason && `${reason} ${adviseAfter(reason, false)}`;
}

// What the card says: its label [text, tone, icon or "turning"], its title, its text, and the lines below.
function describeCard() {
  const { step, holder, autopilot: pilot } = plan, state = getPilotState(), name = PILOT_STATES[state][2], failure = findFailure();
  const [title, text] = describeNow(), card = { title, text, lines: listForStep() };
  if (isJobRunning()) return describeRunning(name);
  if (!getChosenAgent()) return { ...card, label: ["No agent yet", "warn", "agents"], title: step === "read" ? "First connect an agent" : title, text: "Allnighter needs Claude Code or Antigravity on this laptop. The page Agents says how you get one." };
  if (["paused", "limit"].includes(state)) return { label: [name, "warn", "clock"], title, text: pilot.text, lines: [] };
  if (failure) return { ...card, label: ["It didn't work", "bad", "bad"], text: failure };
  if (pilot.on) return { ...card, label: [name, "warn", "clock"] };
  if (holder) return { ...card, label: [holder.startsWith(`${plan.me}/`) ? "Your agent is on it" : `${holder.split("/")[0]}'s agent is on it`, "link", "doing"] };
  return { ...card, label: ["Next step", "link"] };
}

let offeredPaste; // the failed reading for which we opened the field already
let wantsLink = false; // the person wants to give another link, although a page is saved

// Without the link of the hackathon nothing can begin. It stays while a failed reading needs it again.
function needsLink() {
  const { step, has_sources: hasSources, job } = plan;
  return step === "read" && !isJobRunning() && Boolean(getChosenAgent()) && (!hasSources || wantsLink || (job?.name === "read" && job.result === "failed"));
}

function showReadForm() {
  const { job, step } = plan, isShown = needsLink();
  if (step !== "read") wantsLink = false;
  find("read-form").hidden = !isShown;
  find("read-button").disabled = Boolean(plan.holder);
  find("read-own").hidden = Boolean(plan.handover?.text || plan.ours);
  if (isShown && job?.name === "read" && job.result === "failed" && offeredPaste !== job.started) { // the way out stood closed below the reason
    offeredPaste = job.started;
    find("pasted").closest("details").open = true;
    if (Date.now() / 1000 - job.ended < 10 && document.activeElement === document.body) find("pasted").focus();
  }
  find("solo-hint").hidden = !isShown || Boolean(plan.solo) || plan.has_team || plan.people.length > 1 || getPage() === "tonight"; // the page Now asks it itself
}

function showNow() {
  const { step } = plan, { label: [word, tone, icon], title, text, lines, goal } = describeCard();
  redraw("now-state", [word, tone, icon], () => {
    const label = makeLabel(word, tone, icon === "turning" ? "" : icon);
    if (icon === "turning") label.prepend(makeElement("span", "turning"));
    return [label];
  });
  find("now-title").textContent = title;
  find("now-text").textContent = text;
  find("now-goal").hidden = !goal;
  find("now-goal").textContent = goal ? `When it's done: ${goal}` : "";
  find("now-ask").hidden = !getChosenAgent() || !plan.brief;
  redraw("now-list", lines, () => shorten("now-list", makeItems(lines), 3));
  showReadForm();
  showActs();
  showAgentChoice();
  // The link to the page of the step, where a person has to do something there.
  const stage = getStage(plan.part) || STAGES.at(-1), isHome = getPage() === "tonight", needsAgent = !getChosenAgent();
  find("open-step").hidden = isJobRunning() || (needsAgent ? getPage() === "agents" : !isHome || !["choose", "done", "over"].includes(step));
  find("open-step").textContent = needsAgent ? "Open Agents" : `Open ${stage.name}`;
  find("open-step").href = needsAgent ? "#/agents" : `#/${stage.page}`;
  find("allow-early").hidden = step !== "early" || isJobRunning();
}

// ---------- What needs a person ----------

// The task behind it, found strictly by its ID (never text matching).
function findWaitingTask(item) {
  return item.task ? plan.tasks.find((task) => task.id === item.task && task.status === "open") : undefined;
}

// The place on its page where a person can do what waits for them.
function findWaiting(item) {
  if (item.page === "check" && plan.demo && !plan.online) return find("online");
  const task = findWaitingTask(item);
  return task && document.querySelector(`#task-list [data-task="${task.id}"]`);
}

// A title and one quiet line. Without "Done when", the first sentence is the title.
function describeWaiting(item) {
  const [title, more] = splitWaiting(item.text), [, first, rest] = title.match(/^(.{12,120}?[^.\s]{3})[.:] (.+)$/s) || [];
  return more || !first ? [title, more] : [first, rest];
}

async function takeTask(task) {
  if (await act("task/change", { id: task.id, person: plan.me })) showToast("It's yours now.", () => act("task/change", { id: task.id, person: "" }));
}

// One thing to press, whatever it is.
function makeWaitingAct(item) {
  if (item.folder) return makeButton("Open it again", (button) => goBackTo(item.folder, button)); // work that we took over. Its conversation belongs to that folder, so the page Agents doesn't show it
  if (item.yes) return makeButton("Yes, always", async () => {
    const answer = await act(item.yes, {});
    if (answer?.said) tellPerson(answer.said); // it may ask for a sign-in, and that must not go away by itself
  });
  if (item.agent) return makeButton(`Open ${getAgentName(item.agent)}`, () => openAgent({ agent: item.agent }));
  if (item.link) return Object.assign(makeElement("a", "button", "Show what takes the space"), { href: item.link });
  const task = item.page === "build" && findWaitingTask(item), isTeam = !plan.solo && plan.people.length > 1;
  if (task?.person && task.person !== plan.me) return makeLabel(`Needs ${task.person}`);
  if (task && !task.person && isTeam) return makeButton("I'll do it", () => takeTask(task));
  if (task?.ready) return makeButton("Open", () => openTask(task.id)); // first what an agent prepared for it
  if (task) return makeButton("Mark as done", () => finishByHand(task));
  const link = makeElement("a", "button", `Open ${findPage(item.page).name}`);
  link.href = `#/${item.page}`;
  return link;
}

function isMineOrFree(item) {
  const owner = item.person || findWaitingTask(item)?.person || "";
  return !owner || owner === plan.me;
}

function makeWaitingMeta(item) {
  const parts = [];
  if (item.minutes) parts.push(`${item.minutes} min`);
  if (item.due || item.until) parts.push(`until ${item.due ? formatDay(item.due) : item.until}`);
  return parts.join(", ");
}

function makeWaiting(item) {
  const row = makeElement("li", "row"), words = makeElement("div", "words"), link = makeElement("a"), [title, more] = describeWaiting(item);
  const task = item.page === "build" && findWaitingTask(item);
  link.href = task ? `#/build/${task.id}` : `#/${item.page}`; // the task itself, and not only its row in the list
  link.title = more || title;
  link.append(title);
  if (!task) link.addEventListener("click", (event) => {
    event.preventDefault();
    goTo(item.page, () => findWaiting(item));
  });
  const meta = makeWaitingMeta(item);
  words.append(link, ...(meta ? [makeElement("span", "detail", meta)] : []));
  row.append(words, makeWaitingAct(item));
  return row;
}

// ---------- What can't wait ----------

const AWAY = 10 * 60; // seconds without this page, after which it says what happened meanwhile
let wasHereAt = 0; // when the person looked last, before this visit

// An agent goes on meanwhile, so the answer can be short: a button, or a few words.
function makeAnswer({ id, options }) {
  const send = (answer) => act("question/answer", { id, answer }).then((isSaved) => isSaved && showToast("Your agents know it now."));
  const form = makeElement("form", "urgent-answer"), field = makeElement("input");
  Object.assign(field, { type: "text", maxLength: 1000, required: true, placeholder: options.length ? "Or something else" : "Your answer" });
  field.setAttribute("aria-label", "Your answer");
  form.append(field, makeElement("button", options.length ? "quiet" : "main", "Answer"));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    send(field.value);
  });
  return [...options.map((option, index) => makeButton(option, () => send(option), index ? "large" : "main large")), form];
}

// The one thing that comes first, large and with its button. Everything else stays in the list below.
// The newest update of the lead agent, and what it told all others to put first.
function showLead() {
  const { direction, checked } = plan.lead;
  find("lead-block").hidden = !direction && !checked;
  find("lead-time").textContent = checked ? describeAgo(checked.time) : "";
  redraw("lead-said", [checked?.answer, checked?.failed], () => (checked && !checked.failed ? [makeWords(checked.answer)] : []));
  const from = direction?.by && !["me", plan.me].includes(direction.by) ? ` (from ${describePerson(direction.by)}'s lead agent)` : "";
  find("lead-direction").textContent = direction ? `What matters most now: ${direction.text}${from}` : "";
}

function showUrgent() {
  const urgent = plan.waiting.filter((item) => item.urgent && isMineOrFree(item)), [item] = urgent;
  find("urgent").hidden = !item;
  find("page-tonight").classList.toggle("has-urgent", Boolean(item));
  document.title = document.title.replace(/^(\(\d+\) )?/, urgent.length ? `(${urgent.length}) ` : "");
  if (!item) return;
  const { question } = item, [title, more] = describeWaiting(item), task = findWaitingTask(item), isLate = item.due && item.due * 1000 < Date.now();
  find("urgent-label").textContent = question ? `${getAgentName(question.agent) || "An agent"} asks you` : isLate ? "This is late" : "Needs you now";
  find("urgent-title").textContent = item.yes ? `${title}?` : title;
  find("urgent-text").textContent = question ? `Until you answer: ${question.meanwhile}` : item.more || makeWaitingMeta(item) || more || "";
  redraw("urgent-acts", [item.text, question?.id, task?.person], () => {
    if (question) return makeAnswer(question);
    if (item.yes || item.agent || item.link) {
      const first = makeWaitingAct(item);
      first.classList.add("main", "large");
      return item.yes ? [first, makeButton("I do it myself", () => goTo(item.page, () => findWaiting(item)))] : [first];
    }
    const open = makeButton(task ? "Show me how" : `Open ${findPage(item.page).name}`, () => (task ? openTask(task.id) : goTo(item.page, () => findWaiting(item))), "main large");
    return task ? [open, makeWaitingAct(item)] : [open];
  });
  find("urgent-more").textContent = urgent.length > 1 ? `Then ${urgent.length - 1} more, below` : "";
}

// What came out, in the agent's own words, so that nobody has to open a file: the newest three, or all that came while nobody looked.
function showFinished() {
  const now = Date.now() / 1000, last = Number(localStorage.getItem("seen")) || now;
  if (now - last > AWAY) wasHereAt = last;
  if (!document.hidden) localStorage.setItem("seen", now);
  const done = plan.tasks.filter((task) => task.status === "done" && task.time).sort((a, b) => b.time - a.time), news = wasHereAt ? done.filter((task) => task.time > wasHereAt).length : 0;
  find("finished-block").hidden = !done.length;
  find("finished-new").textContent = news ? `${news} new since ${formatDay(wasHereAt)}` : "";
  redraw("finished", [done.length, done[0]?.id, news, Math.floor(now / 60)], () => done.slice(0, Math.min(8, Math.max(3, news))).map((task) => {
    const row = makeElement("li", "row"), words = makeElement("div", "words"), title = makeElement("a", "", task.title), icon = makeIcon("finished");
    icon.classList.add("tone-good");
    title.href = `#/build/${task.id}`;
    words.append(title, makeElement("span", "detail", task.result || "No result was written down"));
    row.append(icon, words, makeElement("span", "when", `${task.by && task.by !== plan.me ? `${describePerson(task.by)}, ` : ""}${describeAgo(task.time)}`));
    return row;
  }));
}

function showWaiting() {
  const { tasks, people, solo, me } = plan, first = plan.waiting.find((item) => item.urgent && isMineOrFree(item));
  const waiting = plan.waiting.filter((item) => item !== first); // that one stands above, in large
  showUrgent();
  showLead();
  showFinished();
  const mine = waiting.filter((item) => (item.person || findWaitingTask(item)?.person || "") === me);
  const free = waiting.filter((item) => !(item.person || findWaitingTask(item)?.person || ""));
  const others = waiting.filter((item) => {
    const owner = item.person || findWaitingTask(item)?.person || "";
    return owner && owner !== me;
  });
  const ownCount = mine.length + free.length;
  find("needs").hidden = isFirstUse() && !ownCount;
  find("waiting-count").textContent = ownCount || "";
  const owners = waiting.map((item) => [item.task, item.person || findWaitingTask(item)?.person || ""]);
  redraw("waiting", [waiting, owners, people.length, solo, me, tasks.length], () => {
    if (!waiting.length) return [makeElement("li", "nobody", first ? "Nothing else. The agents have all they need." : "Nothing right now. The agents have all they need.")];
    const items = [];
    if (mine.length) {
      if (free.length) items.push(makeElement("li", "small hint", "You"));
      items.push(...shorten("waiting-mine", mine.map(makeWaiting), 3));
    }
    if (free.length) {
      if (hasTeammates()) items.push(makeElement("li", "small hint", "Nobody has these yet"));
      items.push(...shorten("waiting-free", free.map(makeWaiting), 3));
    }
    if (others.length) {
      const box = makeElement("li"), details = makeElement("details"), list = makeElement("ul", "list");
      details.append(makeElement("summary", "", `Your teammates (${others.length})`), list);
      list.append(...others.map(makeWaiting));
      box.append(details);
      items.push(box);
    }
    return items;
  });
}

function makeLink(address, text) {
  const link = makeElement("a", "", text);
  if (/^https?:\/\//.test(address)) Object.assign(link, { href: address, target: "_blank", rel: "noopener noreferrer" });
  return link;
}

// The newest data at once, and the keyboard stays at its place.
async function refreshHere() {
  const active = document.activeElement, words = active === document.body ? "" : getWords(active);
  if (!active.matches("textarea")) active.blur(); // a menu that has the focus is never drawn again, but whoever types a message goes on typing
  await refresh();
  if (document.activeElement === document.body) focusPart(document, words);
}

async function act(path, data) {
  let answer, problem;
  try {
    answer = await sendToAllnighter(`plan/${path}`, data);
  } catch (error) {
    problem = error.message;
  }
  await refreshHere();
  if (problem) tellPerson(problem);
  else if (path === "start" && answer?.said) showToast(answer.said);
  return answer;
}

function makeMenu(label, options, value, onChange) {
  const menu = makeElement("select");
  menu.setAttribute("aria-label", label);
  menu.append(...options.map(([id, text]) => makeOption(id, text, id === (value || ""))));
  menu.addEventListener("change", () => onChange(menu.value));
  return menu;
}

// ---------- Forms and buttons ----------

// Start what makeData() returns. A problem stands in `result`. The button stays off, and its page knows when it may be pressed again.
async function startFrom(button, result, makeData) {
  button.disabled = true;
  result.textContent = "";
  try {
    const data = await makeData();
    if (data) {
      const { said } = await sendToAllnighter("plan/start", data);
      if (said) showToast(said);
    }
  } catch (error) {
    result.textContent = error.message;
  }
  await refresh();
  const active = document.activeElement;
  if (isJobRunning() && (active === document.body || active === button)) find("job").focus({ preventScroll: true }); // the button is off now, and "Stop" is one Tab away
}

function connectStart(buttonId, resultId, makeData) {
  find(buttonId).addEventListener("click", () => startFrom(find(buttonId), find(resultId), makeData));
}

connectForm("read-form", "plan/read", (fields) => ({ links: fields.links.value, pasted: fields.pasted.value, agent: getChosenAgent() }));
connectForm("about-form", "plan/about", (fields) => ({ text: fields.text.value }), "Saved. Every agent that looks for ideas reads it.");
connectStart("start-council", "council-result", () => ({ what: "council" }));

// Most people have one link and press Enter. Shift and Enter begin a new line for a second one.
find("links").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  find("read-form").requestSubmit(find("read-button"));
});

async function chooseFeaturesUntil() {
  const { brief } = plan;
  const total = (brief.deadline_time - brief.started) / 3600, now = Math.round((brief.deadline_time - brief.freeze_time) / 360) / 10;
  const hours = [...new Set([0, 1, 2, 3, 6, 12, 24, 48, now])].filter((number) => number === now || number < total).sort((a, b) => a - b);
  const field = makeMenu("New features stop", hours.map((number) => [String(number), number ? `${number} ${number === 1 ? "hour" : "hours"} before the deadline` : "No stop: build until the deadline"]), String(now), () => {});
  const said = `This counts for the whole team. From ${formatDay(brief.last_call)} on, the video and the form come first, whatever you choose, so that you can always submit something. What one of you asks for is built in any case.`;
  if (await openDialog("Until when do the agents build new features?", said, "Save for the team", field)) await act("features-until", { hours: Number(field.value) });
}

find("allow-early").addEventListener("click", async () => {
  if (await askPerson("Do the rules allow code from before the start?", "Yes, start building", "Read them once more first. If they don't, commits from today can disqualify you.")) act("early", { on: true });
});

// What people need less often on the Overview. It has no head, so its three dots stand beside the time.
PAGE_MENUS.tonight = () => [
  !plan.goal && plan.brief?.phase === "build" && { name: "Go for first place", detail: "Compare, improve, and repeat until you lead", icon: "rank", work: startFirst },
  plan.brief && plan.brief.phase !== "over" && { name: "When new features stop", detail: describeFreeze(plan.brief), icon: "clock", work: chooseFeaturesUntil },
  hasTeammates() && { name: "Set your status", detail: "Your team sees what you do by hand", icon: "edit", work: () => openForm("doing-dialog") },
  { name: "Autopilot settings", icon: "settings", work: openPilotSettings },
];
find("home-acts").append(makeMore("More on the page Now", PAGE_MENUS.tonight));
