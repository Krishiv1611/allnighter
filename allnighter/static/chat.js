// Draws the conversation: what was said, and each thing that the agent did for it. talk.js sends the messages, and asks for the steps.

const STEP_WORDS = { read: ["file", "Read"], edit: ["edit", "Changed"], run: ["terminal", "Ran"], search: ["search", "Searched"], own: ["spark", ""] };
const drawnMessages = {}; // {ID: the parts of a message, which stay, so that nothing that a person opened closes again}

// ---------- The agent's words. They come from outside, so this builds elements and never reads them as HTML ----------

const INLINE = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\[[^\]\n]+\]\(https?:\/\/[^)\s]+\)|https?:\/\/[^\s<>)]+)/;

function makeInline(text) {
  return text.split(INLINE).filter(Boolean).map((part) => {
    if (/^`[^`]+`$/.test(part)) return makeElement("code", "", part.slice(1, -1));
    if (/^\*\*[^*]+\*\*$/.test(part)) return makeElement("b", "", part.slice(2, -2));
    const link = part.match(/^\[([^\]]+)\]\((.+)\)$/);
    if (link) return makeLink(link[2], link[1]);
    return /^https?:\/\/\S+$/.test(part) ? makeLink(part, part) : document.createTextNode(part);
  });
}

// Paragraphs, lists and headings of a text without code blocks.
function makeParagraphs(text) {
  const parts = [];
  for (const line of text.split("\n")) {
    const item = line.match(/^\s*(?:[-*]|(\d+)[.)])\s+(.*)$/), last = parts.at(-1);
    if (!line.trim()) parts.push(null);
    else if (item) {
      const tag = item[1] ? "ol" : "ul", row = makeElement("li");
      row.append(...makeInline(item[2]));
      const before = last || (last === null && parts.at(-2)?.localName === tag ? parts.at(-2) : null); // an empty line between two items
      if (before?.localName === tag) before.append(row);
      else {
        const list = makeElement(tag);
        if (item[1]) list.start = Number(item[1]);
        list.append(row);
        parts.push(list);
      }
    } else if (last?.localName === "p") last.append("\n", ...makeInline(line));
    else if (last && /^\s/.test(line)) last.lastChild.append(" ", ...makeInline(line.trim())); // an item that goes on
    else {
      const heading = line.match(/^#{1,6}\s+(.*)$/), row = makeElement("p");
      row.append(...(heading ? [makeElement("b", "", heading[1])] : makeInline(line)));
      parts.push(row, ...(heading ? [null] : []));
    }
  }
  return parts.filter(Boolean);
}

function makeWords(text) {
  const box = makeElement("div", "words-of-agent");
  text.split(/^```.*\n?/m).forEach((part, index) => { // every second part is code
    if (index % 2) box.append(makeElement("pre", "", part.replace(/\n$/, "")));
    else box.append(...makeParagraphs(part));
  });
  return box;
}

// ---------- One thing that the agent did ----------

function makeCounts(plus, minus) {
  return [makeElement("span", "tone-good", `+${plus}`), makeElement("span", "tone-bad", `−${minus}`)];
}

function makeDiff({ lines, more, secret }) {
  const box = makeElement("div", "code");
  box.tabIndex = 0;
  if (secret) box.append(makeElement("div", "gap", "Not shown, because this file can hold keys."));
  box.append(...lines.map((line) => makeElement("div", line === "@@" ? "gap" : { "+": "add", "-": "cut" }[line[0]] || "", line === "@@" ? "..." : `${line[0] || " "} ${line.slice(1)}`)));
  if (more) box.append(makeElement("div", "gap", `${formatNumber(more)} more lines`));
  return box;
}

function makeOutputBox(text) {
  const box = makeElement("div", "code output");
  box.tabIndex = 0;
  box.append(...text.split("\n").map((line) => makeElement("div", "", line)));
  return box;
}

// What stands at the right of a step: how much, or if it worked.
function makeStepEnd(step, isOver) {
  if (!step.done) return isOver ? [] : [makeElement("span", "turning")];
  if (step.failed) return [makeElement("span", "tone-bad", step.kind === "run" ? "Failed" : "Didn't work")];
  if (step.kind === "edit") return step.plus || step.minus ? makeCounts(step.plus, step.minus) : [];
  if (step.kind === "run") return step.goes_on ? [makeElement("span", "", "Goes on")] : step.is_test ? [makeElement("span", "tone-good", "Passed")] : [];
  const what = step.kind === "read" ? "line" : "file";
  return step.count ? [makeElement("span", "", `${formatNumber(step.count)} ${what}${step.count === 1 ? "" : "s"}`)] : [];
}

// A row that opens if there is something inside.
function makeTool(icon, name, what, end, ...inside) {
  const row = makeElement(inside.length ? "details" : "div", "tool"), head = inside.length ? makeElement("summary") : row, right = makeElement("span", "end");
  right.append(...end);
  head.append(makeIcon(icon), ...(name ? [makeElement("b", "", name)] : []), makeElement(name ? "code" : "span", "", what), right);
  if (inside.length) row.append(head, ...inside);
  return row;
}

function makeTicks(title, items, isOver) {
  const box = makeElement("div", "todo"), list = makeElement("ul", "ticks"), done = items.filter(({ state }) => state === "completed").length;
  list.append(...items.map(({ text, state }) => {
    const isNow = state === "in_progress", item = makeElement("li", isNow ? "is-now" : "");
    const mark = isNow && !isOver ? makeElement("span", "turning") : makeIcon(state === "completed" ? "done" : "todo");
    if (state === "completed") mark.classList.add("tone-good");
    item.append(mark, makeElement("span", "", text), makeElement("span", "for-readers", state === "completed" ? " (done)" : isNow ? " (now)" : ""));
    return item;
  }));
  box.append(makeElement("b", "", title), " ", makeElement("span", "tone-muted", `${done} of ${items.length}`), list);
  return box;
}

function makeStep(step, isOver) {
  if (step.kind === "say") return makeWords(step.text);
  if (step.kind === "todo") return makeTicks("To do", step.items, isOver);
  const [icon, name] = STEP_WORDS[step.kind] || ["spark", ""];
  const inside = [];
  if (step.kind === "run" && step.words) inside.push(step.words);
  if (step.kind === "run" && /\n/.test(step.what)) inside.push(step.what); // the row shows only its first line
  const boxes = inside.length ? [makeOutputBox(inside.join("\n"))] : [];
  if (step.lines?.length || step.secret) boxes.push(makeDiff(step));
  if (step.output) boxes.push(makeOutputBox(step.output));
  return makeTool(icon, step.kind === "edit" && step.is_new ? "Made" : name, step.what.split("\n")[0], makeStepEnd(step, isOver), ...boxes);
}

// ---------- One message with everything below it ----------

// The lead agent hears this from Allnighter or from another agent, and not from the person.
function isFromAgents(message) {
  return message.mode === "check" || message.mode === "ask";
}

function describeKind(message) {
  if (message.mode === "check") return "Allnighter asks your lead agent";
  if (message.mode === "ask") return `${getAgentName(message.by) || "An agent"} asks your lead agent`;
  if (message.mode === "plan") return "Plan first";
  if (message.mode === "answer") return "Only answer";
  if (message.alone === false) return message.state === "working" ? "Another agent works on the project, so this one answers, changes the plan or passes your words on" : "Passed on, because another agent worked on the project";
  return "";
}

function drawSaid(parts, message) {
  parts.said.classList.toggle("from-agents", isFromAgents(message));
  redraw(`said-${message.id}`, [message.text, describeKind(message)], () => {
    const kind = describeKind(message), pictures = (message.pictures || []).map((_, number) => `/api/talk/${message.id}/picture/${number}`);
    return [...(kind ? [makeElement("small", "", kind)] : []), message.text, ...(pictures.length ? [makePictures(pictures.map((address, number) => {
      const link = Object.assign(makeElement("a"), { href: address, target: "_blank", rel: "noopener" });
      link.append(Object.assign(makeElement("img"), { src: address, alt: `Picture ${number + 1}` }));
      return link;
    }))] : [])];
  }, parts.said);
}

function makePictures(parts) {
  const box = makeElement("div", "pictures");
  box.append(...parts);
  return box;
}

// steps: only those that are new or changed. What a person opened stays open.
function drawSteps(parts, steps, isOver) {
  for (const step of steps) {
    const text = JSON.stringify([step, isOver]), known = parts.known.get(step.id);
    if (known?.text === text) continue;
    const row = makeStep(step, isOver);
    if (known?.row.open) row.open = true;
    if (!known) parts.steps.append(row);
    else if (known.row.contains(document.activeElement)) {
      known.row.replaceWith(row);
      row.querySelector("summary")?.focus({ preventScroll: true });
    } else known.row.replaceWith(row);
    parts.known.set(step.id, { step, text, row });
  }
}

function makeFileRows({ files, more }) {
  const box = makeElement("div", "file-changes");
  box.append(...files.map((file) => makeTool("file", file.is_new ? "Made" : file.is_gone ? "Deleted" : "Changed", file.name, makeCounts(file.plus, file.minus), file.is_picture ? makeOutputBox("This isn't a text, so there are no lines to show.") : makeDiff(file))));
  if (files.length === 1) box.firstChild.open = true;
  if (more) box.append(makeElement("p", "detail", `And ${more} more files.`));
  return box;
}

function makeChanges(message, parts) {
  const { files, plus, minus } = message.changed, { changes } = parts;
  const box = makeElement("div", "message-end"), words = makeElement("b", "", `${files} ${files === 1 ? "file" : "files"} changed `), list = makeElement("div");
  words.append(...makeCounts(plus, minus).flatMap((count) => [count, " "]));
  const see = makeButton(parts.isOpen ? "Hide the changes" : "See the changes", () => {
    parts.isOpen = !parts.isOpen;
    drawEnd(parts, message);
  });
  box.append(makeIcon("file"), words);
  if (message.undone) box.append(makeLabel("Undone", "", "undo"));
  else if (changes && !changes.problem) box.append(makeButton("Undo", () => undoMessage(message), "quiet"));
  box.append(see);
  if (!message.undone && changes?.problem) box.append(makeElement("span", "detail", changes.problem));
  if (parts.isOpen && changes) list.append(makeFileRows(changes));
  return [box, ...(list.firstChild ? [list] : [])];
}

function drawEnd(parts, message) {
  const isLast = plan.talk.filter(({ chat }) => chat === message.chat).at(-1).id === message.id;
  redraw(`end-${message.id}`, [message.state, message.answer, message.changed, message.undone, message.surprise, parts.changes, parts.isOpen, isLast], () => {
    if (message.state === "working") return [];
    const rows = [message.stopped ? makeElement("p", "tone-muted", "You stopped it.") : message.state === "failed" ? makeElement("p", "tone-bad", message.answer) : makeWords(message.answer)];
    if (message.surprise) rows.push(makeElement("p", "careful", `It had no right to change anything, but these files changed meanwhile: ${message.surprise.join(", ")}. If that wasn't you, look at them.`));
    if (message.changed) rows.push(...makeChanges(message, parts));
    if (isLast && message.mode === "plan" && message.state === "answered") {
      const buttons = makeElement("div", "buttons");
      buttons.append(makeButton("Do it", () => sendMessage("Do it, as in this plan.", "do"), "main"), makeButton("Change the plan", () => writeAgain("plan", "What should be different?"), "quiet"));
      rows.push(buttons);
    }
    const wasRepeated = plan.talk.some(({ text, time }) => time > message.time && text === message.text);
    if ((isLast || message.cut) && message.state === "failed" && !wasRepeated && !isFromAgents(message)) rows.push(makeButton("Send it again", () => sendAgain(message)));
    return rows;
  }, parts.end);
}

// "Runs the tests, 12 s, 3.4k tokens", and a button that stops it.
function drawDoing(parts, message) {
  const isWorking = message.state === "working";
  parts.doing.hidden = !isWorking;
  if (!isWorking) return;
  if (!parts.doing.firstChild) {
    parts.doing.append(makeElement("span", "turning"), makeElement("span"), ...(isFromAgents(message) ? [] : [makeButton("Stop", () => act("talk/stop", { id: message.id }), "quiet")]));
  }
  const step = [...parts.known.values()].at(-1)?.step, facts = [describeDuration(Date.now() / 1000 - message.time)];
  if (parts.tokens) facts.push(`${parts.tokens < 1000 ? parts.tokens : `${(parts.tokens / 1000).toFixed(1)}k`} tokens`);
  const what = parts.doingNow || message.doing || (step ? "Thinks about it" : "It starts with your plan");
  parts.doing.children[1].textContent = [what.replace(/\.$/, "").slice(0, 120), ...facts].join(" · ");
}

function getParts(id) {
  if (!drawnMessages[id]) {
    const box = makeElement("article", "message"), parts = { box, said: makeElement("div", "said"), steps: makeElement("div", "message-steps"), end: makeElement("div", "message reply"), doing: makeElement("div", "doing-now"), known: new Map(), run: 0, next: 0, tokens: 0 };
    box.append(parts.said, parts.steps, parts.end, parts.doing);
    drawnMessages[id] = parts;
  }
  return drawnMessages[id];
}

function drawMessage(message) {
  const parts = getParts(message.id), isOver = message.state !== "working";
  drawSaid(parts, message);
  drawSteps(parts, [...parts.known.values()].map(({ step }) => step), isOver);
  drawEnd(parts, message);
  drawDoing(parts, message);
  return parts.box;
}

// ---------- Nothing said yet: some ideas, or what works right now ----------

// Three things that fit how the plan stands. Each is [title, detail, work].
function listChatIdeas() {
  const { brief, idea, check, next_task: next, tasks, ranking } = plan;
  const problem = check && !check.is_old && check.problems[0], task = tasks.find(({ id }) => id === next);
  return [
    !brief && ["Read the hackathon first", "Paste its link on the page Rules", () => { location.hash = "#/rules"; }],
    problem && ["Repair what the tests found", problem, () => runCommand("/fix")],
    task && ["Do my next task", task.title, () => runCommand("/next")],
    brief && !idea && ["What would win here?", "Only answers, changes nothing", () => sendMessage("What kind of project would win this hackathon, and why?", "answer")],
    idea && ["What would judges criticise?", "Only answers, changes nothing", () => sendMessage(ranking ? "What would these judges criticise most about our project today?" : "What would judges criticise about our project today?", "answer")],
    ["What should we do next?", "Only answers, changes nothing", () => sendMessage("What should we do next, and why?", "answer")],
    ["Explain this project", "Only answers, changes nothing", () => runCommand("/explain", "this project")],
  ].filter(Boolean).slice(0, 3);
}

function makeChatStart() {
  const box = makeElement("div", "chat-start"), ideas = makeElement("div", "chat-ideas");
  const hasAgent = plan.agents.some((agent) => agent.here);
  ideas.append(...listChatIdeas().map(([title, detail, work]) => {
    const button = makeButton("", work);
    button.append(makeElement("b", "", title), makeElement("span", "detail", detail.length > 90 ? `${detail.slice(0, 90)}...` : detail));
    return button;
  }));
  box.append(makeElement("h2", "", "What should we build next?"), makeElement("p", "", hasAgent ? "This agent leads your project. It remembers what you want, directs the others and checks their work." : "Install an agent on this laptop first. The page Agents says what to do."), ...(hasAgent ? [ideas] : []));
  return box;
}

const live = { run: 0, next: 0, known: new Map(), steps: makeElement("div", "message-steps") }; // what the agent does in the step that runs

async function lookAtLive() {
  const news = await askTalk(`now?after=${live.next}&run=${live.run}`);
  if (!news) return;
  if (news.run !== live.run) { // another step has begun
    live.known.clear();
    live.steps.replaceChildren();
  }
  Object.assign(live, { run: news.run, next: news.next });
  drawSteps(live, news.steps, false);
}

// Autopilot, or a step that somebody started: its title, and the last things that it did.
function makeWatch() {
  const { job, autopilot, step } = plan, isPilot = job.name === "autopilot", box = makeElement("div", "watch"), label = makeLabel(isPilot ? "Autopilot is working" : "Working", "good"), now = makeElement("div", "doing-now");
  label.prepend(makeElement("span", "turning"));
  const doings = autopilot.doings.length ? autopilot.doings : ["Starts"];
  const task = step === "build" && plan.tasks.find(({ holder }) => holder.startsWith(`${plan.me}/`));
  const title = task ? task.title : isPilot || job.name === "step" ? STEPS[job.step || step]?.[0] : JOB_NAMES[job.name];
  const list = live.known.size ? makeElement("div", "live-steps") : makeTicks(title || JOB_NAMES[job.name], doings.map((text, index) => ({ text, state: index < doings.length - 1 ? "completed" : "in_progress" })));
  if (live.known.size) list.append(makeElement("b", "", title || JOB_NAMES[job.name]), live.steps); // everything that it does, as in an answer
  else list.children[1].remove(); // nobody knows how many there will be
  now.append(makeElement("span", "", "You can write below at any time. Your message goes to another agent, which passes it on."), makeButton("Stop", () => find("job-stop").click(), "quiet"));
  box.append(label, list, now);
  return box;
}
