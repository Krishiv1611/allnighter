// From the first link to the tasks: the pages "Overview", "Rules", "Research", "Idea", "Tasks" and "Team".
// Every teammate sees the same plan here.

const STEPS = {
  adopt: ["Take over what you have", "An agent reads your code and your words, tries what works, and lists what is missing. Then the work goes on from there."],
  read: ["Which hackathon is it?", "Paste its link. An agent saves how judges decide, the deadline and what you must hand in."],
  reread: ["The organisers changed something", "An agent reads their pages again and corrects the deadline, the criteria and the rules here. If none of this matters, skip it."],
  hunt: ["Find everybody who takes part", "An agent leads the search for rivals: it learns what entries have in common, tries new words, and looks on the web. Python reads GitHub for it."],
  research: ["Find out what wins here, and who decides", "An agent studies past winners, and finds out who judges, how, and what they care about."],
  explore: ["Look for the idea that wins", "Agents read what the rivals build, suggest about 20 ideas from different starting points, and judge them. This takes a few minutes."],
  idea: ["Test the best ideas", "An agent looks for people who have the problem, opens the closest rivals, tries the riskiest part, and keeps three ideas."],
  council: ["Let the agents attack the ideas", "Every agent on this laptop looks on the web for what exists already, judges the ideas, and says why each could lose."],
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

// ---------- Overview: the time ----------

function getPlace(time) {
  const { started, deadline_time: end } = plan.brief;
  return Math.min(1, Math.max(0, (time - started) / (end - started)));
}

function makeStar(time, isBright, title) {
  const star = makeElement("i", isBright ? "bright" : "");
  star.style.left = `${getPlace(time) * 100}%`;
  star.title = title;
  return star;
}

function showTime() {
  const { brief, idea } = plan;
  find("side-time").hidden = find("line").hidden = !brief;
  find("hack-name").textContent = brief ? brief.name : "Welcome to your next hackathon";
  find("hack-idea").textContent = idea ? `${idea.name}: ${idea.one_line}` : brief ? "No idea chosen yet." : "Paste its link below. From there, this page always shows the time, what's next and what waits for you.";
  if (!brief) {
    find("time-left").textContent = "Let's win one";
    return;
  }
  const now = Date.now() / 1000;
  find("time-left").textContent = find("side-left").textContent = describeLeft(brief.deadline_time);
  find("side-bar").style.width = `${getPlace(now) * 100}%`;
  find("line").style.setProperty("--now", getPlace(now));
  find("line").style.setProperty("--freeze", getPlace(brief.freeze_time));
  find("line").classList.toggle("working", isAnyoneWorking());
  find("mark-start").textContent = `${brief.started > now ? "Starts" : "Started"} ${formatDay(brief.started)}`;
  const untilTheEnd = brief.freeze_time >= brief.deadline_time;
  find("mark-freeze").textContent = brief.phase !== "build" ? "New features have stopped" : untilTheEnd ? "New features until the deadline" : `New features stop ${formatDay(brief.freeze_time)}`;
  find("mark-freeze").disabled = brief.phase === "over";
  find("mark-end").textContent = `Submit by ${formatDate(brief.deadline_time)}`;

  const done = plan.tasks.filter((task) => task.status === "done");
  const proven = plan.evidence.filter((item) => item.verified);
  redraw("stars", [done, proven, brief.deadline_time], () => [
    ...done.map((task) => makeStar(task.changed, false, task.title)), ...proven.map((item) => makeStar(item.time, true, item.claim)),
  ]);
}

function isAnyoneWorking() {
  return Boolean(plan.people.some((person) => person.work.length) || isJobRunning());
}

// ---------- The next step ----------

function getChosenAgent() {
  const here = plan.agents.filter((agent) => agent.here).map((agent) => agent.id);
  const saved = localStorage.getItem("agent");
  return here.includes(saved) ? saved : here[0];
}

function showAgentChoice() {
  redraw("agent-choice", [plan.agents, getChosenAgent()], () => [
    makeElement("legend", "", "Who does it?"),
    ...plan.agents.filter((agent) => agent.here || !agent.left_out).map((agent) => {
      const label = makeElement("label");
      const input = makeElement("input");
      Object.assign(input, { type: "radio", name: "agent", value: agent.id, checked: agent.id === getChosenAgent(), disabled: !agent.here });
      input.addEventListener("change", () => {
        localStorage.setItem("agent", agent.id);
        showNow(); // the button names the agent
      });
      label.append(input, makeElement("span", "", agent.here ? agent.name : `${agent.name} (not on this laptop)`));
      return label;
    }),
  ]);
}

function describeNow() {
  const { step, tasks, brief } = plan;
  const [title, text] = STEPS[step];
  if (getPilotState() === "working" && !["read", "choose"].includes(step)) return [title, `${text} Autopilot does it.`];
  if (isJobRunning()) return [title, `${text} ${plan.job.step === step ? "An agent is on it now" : "Something else runs on this laptop now"}. You see it at the bottom of this page, and you can stop it there. What you start now waits its turn.`];
  if (!getChosenAgent()) return [title, `${text} No agent is installed on this laptop yet. The page Agents says what to do.`];
  const next = !plan.solo && !plan.idea && ["adopt", "hunt", "research"].includes(step) ? " One agent is enough for it. After it comes the search for ideas, and up to 3 of you can do that at the same time. Until then, let your agent look into a question on the page Research." : "";
  if (plan.holder) return [title, `${describeHolder(plan.holder)} is doing this right now.${next}`];
  if (step === "read" && plan.has_sources) return [title, "The page is saved. Now an agent has to write down what it asks for."];
  if (plan.submitted && step === "done") return ["It's handed in", `${describePerson(plan.submitted.by)} said so on ${formatDate(plan.submitted.time)}. Keep the project online until the winners are named.`];
  if (step === "early") return [title, `It begins on ${formatDate(plan.begins)}. ${text}`];
  if (step === "over" && plan.submitted && brief.final?.time > Date.now() / 1000) return ["Rehearse for the final", `It is on ${formatDate(brief.final.time)}. Say the pitch aloud three times with a clock, and let somebody ask you the questions below.`];
  if (step === "over" && !plan.submitted) return ["The deadline has passed", "Nobody has said that your entry was handed in. Look at the hackathon's page now, and write to the organisers at once if it isn't there."];
  if (step === "done" && plan.waiting.length) return ["Almost ready to submit", "The agents are done. Look at what still waits for one of you, then submit it yourself. An hour early is best."];
  if (step === "choose" && plan.ideas.length && plan.ideas.every(({ name }) => (plan.council[name]?.human ?? 100) < 40)) return ["None of these ideas is strong enough", "The agents think that judges would forget each of them. Ask for better ideas on the page Idea, or choose one if you know something that the agents don't."];
  if (step === "choose" && plan.solo) return [title, "Compare the ideas, sleep on it if you can, and choose one."];
  if (step === "build") {
    const next = tasks.find((task) => task.id === plan.next_task);
    const open = tasks.filter((task) => task.status === "open" && !task.by_hand).length;
    const frozen = brief.phase === "build" ? "" : " Only fixes and proof are left, because the deadline is near.";
    const words = next ? "The agent takes this one. Tasks with your name come first." : text;
    return [next ? `Build next: ${next.title}` : title, `${open} of ${tasks.length} tasks are open. ${words}${frozen}`];
  }
  return [title, text];
}

// The place on its page where a person can do what waits for them.
function findWaiting({ page, text }) {
  if (page === "check" && plan.demo && !plan.online) return find("online");
  const task = plan.tasks.find((one) => one.status === "open" && text.startsWith(one.title));
  return task && document.querySelector(`#task-list [data-task="${task.id}"]`);
}

let offeredPaste; // the failed reading for which we opened the field already

function showNow() {
  const { step, job } = plan;
  const [title, text] = describeNow();
  find("now-title").textContent = title;
  find("now-text").textContent = text;
  const list = { fix: plan.check?.problems, improve: plan.ranking?.missing.map((name) => `Strong rivals have this and we don't: ${name}`), reread: [...(plan.rules_changed?.new || []), ...(plan.rules_changed?.lost || []).map((name) => `Gone or changed: ${name}`)], over: plan.stage?.questions?.map(({ question, answer }) => `${question} ${answer}`) }[step] || [];
  const known = Object.entries(plan.about).map(([person, text]) => `${describePerson(person)}: ${text}`);
  const looksForIdeas = ["adopt", "explore", "idea"].includes(step);
  if (plan.handover?.text && !plan.ours) known.unshift(`The idea so far: ${plan.handover.text}`);
  const shown = looksForIdeas || step === "read" ? known : list;
  redraw("now-list", shown, () => shorten("now-list", makeItems(shown), 3));

  const isDoneForUs = getPilotState() === "working"; // then nobody has to press anything here
  const canStart = !isDoneForUs && !["choose", "done", "over", "early"].includes(step) && !(step === "read" && !plan.has_sources);
  const isBusy = isJobRunning() || Boolean(plan.holder);
  find("read-form").hidden = step !== "read";
  find("read-button").disabled = isBusy || !getChosenAgent();
  find("read-own").hidden = Boolean(plan.handover?.text || plan.ours);
  if (step === "read" && job?.name === "read" && job.result === "failed" && offeredPaste !== job.started) { // the way out stood closed below the reason
    offeredPaste = job.started;
    find("pasted").closest("details").open = true;
    if (Date.now() / 1000 - job.ended < 10 && document.activeElement === document.body) find("pasted").focus();
  }
  find("solo-hint").hidden = step !== "read" || Boolean(plan.solo) || plan.has_team || plan.people.length > 1 || getPage() === "tonight"; // the page Overview asks it itself
  find("about-form").hidden = !looksForIdeas;
  find("start-step").hidden = !canStart;
  find("free-step").hidden = !plan.holder || isJobRunning();
  find("allow-early").hidden = step !== "early";
  find("skip-step").hidden = !plan.can_skip || isBusy;
  find("agent-choice").hidden = isDoneForUs || step in WITHOUT_AGENT || (!canStart && step !== "read");
  const agent = getChosenAgent() ? getAgentName(getChosenAgent()) : "an agent";
  find("start-step").textContent = isJobRunning() ? "Do the step after this one too" : WITHOUT_AGENT[step] || `Let ${agent} do it`;
  find("start-together").textContent = `Open ${agent} and do it together`;
  find("start-step").disabled = Boolean(plan.holder) || !getChosenAgent();
  find("start-together").disabled = isBusy || !getChosenAgent();
  find("start-together").hidden = find("together-hint").hidden = !canStart || step in WITHOUT_AGENT;
  showAgentChoice();
  const leftOut = plan.skipped.filter((name) => name !== "video" || plan.brief?.video_seconds !== 0); // a hackathon without a video needs none
  redraw("left-out", leftOut, () => leftOut.map((name) => makeButton(`Do it after all: ${STEPS[name][0].toLowerCase()}`, () => act("skip", { step: name, undo: true }), "quiet")));
  const stage = getStage(plan.part) || STAGES.at(-1);
  find("open-step").textContent = `Open ${stage.name}`;
  find("open-step").href = `#/${stage.page}`;
  find("open-step").className = ["choose", "done"].includes(step) ? "button main" : "button quiet"; // then it's all there is to do here
  redraw("waiting", [plan.waiting, Boolean(plan.brief)], () => (plan.waiting.length ? shorten("waiting", plan.waiting.map((item) => {
    const row = makeElement("li", "", `${item.text} `);
    if (item.folder) { // work that we took over. Its conversation belongs to that folder, so the page Agents doesn't show it
      row.append(makeButton("Open it again", (button) => goBackTo(item.folder, button)));
      return row;
    }
    const link = makeElement("a", "", `Open ${PAGES.find(({ page }) => page === item.page).name}`);
    link.href = `#/${item.page}`;
    link.addEventListener("click", (event) => {
      event.preventDefault();
      goTo(item.page, () => findWaiting(item));
    });
    row.append(link);
    return row;
  }), 3) : [makeElement("li", "nobody", plan.brief ? "Nothing right now. The agents have all they need." : "Nothing yet. After the rules are read, this list shows what only you can do.")]));
}

// ---------- Rules ----------

function showRules() {
  const { brief } = plan;
  find("rules-block").hidden = !brief;
  find("rules-empty").hidden = Boolean(brief);
  if (!brief) return;
  const missing = brief.unconfirmed || [];
  find("unconfirmed").hidden = missing.length === 0;
  find("unconfirmed").textContent = `Check these yourself, because no saved page confirms them: ${missing.join("; ")}`;
  const sum = brief.criteria.reduce((total, item) => total + item.weight, 0);
  redraw("criteria", brief.criteria, () => brief.criteria.map((item) => {
    const share = Math.round((item.weight / sum) * 100);
    const row = makeElement("li");
    const bar = makeElement("div", "bar");
    bar.append(makeElement("i"));
    bar.firstChild.style.width = `${share}%`;
    row.append(makeElement("b", "", item.name), makeElement("span", "share", `${share}%`), bar);
    if (item.means) row.append(makeElement("span", "detail", item.means));
    return row;
  }));
  find("rules-judges").hidden = !plan.winners?.judges;
  redraw("must", brief.must, () => brief.must.map((item) => makeElement("li", "", item)));
  const list = (value) => (Array.isArray(value) ? value.join("; ") : value);
  redraw("rules-more", brief, () => makeFacts([
    ["How judging works", brief.judging], ["Prizes", list(brief.tracks)], ["Tools of the sponsors", brief.sponsors ? "" : list(brief.sponsor_tools)],
    ["It begins", plan.begins && formatDate(plan.begins)], ["Must be handed in too", brief.hand_ins?.map((item) => `${item.what}${item.due ? `, until ${formatDate(item.due)}` : ""}`).join("; ")],
    ["Live final", brief.final?.time && `${formatDate(brief.final.time)}. ${brief.final.how || ""}`], ["Team", brief.team_size?.length ? `${brief.team_size.join(" to ")} people` : ""], ["Who may enter", brief.who_may_enter],
    ["Code from before the start", brief.old_code], ["AI judges", brief.ai_judges], ["Video", brief.video_seconds && `At most ${brief.video_seconds} seconds`],
    ["Will judges see a user interface?", brief.frontend ? "Yes, so design counts" : "No"], ["Read from", list(brief.sources)],
  ]));
  find("deadline-text").textContent = formatDate(brief.deadline_time);
  const others = plan.credits.filter((use) => !plan.sponsors.some((item) => item.tool === use.tool)).map(({ tool }) => ({ tool, counts: "no" }));
  const sponsors = [...plan.sponsors, ...others];
  find("sponsors-block").hidden = sponsors.length === 0;
  redraw("sponsors", [sponsors, plan.credits], () => sponsors.map(makeSponsor));
}

const HOW_IT_COUNTS = { must: ["working", "Required"], criterion: ["working", "Judges score it"], prize: ["online", "Has its own prize"], no: ["invited", "Brings no points"] };

function makeSponsor(item) {
  const row = makeElement("li");
  const [style, text] = HOW_IT_COUNTS[item.counts];
  const name = makeElement("div");
  name.append(makeElement("b", "", item.tool), makeElement("span", `status ${style}`, item.share ? `${text}: ${Math.round(item.share * 100)}% of all points` : text));
  row.append(name);
  if (item.why && item.counts !== "criterion") row.append(makeElement("span", "detail", item.why));
  if (item.credits) {
    const credits = makeElement("span", "", `Credits: ${item.credits}. `);
    if (item.claim) credits.append(makeLink(item.claim, "Get them"));
    row.append(credits);
  }
  const use = plan.credits.find(({ tool }) => tool === item.tool);
  if (use) {
    const bar = makeElement("div", "bar");
    bar.append(makeElement("i"));
    bar.firstChild.style.width = `${Math.min(100, (use.paid / use.limit) * 100)}%`;
    row.append(bar, makeElement("span", "detail", `${formatNumber(use.paid)} of ${formatNumber(use.limit)} paid calls used. ${formatNumber(use.saved)} more were answered for free from saved copies. Now at most ${formatNumber(use.allowed)}, and the rest is kept for the end.`));
  }
  return row;
}

// ---------- Research ----------

function showResearch() {
  const { winners, rival_list: rivals, brief } = plan;
  const fill = (id, items, empty) => redraw(id, items || [], () => (items?.length ? shorten(id, makeItems(items), 4) : [makeElement("li", "nobody", empty)]));
  fill("lessons", winners?.lessons, "An agent hasn't studied past winners yet.");
  const judges = winners?.judges;
  find("judges").hidden = !judges;
  if (judges) {
    find("judges-how").textContent = judges.how;
    fill("judges-notice", judges.notice);
    redraw("judges-people", judges.people, () => shorten("judges-people", judges.people.map((person) => {
      const row = makeElement("li");
      row.append(makeElement("b", "", person.who), `${person.work ? `, ${person.work}` : ""}. Cares about: ${person.cares} `, ...(/^https?:/.test(person.source) ? [makeLink(person.source, "Read it there")] : []));
      return row;
    }), 4));
  }
  const { kinds = [], gaps = [], strongest = [], of } = plan.field || {};
  fill("open", [...gaps.map((item) => item.gap), ...(winners?.open || [])], "Nothing saved yet.");
  fill("crowded", [...kinds.map((item) => `${item.count} of ${of}: ${item.what}`), ...(winners?.crowded || [])], "Nothing saved yet.");
  find("strongest-title").hidden = strongest.length === 0;
  redraw("strongest", strongest, () => strongest.map((item) => {
    const row = makeElement("li");
    row.append(item.name.includes("/") ? makeProjectLink(item.name) : makeElement("b", "", item.name), `: ${item.strong.replace(/\.$/, "")}. A better one would: ${item.lacks}`);
    return row;
  }));
  const projects = (winners?.projects || []).filter((project) => project.name);
  redraw("winners", projects, () => (projects.length ? [makeElement("h3", "", "They won before"), ...shorten("winners", projects.map((project) => {
    const item = makeElement("p", "winner");
    item.append(makeElement("b", "", project.name), ` ${project.what || ""}`, makeElement("span", "detail", [project.prize, project.event].filter(Boolean).join(", ")));
    return item;
  }), 3)] : []));
  find("start-scan").disabled = !brief;
  find("start-hunt").disabled = !brief || !plan.agents.length;
  find("scan-first").hidden = Boolean(brief);
  find("found-title").textContent = plan.rivals ? `${formatNumber(plan.rivals)} ${plan.rivals === 1 ? "rival" : "rivals"} in this hackathon` : "No rivals found yet";
  if (plan.coverage) find("coverage").textContent = plan.coverage;
  redraw("closed-lists", plan.closed_lists, () => {
    find("list-paste").open = plan.closed_lists.length > 0;
    return [makeElement("b", "", "This list doesn't let programs read it. Open it and copy it for us: "), ...plan.closed_lists.map((place) => makeLink(place, place))];
  });
  find("closed-lists").hidden = !plan.closed_lists.length;
  const shown = !showsAllRivals ? rivals.slice(0, FIRST_RIVALS) : allRivals.length >= plan.projects ? allRivals : rivals;
  find("all-rivals").hidden = plan.projects <= FIRST_RIVALS;
  find("all-rivals").textContent = showsAllRivals ? "Show fewer" : `Show all ${formatNumber(plan.projects)} projects`;
  redraw("found", shown, () => shown.map(makeRival));
}

const FIRST_RIVALS = 6;
let showsAllRivals = false;
let allRivals = []; // the page asks for them only when a person wants to see everybody
let copiedLinks = "";
const HOW_SURE = { listed: ["working", "On the list"], named: ["working", "Names it"], likely: ["Outdated", "Maybe"], similar: ["invited", "Similar idea"] };

function makeRival(rival) {
  const item = makeElement("li");
  const [style, text] = HOW_SURE[rival.sure] || HOW_SURE.similar;
  item.append(rival.page ? makeLink(rival.page, rival.name) : makeProjectLink(rival.name), " ", makeElement("span", `status ${style}`, text));
  item.append(makeElement("span", "detail", rival.description || rival.title || "No description"));
  return item;
}

function keepLinks(html) {
  // Only the links and their words of a copied page. DOMParser runs nothing that is in it.
  const copied = new DOMParser().parseFromString(html, "text/html");
  const page = document.createElement("div");
  copied.querySelectorAll("a[href]").forEach((link) => {
    const words = document.createTreeWalker(link, NodeFilter.SHOW_TEXT);
    const clean = document.createElement("a");
    clean.setAttribute("href", link.getAttribute("href"));
    while (words.nextNode()) if (words.currentNode.data.trim()) clean.append(makeElement("b", "", words.currentNode.data.trim()));
    page.append(clean);
  });
  return page.innerHTML;
}

function keepLines(text) {
  // Lines such as "name | link | what it does", in the same form as a copied page.
  const page = document.createElement("div");
  for (const line of text.split("\n")) {
    const link = line.match(/https?:\/\/[^\s|)>\]]+/)?.[0];
    if (!link) continue;
    const words = line.replace(link, "|").split("|").map((part) => part.trim()).filter(Boolean);
    const clean = document.createElement("a");
    clean.setAttribute("href", link);
    clean.append(...(words.length ? words : [link]).map((part) => makeElement("b", "", part)));
    page.append(clean);
  }
  return page.innerHTML;
}

function makeProjectLink(name) {
  return makeLink(`https://github.com/${name}`, name);
}

function makeLink(address, text) {
  const link = makeElement("a", "", text);
  if (/^https?:\/\//.test(address)) Object.assign(link, { href: address, target: "_blank", rel: "noopener noreferrer" });
  return link;
}

// ---------- Tasks ----------

// The newest data at once, and the keyboard stays at its place.
async function refreshHere() {
  const active = document.activeElement, words = active === document.body ? "" : getWords(active);
  active.blur(); // a menu that has the focus is never drawn again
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
  return answer;
}

function makeMenu(label, options, value, onChange) {
  const menu = makeElement("select");
  menu.setAttribute("aria-label", label);
  menu.append(...options.map(([id, text]) => makeOption(id, text, id === (value || ""))));
  menu.addEventListener("change", () => onChange(menu.value));
  return menu;
}

const KINDS = { feature: "Feature", design: "Design", fix: "Fix", evidence: "Evidence", submit: "Submit" };

// What people need less often stands behind "...". Each action: [its name, what it does]. It closes the menu itself, so that a "Cancel" leads back to it.
function makeActions(task, actions) {
  const menu = makeElement("details", "menu"), opener = makeElement("summary", "", "\u22ef"), list = makeElement("div", "menu-list");
  opener.setAttribute("aria-label", `More for "${task.title}"`);
  const close = () => {
    menu.open = false;
    opener.focus();
  };
  list.append(...actions.map(([name, work]) => makeButton(name, () => work(close), "quiet")));
  menu.append(opener, list);
  return menu;
}

document.addEventListener("click", (event) => {
  if (event.target.closest("dialog")) return; // after "Cancel" the person is back in the menu
  for (const menu of document.querySelectorAll(".menu[open]")) if (!menu.contains(event.target)) menu.open = false;
});
document.addEventListener("keydown", (event) => {
  const menu = event.key === "Escape" && document.activeElement.closest(".menu[open]");
  if (!menu) return;
  menu.open = false;
  menu.querySelector("summary").focus();
});

function listActions(task) {
  const change = (data) => (close) => {
    close();
    act("task/change", { id: task.id, ...data });
  };
  if (task.status === "done") return [["Open again", change({ status: "open" })]];
  const isFree = !task.holder && !task.by_hand;
  return [
    isFree && task.id !== plan.next_task && ["Do this next", async (close) => {
      close();
      if (await act("task/next", { id: task.id })) showToast("The next free agent takes this task.");
    }],
    !task.by_hand && ["Mark as done", (close) => {
      close();
      finishByHand(task);
    }],
    task.by_hand && task.kind !== "submit" && ["Give it to the agents", change({ by_hand: false })],
    task.holder && ["Free it", async (close) => {
      if (!await askPerson("Has this agent stopped?", "Free the task", "Then others may take it.")) return;
      close();
      act("free", { name: task.id });
    }],
    ["Drop", async (close) => {
      if (!await askPerson(`Drop the task "${task.title}"?`, "Drop the task", "Nobody works on it any more. The rest of the plan stays.")) return;
      change({ status: "dropped" })(close);
    }],
  ].filter(Boolean);
}

function makeTask(task) {
  const item = makeElement("li", "task"), top = makeElement("div", "task-top"), isDone = task.status === "done";
  item.dataset.task = task.id;
  top.append(makeElement("span", `kind ${task.kind}`, KINDS[task.kind] || task.kind));
  if (!isDone && !task.holder && task.id === plan.next_task) top.append(makeElement("span", "tag", "Next"));
  top.append(makeActions(task, listActions(task)));
  item.append(top, makeElement("b", "", task.title));
  if (isDone) {
    item.append(makeElement("span", "detail short", task.result || "Done"));
    return item;
  }
  if (task.holder) {
    const holder = makeElement("span", "detail");
    holder.append(makeElement("b", "holder", `${describeHolder(task.holder)} is on it`));
    addLast(holder, task.holder);
    item.append(holder);
  }
  const goal = makeElement("span", "detail short", `Done when: ${task.done_when}`);
  goal.title = task.done_when;
  item.append(goal);
  const left = !task.holder && plan.together.teammates.find((mate) => mate.planned === task.id);
  if (left) item.append(makeElement("span", "notice", `${left.name} began this and stopped${left.saved ? ` ${describeAgo(left.saved)}` : ""}. Whoever takes it starts from that work.`), makeButton("Go on with it", (button) => goOnWith(left, button)));
  if (task.by_hand && task.notes) item.append(makeElement("span", "detail", task.notes));
  if (!plan.solo) item.append(makeOwners(task));
  if (task.by_hand) item.append(makeButton("Mark as done", () => finishByHand(task)));
  else if (plan.line.waiting.some((one) => one.task === task.id)) item.append(makeElement("span", "detail holder", "Waits its turn on this laptop"));
  else if (!task.holder && getChosenAgent()) item.append(makeButton(isJobRunning() ? "Put it in line" : "Build it", async () => {
    const said = (await act("start", { what: "build", task: task.id, agent: getChosenAgent() }))?.said;
    if (said) showToast(said);
  }));
  return item;
}

// Whoever put the project online has its link at hand now. Later nobody remembers to write it down.
async function finishByHand(task) {
  if (task.by_hand && !plan.online && /online|deploy|\bhost|\blive\b/i.test(task.title)) {
    const field = Object.assign(makeElement("input"), { maxLength: 500, placeholder: "https://menu-guard.vercel.app" });
    field.setAttribute("aria-label", "The link");
    if (!await openDialog("What is its link?", "Judges open it, and the agents put it into the README and the answers. Leave this empty if the task has no link.", "Finish the task", field)) return;
    if (field.value.trim()) {
      const said = (await act("online", { link: field.value }))?.said;
      if (!said) return; // the page has said why
      if (!said.startsWith("Saved. ")) return tellPerson(`${said} The task stays open until then.`);
    }
  }
  act("task/change", { id: task.id, status: "done", result: `Marked as done by ${plan.me === "me" ? "you" : plan.me}` });
}

function makeOwners(task) {
  const change = (name) => (value) => act("task/change", { id: task.id, [name]: value });
  const people = [...new Set([...plan.people.map((person) => person.name), task.person].filter(Boolean))];
  const owners = makeElement("div", "owners");
  owners.append(
    makeMenu(`Who does "${task.title}"`, [["", "Anyone"], ...people.map((name) => [name, describePerson(name)])], task.person, change("person")),
  );
  if (!task.by_hand) owners.append(
    makeMenu(`Which agent does "${task.title}"`, [["", "Any agent"], ...plan.agents.filter((agent) => agent.here || !agent.left_out || agent.id === task.agent).map((agent) => [agent.id, agent.name])], task.agent, change("agent")),
  );
  return owners;
}

let tasksShown = localStorage.getItem("tasks-shown") || "all"; // or "mine"

function isMyTask(task) {
  return task.person === plan.me || Boolean(task.holder?.startsWith(`${plan.me}/`));
}

// Which tasks, and the buttons that move all of them at once.
function showToolbar(open) {
  const { tasks, solo, people, autopilot: pilot } = plan, isTeam = !solo && people.length > 1;
  const mine = open.filter((task) => task.person === plan.me && !task.by_hand).length, free = open.filter((task) => !task.holder && !task.by_hand);
  find("task-filter").hidden = !isTeam || !tasks.length;
  for (const [id, name, count] of [["all", "All tasks", tasks.length], ["mine", "My tasks", tasks.filter(isMyTask).length]]) {
    find(`tasks-${id}`).textContent = `${name} (${count})`;
    find(`tasks-${id}`).setAttribute("aria-pressed", tasksShown === id);
  }
  find("split-tasks").hidden = !isTeam || !free.some((task) => !task.person);
  find("pilot-tasks").hidden = pilot.on || !free.length;
  find("pilot-tasks").disabled = !getChosenAgent();
  find("pilot-tasks").textContent = mine ? `Let Autopilot do my ${mine === 1 ? "task" : `${mine} tasks`}` : "Let Autopilot do the tasks";
  find("pilot-tasks").dataset.scope = mine ? "mine" : "plan";
}

function showPlanTasks() {
  const { tasks, queue } = plan;
  find("push").checked = plan.pushes;
  find("tasks-block").hidden = !plan.idea;
  find("tasks-empty").hidden = Boolean(plan.idea);
  const done = tasks.filter((task) => task.status === "done");
  const open = tasks.filter((task) => task.status === "open");
  find("progress-text").textContent = tasks.length ? `${done.length} of ${tasks.length} tasks done` : "No tasks yet";
  find("progress-bar").style.width = `${tasks.length ? (done.length / tasks.length) * 100 : 0}%`;
  showToolbar(open);
  // While a plan for proof or a name is still missing, building can go on already.
  find("build-now").hidden = !open.some((task) => !task.holder && !task.by_hand) || !["evidence", "name"].includes(plan.step);
  find("start-build").disabled = !getChosenAgent();
  const place = (task) => (queue.includes(task.id) ? queue.indexOf(task.id) : queue.length); // in the order in which our agent takes them
  const showsMine = tasksShown === "mine" && !find("task-filter").hidden;
  const groups = [
    ["To do", open.filter((task) => !task.holder && !task.by_hand).sort((one, other) => place(one) - place(other)), "No free task right now."],
    ["In progress", open.filter((task) => task.holder), "Nobody has started one."],
    ["Needs a person", open.filter((task) => !task.holder && task.by_hand), "Nothing needs a person."],
    ["Done", done.toSorted((one, other) => other.changed - one.changed), "The first one is the hardest."],
  ].map(([title, group, empty]) => [title, showsMine ? group.filter(isMyTask) : group, showsMine ? "None of yours." : empty]);
  redraw("task-list", [groups, plan.next_task, plan.line.waiting, isJobRunning(), getChosenAgent(), plan.people.map((person) => person.name), plan.solo, plan.together.teammates.map((mate) => [mate.last, mate.planned, mate.planned && describeAgo(mate.saved)])], () => groups.map(([title, group, empty]) => {
    const column = makeElement("section"), list = makeElement("ul");
    list.append(...(group.length ? shorten(title, group.map(makeTask), title === "Done" ? 3 : 6) : [makeElement("li", "nobody", empty)]));
    column.append(makeElement("h3", "", `${title} (${group.length})`), list);
    return column;
  }));
}

for (const name of ["all", "mine"]) {
  find(`tasks-${name}`).addEventListener("click", () => {
    tasksShown = name;
    localStorage.setItem("tasks-shown", name);
    showPlanTasks();
  });
}
find("pilot-tasks").addEventListener("click", (event) => startPilot(event.target.dataset.scope));
find("split-tasks").addEventListener("click", async () => {
  if (!await askPerson("Share out the free tasks?", "Share them out", "Each of you gets a fair part of the tasks without a name. Names that somebody chose stay, and you can change every one.")) return;
  const said = (await act("tasks/split", {}))?.said;
  if (said) showToast(said);
});

// ---------- Team ----------

function showPeople() {
  const { people, me, solo, has_team: hasTeam } = plan;
  const states = { working: "Working", online: "Online", away: "Away", invited: "Invited" };
  redraw("people", [people, plan.agents, hasTeam, Math.floor(Date.now() / 60000)], () => people.map((person) => {
    const item = makeElement("li");
    const isUs = person.name === me;
    const agents = (isUs ? plan.agents.filter((agent) => agent.here).map((agent) => agent.id) : person.agents).map(getAgentName).join(", ");
    const used = Object.values(person.tokens).reduce((sum, tokens) => sum + tokens, 0);
    const name = me === "me" && isUs ? "You" : isUs ? `${person.name} (you)` : person.name;
    const face = makeElement("span", `face ${person.status}`, name[0].toUpperCase());
    face.setAttribute("aria-hidden", "true");
    const words = makeElement("div");
    words.append(
      makeElement("b", "", name), makeElement("span", `status ${person.status}`, states[person.status]),
      ...person.work.map((work) => makeElement("span", "work", describeWork(work))),
      ...(plan.old.includes(person.name) ? [makeElement("span", "notice", " Has an old Allnighter, which doesn't see who does what. They should install the new one now.")] : []),
    );
    if (person.status === "invited") words.append(makeElement("span", "detail", hasTeam ? "They have to accept GitHub's invitation, and run: allnighter team on" : "On your list. They can't see this plan yet."));
    else words.append(makeElement("span", "detail", [agents || "No agent yet", person.status === "away" && `here ${describeAgo(person.seen)}`, used && `${formatNumber(used)} new tokens used`].filter(Boolean).join(", ")));
    item.append(face, words);
    if (!isUs) item.append(makeButton("Remove", async () => {
      const lose = hasTeam ? " They lose the team's private repository on GitHub." : "";
      if (!await askPerson(`Remove ${person.name} from the team?`, `Remove ${person.name}`, `Their open tasks become free.${lose}`)) return;
      find("people-result").textContent = (await act("member/remove", { name: person.name }))?.said || "";
    }, "quiet"));
    return item;
  }));
  find("people-hint").hidden = !hasTeam;
  find("repository-text").textContent = plan.repository ? `This project is ${plan.repository}. If you know a better name now, change it. Your teammates' copies go on working.`
    : "This project is only on this laptop. Your teammates need it on GitHub before they can join. No idea yet? Any name works, and you can change it later."
      + (plan.usual_team.length && !solo ? ` GitHub invites your usual team to it: ${plan.usual_team.join(", ")}. They can read your unfinished work. You can change these names on Allnighter's first page.` : "");
  find("repository-label").textContent = plan.repository ? "New name" : "Name of the private repository";
  find("repository-button").textContent = plan.repository ? "Rename it" : "Create it on GitHub";
  find("repository").placeholder = plan.repository.split("/")[1] || plan.name;
  find("member-form").hidden = Boolean(solo);

  find("solo").hidden = !solo && !hasTeam && plan.installed.length < 2; // the box at the top asks the same
  find("solo-text").textContent = solo ? `You're playing solo with ${getAgentName(solo)}. The plan fits one person, nobody has to vote, and your other agents get no work here.`
    : hasTeam ? "This project is shared with a team. To play it alone, first leave the team in a terminal: allnighter team off"
    : "One person and one agent. The plan gets smaller, nobody has to vote, and only the agent that you choose works.";
  redraw("solo-buttons", [solo, hasTeam, plan.installed], () => (hasTeam ? [] : solo ? [makeButton("Stop playing solo", () => act("solo", { on: false }))]
    : plan.installed.map((agent) => makeButton(`Play solo with ${getAgentName(agent)}`, () => act("solo", { on: true, agent })))));
  redraw("learned", plan.lessons, () => (plan.lessons.length ? shorten("learned", makeItems(plan.lessons), 3) : [makeElement("li", "nobody", "Nothing yet. After this hackathon, write down what you would do differently.")]));
}

function showNotes() {
  redraw("notes", plan.notes, () => shorten("notes", plan.notes.map((note) => {
    const item = makeElement("li", "", note.text);
    item.append(makeElement("span", "detail", `${note.person === "me" ? "You" : note.person}, ${formatDay(note.time)}`));
    return item;
  }), 5));
}

// ---------- Forms and buttons ----------

async function saveAbout() { // whoever types and then starts the agent wants the agent to read it
  const text = find("about").value.trim();
  if (find("about-form").hidden || !text) return;
  await sendToAllnighter("plan/about", { text });
  find("about-form").reset();
}

function connectStart(buttonId, resultId, makeData) {
  find(buttonId).addEventListener("click", async () => {
    find(buttonId).disabled = true;
    const result = find(resultId);
    result.textContent = "";
    try {
      const data = await makeData();
      result.textContent = data ? (await sendToAllnighter("plan/start", data)).said : ""; // without data, the person changed their mind
      result.classList.remove("bad");
    } catch (error) {
      result.classList.add("bad");
      result.textContent = error.message;
    }
    await refresh();
    if (isJobRunning() && document.activeElement === document.body) find("job").focus(); // the button was off for a moment, and "Stop" is one Tab away
  });
}

connectForm("read-form", "plan/read", (fields) => ({ links: fields.links.value, pasted: fields.pasted.value, agent: getChosenAgent() }));
connectForm("about-form", "plan/about", (fields) => ({ text: fields.text.value }), "Saved. Every agent that looks for ideas reads it.");
connectForm("task-form", "plan/task", (fields) => ({ title: fields.title.value, done_when: fields.done_when.value, kind: fields.kind.value, by_hand: fields.by_hand.checked }), "Added.");
async function chooseFeaturesUntil() {
  const { brief } = plan;
  const total = (brief.deadline_time - brief.started) / 3600, now = Math.round((brief.deadline_time - brief.freeze_time) / 360) / 10;
  const hours = [...new Set([0, 1, 2, 3, 6, 12, 24, 48, now])].filter((number) => number === now || number < total).sort((a, b) => a - b);
  const field = makeMenu("New features stop", hours.map((number) => [String(number), number ? `${number} ${number === 1 ? "hour" : "hours"} before the deadline` : "No stop: build until the deadline"]), String(now), () => {});
  const said = `This counts for the whole team. From ${formatDay(brief.last_call)} on, the video and the form come first, whatever you choose, so that you can always hand something in. What one of you asks for is built in any case.`;
  if (await openDialog("Until when do the agents build new features?", said, "Save for the team", field)) await act("features-until", { hours: Number(field.value) });
}

find("mark-freeze").addEventListener("click", chooseFeaturesUntil);
find("rules-judges").addEventListener("click", (event) => {
  event.preventDefault();
  goTo("research", () => find("judges"));
});
connectForm("deadline-form", "plan/deadline", (fields) => ({ deadline: new Date(fields.deadline.value).toISOString() }), "Saved. Every agent works towards the new deadline.");
connectForm("note-form", "plan/note", (fields) => ({ text: fields.text.value }), "Saved.");
connectForm("learn-form", "plan/learn", (fields) => ({ text: fields.text.value }), "Saved. Your next hackathon starts with it.");
connectForm("member-form", "plan/member/add", async (fields) => {
  const name = fields.name.value.trim();
  const isSure = !plan.has_team || await askPerson(`Invite ${name} on GitHub?`, `Invite ${name}`, "They may then change this project's repository, and read the team's private one.");
  return isSure && { name };
});
connectForm("repository-form", "plan/repository", async (fields) => {
  const isSure = !plan.repository || await askPerson(`Rename ${plan.repository} on GitHub to ${fields.name.value.trim()}?`, "Rename it");
  return isSure && { name: fields.name.value };
});
let wantsTeam = false; // before there is a repository
find("start-team").addEventListener("click", async () => {
  if (!plan.repository) { // first the repository, then the team
    wantsTeam = true;
    placeChoice();
    goTo("team", () => find("repository"));
    return;
  }
  find("start-team").disabled = true;
  find("team-result").textContent = "Asking GitHub who is in your team.";
  try {
    const { said } = await sendToAllnighter("plan/team/look", {});
    find("team-result").textContent = "";
    if (await askPerson("Share this project with your team?", "Share it and join", said)) await sendToAllnighter("plan/start", { what: "team" });
  } catch (error) {
    find("team-result").textContent = error.message;
  }
  find("start-team").disabled = false;
  refresh();
});
find("start-solo").addEventListener("click", async () => {
  const agent = getChosenAgent();
  if (await askPerson(`Play alone with ${getAgentName(agent)}?`, "Play alone", "The plan gets smaller, nobody has to vote, and only this agent works. You can change it on the page Team.")) act("solo", { on: true, agent });
});
connectStart("start-step", "start-result", async () => {
  await saveAbout();
  return { what: plan.step in WITHOUT_AGENT ? plan.step : "step", agent: getChosenAgent() };
});
connectStart("start-council", "council-result", () => ({ what: "council" }));
connectStart("start-build", "build-result", () => ({ what: "build", agent: getChosenAgent() }));
find("start-together").addEventListener("click", async () => {
  await saveAbout();
  openAgent({ agent: getChosenAgent(), together: true });
});
find("push").addEventListener("change", () => act("push", { on: find("push").checked }));
find("start-fresh").addEventListener("click", async () => {
  if (!await askPerson(`Clear the plan of ${plan.brief.name} for the whole team?`, "Clear the plan", "The code stays. Rules, rivals, ideas, tasks, proof and the video move into .allnighter/old.")) return;
  find("fresh-result").textContent = (await act("fresh", {}))?.said || "";
});
connectStart("start-scan", "scan-result", () => ({ what: "scan" }));
connectStart("start-hunt", "scan-result", () => ({ what: "hunt", agent: getChosenAgent() }));
find("list-pasted").addEventListener("paste", (event) => {
  const field = event.target, links = keepLinks(event.clipboardData.getData("text/html"));
  if (field.selectionStart === 0 && field.selectionEnd === field.value.length) copiedLinks = ""; // this replaces everything
  else if (links && !copiedLinks) copiedLinks = keepLines(field.value);
  if (links || copiedLinks) copiedLinks += links || keepLines(event.clipboardData.getData("text/plain")); // people paste one page of a gallery after another
});
find("list-pasted").addEventListener("input", () => { if (!find("list-pasted").value) copiedLinks = ""; });
find("list-form").addEventListener("reset", () => { copiedLinks = ""; }); // only when the list has arrived
connectForm("list-form", "plan/start", (fields) => ({ what: "scan", link: fields.link.value, pasted: fields.pasted.value && (copiedLinks || fields.pasted.value) }), "Reading the list now.");
find("all-rivals").addEventListener("click", async () => {
  try {
    if (!showsAllRivals) allRivals = JSON.parse(await ask("/api/rivals"));
    showsAllRivals = !showsAllRivals;
  } catch (error) {
    tellPerson(error.message);
  }
  await refresh();
  find("all-rivals").scrollIntoView({ block: "nearest" });
});
find("free-step").addEventListener("click", async () => {
  const { step, holder } = plan; // the page goes on while the person reads the question
  if (await askPerson(`Has ${describeHolder(holder).replace("Your", "your")} stopped?`, "Take this step over", "Then the step is free again, and you can start it here.")) act("free", { name: step, holder });
});
find("allow-early").addEventListener("click", async () => {
  if (await askPerson("Do the rules allow code from before the start?", "Yes, start building", "Read them once more first. If they don't, commits from today can disqualify you.")) act("early", { on: true });
});
find("skip-step").addEventListener("click", async () => {
  const { step } = plan;
  if (await askPerson(`Skip the step "${STEPS[step][0]}"?`, "Skip this step", "The whole team goes on without it. You can still do it later.")) act("skip", { step });
});
