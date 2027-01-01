// Talk to an agent: on the page Chat, and in the panel beside every other page. It answers, changes the plan, or does what you want.
// Both places show the same parts, which move between them. chat.js draws the messages.

const LOOK_EVERY = 1000; // milliseconds between two looks at what an agent does right now
const PLACEHOLDER = `Ask, or tell it what to build.${innerWidth < 500 ? "" : "  / for commands, @ for files"}`;
const TALK_MODES = { do: ["Do it", "Changes files and runs commands"], plan: ["Plan first", "Shows you a plan, and changes nothing"], answer: ["Only answer", "Reads, but changes nothing"] };
const COMMANDS = {
  "/next": "Do my next task", "/fix": "Repair what the tests found", "/test": "Run all tests", "/plan": "Show a plan first",
  "/explain": "Explain how a file works", "/rank": "Compare us with the rivals", "/new": "Start a new conversation",
};
let seenAnswers = Number(localStorage.getItem("seen-answers")); // the time of the newest answer that the person has seen
let talkMode = localStorage.getItem("talk-mode") in TALK_MODES ? localStorage.getItem("talk-mode") : "do";
let chosenChat = JSON.parse(localStorage.getItem("chat") || "null"); // {id, since}: the conversation that the person chose, and the newest message at that moment
let shownChat = null;
let staysAtEnd = true; // new steps push the old ones up, unless the person has scrolled back
let hints = []; // what the list above the field offers now: {name, detail, work}
let chosenHint = 0;
let newestSearch = 0;
let isLooking = false;
let pictures = []; // of the next message, as addresses that hold the picture itself

// ---------- Which conversation ----------

function getChat() {
  const newest = plan.talk.at(-1);
  if (chosenChat && (!newest || newest.time <= chosenChat.since || newest.chat === chosenChat.id)) return chosenChat.id;
  return newest?.chat || ""; // something was sent elsewhere, for example from the page Tasks
}

function chooseChat(id) {
  chosenChat = { id, since: plan.talk.at(-1)?.time || 0 };
  localStorage.setItem("chat", JSON.stringify(chosenChat));
  showTalk();
  find("talk-text").focus();
}

function startNewChat() {
  chooseChat([...crypto.getRandomValues(new Uint8Array(4))].map((number) => number.toString(16).padStart(2, "0")).join(""));
}

function listShownMessages() {
  return plan.talk.filter(({ chat }) => chat === getChat());
}

function findWorkingMessage() {
  return listShownMessages().findLast(({ state }) => state === "working");
}

function openEarlierChats() {
  const first = new Map();
  for (const message of plan.talk) if (!first.has(message.chat)) first.set(message.chat, message);
  openMenu(find("chat-earlier"), [...first.values()].reverse().slice(0, 12).map(({ chat, text, time }) => ({ name: text.slice(0, 70), detail: formatDay(time), chosen: chat === getChat(), work: () => chooseChat(chat) })));
}

// ---------- Drawing it ----------

function isChatShown() {
  return getPage() === "chat" || !find("talk").hidden;
}

function placeChat() {
  const isPage = getPage() === "chat", place = find(isPage ? "page-chat" : "talk"), chat = find("chat");
  if (isPage) find("talk").hidden = true;
  if (chat.parentElement === place) return;
  const hadFocus = find("talk").contains(document.activeElement) || chat.contains(document.activeElement);
  place.append(chat);
  shownChat = null; // so it begins at the end, because its scrolling was lost on the way
  if (hadFocus) find("talk-text").focus();
}

function drawLog() {
  const list = find("talk-list"), chat = getChat(), messages = listShownMessages(), isBusy = isJobRunning();
  if (chat !== shownChat) staysAtEnd = true;
  const parts = messages.map(drawMessage);
  if (isBusy || !messages.length) {
    const last = list.querySelector("#chat-last") || Object.assign(makeElement("div", "message"), { id: "chat-last" });
    last.style.flex = messages.length || isBusy ? "none" : "1";
    redraw("chat-last", isBusy ? [plan.job.name, plan.job.step, plan.step, live.known.size ? live.run : plan.autopilot.doings, plan.tasks] : [plan.agents, listChatIdeas()], () => [isBusy ? makeWatch() : makeChatStart()], last);
    parts.push(last);
  } else delete drawn["chat-last"];
  if (parts.length !== list.children.length || parts.some((part, index) => part !== list.children[index])) list.replaceChildren(...parts);
  if (staysAtEnd) list.scrollTop = list.scrollHeight;
  shownChat = chat;
}

function showTalk() {
  const { talk } = plan;
  placeChat();
  const newest = Math.max(0, ...talk.map((message) => message.ended || 0));
  if (isChatShown() && newest > seenAnswers) {
    seenAnswers = newest;
    localStorage.setItem("seen-answers", newest);
  }
  const unseen = talk.filter((message) => message.ended > seenAnswers).length, isBusy = talk.some(({ state }) => state === "working");
  redraw("talk-open", [unseen, isBusy], () => [isBusy && !unseen ? makeElement("span", "turning") : null, unseen ? `Ask (${unseen})` : "Ask"].filter(Boolean));
  drawChatHead();
  if (isChatShown()) drawLog();
  drawSend();
}

function drawChatHead() {
  const [first] = listShownMessages(), agents = plan.agents.filter((agent) => agent.here), hasOthers = plan.talk.some(({ chat }) => chat !== getChat());
  find("chat-head").hidden = !first && !hasOthers;
  find("chat-title").textContent = first?.text || "";
  find("chat-earlier").hidden = !hasOthers;
  find("chat-new").hidden = !first;
  redraw("talk-mode", talkMode, () => [TALK_MODES[talkMode][0], makeIcon("down")]);
  find("talk-mode").setAttribute("aria-label", `Way of working: ${TALK_MODES[talkMode][0]}`);
  const name = getTalkAgent() ? getAgentName(getTalkAgent()) : "No agent";
  redraw("talk-agent", name, () => [name, makeIcon("down")]);
  find("talk-agent").setAttribute("aria-label", `Who answers: ${name}`);
  find("talk-agent").disabled = !agents.length;
}

// With words in the field the button sends them. Without, it stops the agent that works.
function drawSend() {
  const hasText = Boolean(find("talk-text").value.trim() || pictures.length), isStop = !hasText && Boolean(plan && findWorkingMessage()), name = isStop ? "Stop" : "Send";
  redraw("talk-send", name, () => [makeIcon(name.toLowerCase())]);
  find("talk-send").setAttribute("aria-label", name);
  find("talk-send").disabled = !hasText && !isStop;
}

function growField() {
  const field = find("talk-text");
  field.style.height = "auto";
  field.style.height = `${Math.min(180, field.scrollHeight)}px`;
}

// ---------- What the agent does right now ----------

async function askTalk(path) {
  const response = await fetch(`/api/talk/${path}`).catch(() => null); // refresh() says it if Allnighter doesn't answer
  return response?.ok ? response.json() : null;
}

async function lookAtMessage(message) {
  const parts = getParts(message.id);
  if (!parts.isComplete) {
    const news = await askTalk(`${message.id}?after=${parts.next}&run=${parts.run}`);
    if (!news) return;
    Object.assign(parts, { run: news.run, next: news.next, tokens: news.tokens, doingNow: news.doing, isComplete: news.state !== "working" });
    drawSteps(parts, news.steps, parts.isComplete);
    if (parts.isComplete && message.state === "working") {
      find("chat-news").textContent = `${getAgentName(message.agent)} has answered.`;
      await refresh();
    }
  }
  const newest = Math.max(...plan.talk.map(({ ended, undone }) => undone || ended || 0)); // each later answer can change the same lines again
  if (message.changed && parts.changesAt !== newest && (parts.isOpen || listShownMessages().slice(-5).some(({ id }) => id === message.id))) {
    parts.changesAt = newest;
    parts.changes = await askTalk(`${message.id}/changes`);
  }
}

async function keepLooking() {
  if (plan && !isLooking && !document.hidden && isChatShown()) {
    isLooking = true;
    try {
      if (isJobRunning()) await lookAtLive();
      for (const { id } of listShownMessages()) await lookAtMessage(plan.talk.find((message) => message.id === id) || { id });
      drawLog();
    } catch (error) {
      console.error(error); // the next look may work again
    }
    isLooking = false;
  }
  setTimeout(keepLooking, LOOK_EVERY);
}

async function undoMessage(message) {
  const { files } = message.changed;
  if (!await askPerson("Undo these changes?", "Undo them", `The ${files === 1 ? "file gets" : `${files} files get`} back what this message changed. Everything else stays as it is.`)) return;
  const answer = await act("talk/undo", { id: message.id });
  if (answer) showToast(answer.said);
}

// ---------- Sending ----------

function getTalkAgent() {
  const saved = localStorage.getItem("talk-agent");
  return plan.agents.some((agent) => agent.here && agent.id === saved) ? saved : getChosenAgent();
}

function setTalkMode(mode) {
  talkMode = mode;
  localStorage.setItem("talk-mode", mode);
  drawChatHead();
}

function makeTalkData(text, mode) {
  return { text, mode, agent: getTalkAgent(), page: getPage() === "chat" ? "" : getPage(), chat: getChat() };
}

async function sendMessage(text, mode = talkMode, more = {}) {
  await act("talk", { ...makeTalkData(text, mode), ...more });
  find("talk-text").focus();
}

// The same message with its pictures. If it was cut off a moment ago, Claude Code goes on with what it knew.
async function sendAgain(message) {
  const sent = await Promise.all((message.pictures || []).map(async (_, number) => shrinkPicture(await (await fetch(`/api/talk/${message.id}/picture/${number}`)).blob()).catch(() => null)));
  sendMessage(message.text, message.mode, { chat: message.chat, pictures: sent.filter(Boolean) });
}

// ---------- Pictures: pasted anywhere, dropped on the chat, or chosen ----------

const MOST_PICTURES = 4, LONGEST_SIDE = 2000; // pixels. An agent sees no more than that

async function shrinkPicture(file) {
  const picture = await createImageBitmap(file), scale = Math.min(1, LONGEST_SIDE / Math.max(picture.width, picture.height));
  const canvas = Object.assign(document.createElement("canvas"), { width: Math.round(picture.width * scale), height: Math.round(picture.height * scale) });
  canvas.getContext("2d").drawImage(picture, 0, 0, canvas.width, canvas.height);
  const exact = canvas.toDataURL("image/png");
  return exact.length < 4_000_000 ? exact : canvas.toDataURL("image/jpeg", 0.88); // a photo
}

async function addPictures(files) {
  const added = await Promise.all([...files].filter((file) => file.type.startsWith("image/")).map((file) => shrinkPicture(file).catch(() => null)));
  if (added.includes(null)) showToast("One of these pictures can't be read.");
  if (pictures.length + added.length > MOST_PICTURES) showToast(`One message takes at most ${MOST_PICTURES} pictures.`);
  pictures = [...pictures, ...added.filter(Boolean)].slice(0, MOST_PICTURES);
  drawPictures();
  if (isChatShown()) find("talk-text").focus();
  else openTalk(true);
}

function drawPictures() {
  const box = find("talk-pictures");
  box.hidden = !pictures.length;
  box.replaceChildren(...pictures.map((address, number) => {
    const button = makeButton("", () => {
      pictures.splice(number, 1);
      drawPictures();
      find("talk-text").focus();
    });
    button.setAttribute("aria-label", `Remove picture ${number + 1}`);
    button.append(Object.assign(makeElement("img"), { src: address, alt: "" }), makeIcon("close"));
    return button;
  }));
  drawSend();
}

document.addEventListener("paste", (event) => {
  const files = [...event.clipboardData?.files || []].filter((file) => file.type.startsWith("image/"));
  if (!files.length || !plan || event.target.closest?.(".terminal-panel")) return;
  event.preventDefault();
  addPictures(files);
});
find("chat").addEventListener("dragover", (event) => { if (event.dataTransfer.types.includes("Files")) event.preventDefault(); });
find("chat").addEventListener("drop", (event) => {
  if (!event.dataTransfer.files.length) return;
  event.preventDefault(); // otherwise the browser opens the picture instead of this page
  addPictures(event.dataTransfer.files);
});
find("talk-files").addEventListener("change", ({ target }) => {
  addPictures(target.files);
  target.value = "";
});

// The same field as in the chat, on the page where a person looks first. The answer stands in the chat.
find("now-ask").addEventListener("submit", async (event) => {
  event.preventDefault();
  const field = find("now-ask-text"), text = field.value.trim();
  if (!text || !await act("talk", makeTalkData(text, "do"))) return;
  field.value = "";
  staysAtEnd = true;
  goTo("chat");
});

function writeAgain(mode, placeholder) {
  setTalkMode(mode);
  find("talk-text").placeholder = placeholder;
  find("talk-text").focus();
}

// Each one does what a button of the page does, or it is sent as a clear sentence.
async function runCommand(name, more = "") {
  const start = (what) => act("start", { what, agent: getTalkAgent() });
  if (name === "/next") return start(plan.next_task ? "build" : "step");
  if (name === "/test") return start("check");
  if (name === "/rank") return start("rank");
  if (name === "/new") return startNewChat();
  if (name === "/fix") return plan.step === "fix" ? start("step") : sendMessage("Run the tests, and repair what they and the last check of the project found.", "do");
  if (name === "/explain") return sendMessage(`Explain in plain words how ${more.replace(/^@/, "") || "this project"} works.`, "answer");
  return more ? sendMessage(more, "plan") : writeAgain("plan", "What should the plan be for?");
}

connectForm("talk-form", "plan/talk", async (fields) => {
  const text = fields.text.value.trim() || (pictures.length ? "Look at this picture." : ""), [, name, more] = text.match(/^(\/\w+)\s*([\s\S]*)$/) || [];
  closeHints();
  if (!text) {
    const working = findWorkingMessage();
    if (working) await act("talk/stop", { id: working.id });
    return null;
  }
  if (!(name in COMMANDS)) return { ...makeTalkData(text, talkMode), pictures };
  find("talk-form").reset();
  runCommand(name, more); // not waited for, because Enter does nothing until this function has ended
  return null;
});
find("talk-form").addEventListener("reset", () => setTimeout(() => { // the field is empty only after this event
  find("talk-text").placeholder = PLACEHOLDER;
  pictures = [];
  drawPictures();
  growField();
  staysAtEnd = true;
}));

// ---------- "/" lists the commands, and "@" the project's files ----------

function closeHints() {
  newestSearch += 1; // an answer that is still on its way comes too late
  hints = [];
  drawHints();
}

function drawHints() {
  const box = find("chat-hints"), field = find("talk-text");
  box.hidden = !hints.length;
  box.replaceChildren(...hints.map(({ name, detail }, index) => {
    const row = makeElement("div");
    Object.assign(row, { id: `hint-${index}`, role: "option", ariaSelected: String(index === chosenHint) });
    row.append(makeElement("b", "", name), ...(detail ? [makeElement("span", "", detail)] : []));
    row.addEventListener("mousedown", (event) => event.preventDefault()); // the field keeps the keyboard
    row.addEventListener("click", () => takeHint(index, true));
    return row;
  }));
  if (hints.length) field.setAttribute("aria-activedescendant", `hint-${chosenHint}`);
  else field.removeAttribute("aria-activedescendant");
  box.children[chosenHint]?.scrollIntoView({ block: "nearest" });
}

async function findHints() {
  const field = find("talk-text"), before = field.value.slice(0, field.selectionStart), command = before.match(/^\/\w*$/), file = before.match(/(?:^|\s)@([^\s@]*)$/);
  const search = ++newestSearch;
  let found = [];
  if (command) found = Object.entries(COMMANDS).filter(([name]) => name.startsWith(before)).map(([name, detail]) => ({ name, detail }));
  else if (file) {
    const response = await fetch(`/api/files?words=${encodeURIComponent(file[1])}`).catch(() => null);
    found = response?.ok ? (await response.json()).map((name) => ({ name, from: before.length - file[1].length })) : [];
  }
  if (search !== newestSearch) return; // the person has typed more meanwhile
  hints = found;
  chosenHint = 0;
  drawHints();
}

// isFinal: Enter or a click runs a command at once. Tab only writes it.
function takeHint(index, isFinal) {
  const { name, from } = hints[index], field = find("talk-text");
  closeHints();
  if (from !== undefined) {
    field.setRangeText(`${name} `, from, field.selectionStart, "end");
  } else {
    field.value = name === "/explain" ? `${name} @` : `${name} `;
    if (isFinal && name !== "/explain") return find("talk-form").requestSubmit(find("talk-send"));
  }
  field.dispatchEvent(new Event("input"));
}

function typeHint(text) {
  const field = find("talk-text");
  field.focus();
  field.setRangeText(text === "/" ? text : `${/(^|\s)$/.test(field.value.slice(0, field.selectionStart)) ? "" : " "}${text}`, field.selectionStart, field.selectionEnd, "end");
  field.dispatchEvent(new Event("input"));
}

function bringBack(field) {
  const before = plan.talk.map(({ text }) => text), at = before.lastIndexOf(field.dataset.back);
  const text = field.value ? before[at - 1] : before.at(-1);
  if (text === undefined) return;
  field.value = field.dataset.back = text;
  growField();
  drawSend();
}

find("talk-text").addEventListener("input", () => {
  growField();
  drawSend();
  findHints();
});
find("talk-text").addEventListener("blur", closeHints);
find("talk-text").addEventListener("keydown", (event) => {
  const field = event.target, { key } = event;
  if (event.isComposing) return;
  if (hints.length && ["ArrowDown", "ArrowUp", "Enter", "Tab", "Escape"].includes(key) && !event.shiftKey) {
    event.preventDefault();
    event.stopPropagation(); // Escape closes only this list
    if (key === "Escape") closeHints();
    else if (key.startsWith("Arrow")) {
      chosenHint = (chosenHint + (key === "ArrowDown" ? 1 : hints.length - 1)) % hints.length;
      drawHints();
    } else takeHint(chosenHint, key === "Enter");
  } else if (key === "Escape" && findWorkingMessage()) {
    event.stopPropagation();
    act("talk/stop", { id: findWorkingMessage().id });
  } else if (key === "ArrowUp" && plan && (!field.value || field.value === field.dataset.back)) {
    event.preventDefault();
    bringBack(field);
  } else if (key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    if (field.value.trim() || pictures.length) find("talk-form").requestSubmit(find("talk-send"));
  }
});

// ---------- Opening it, and its buttons ----------

function openTalk(isOpen) {
  if (getPage() === "chat") {
    if (isOpen) find("talk-text").focus();
    return;
  }
  if (isOpen) { // all three have the same place
    if (!find("terminal").hidden) hideTerminal();
    closeTask();
  }
  find("talk").hidden = !isOpen;
  find("talk-open").setAttribute("aria-expanded", isOpen);
  if (plan) showTalk();
  if (!isOpen) return find("talk-open").focus({ preventScroll: true });
  growField();
  find("talk-text").focus();
}

find("talk-open").addEventListener("click", () => openTalk(find("talk").hidden));
document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && !event.target.closest?.(".terminal-panel")) {
    event.preventDefault();
    openTalk(find("talk").hidden);
  }
});
find("talk-close").addEventListener("click", () => openTalk(false));
find("talk").addEventListener("keydown", (event) => {
  if (event.key === "Escape") openTalk(false);
});
find("talk-list").addEventListener("scroll", ({ target }) => { staysAtEnd = target.scrollHeight - target.scrollTop - target.clientHeight < 80; });
find("chat-new").addEventListener("click", startNewChat);
find("chat-earlier").addEventListener("click", openEarlierChats);
find("talk-mode").addEventListener("click", () => openMenu(find("talk-mode"), Object.entries(TALK_MODES).map(([id, [name, detail]]) => ({ name, detail, chosen: id === talkMode, work: () => setTalkMode(id) }))));
find("talk-agent").addEventListener("click", () => openMenu(find("talk-agent"), plan.agents.filter((agent) => agent.here).map(({ id, name }) => ({ name, chosen: id === getTalkAgent(), work: () => {
  localStorage.setItem("talk-agent", id);
  drawChatHead();
} }))));
find("chat-more").addEventListener("click", () => openMenu(find("chat-more"), [
  { name: "Add a picture", detail: "Or paste it on any page", icon: "plus", work: () => find("talk-files").click() },
  { name: "Mention a file", detail: "Or type @", icon: "file", work: () => typeHint("@") },
  { name: "Use a command", detail: "Or type / at the start", icon: "terminal", work: () => { find("talk-text").setSelectionRange(0, 0); typeHint("/"); } },
  { name: "Make a rule for every agent", detail: "Or type # at the start", icon: "team", work: () => { find("talk-text").setSelectionRange(0, 0); typeHint("# "); } },
]));
for (const [id, icon] of [["talk-expand", "expand"], ["talk-close", "close"], ["chat-more", "plus"]]) find(id).append(makeIcon(icon));
find("talk-text").placeholder = PLACEHOLDER;
keepLooking();
