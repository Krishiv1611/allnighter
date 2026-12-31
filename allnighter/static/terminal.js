// The agents' real terminals inside the page. The programs run on this laptop (see terminal.py), and xterm.js draws them.

const TERMINAL_ENDED = 4000; // the server's word for "the program has ended"
const screens = {}; // {ID of a terminal: {screen, box, fit, socket, isOver}}
let shownTerminal = "";

async function openAgent(data) {
  const answer = await act("open", { ...data, here: !find("own-window").checked });
  if (answer?.terminal) showTerminal(answer.terminal);
}

function loadFile(tag, details) {
  return new Promise((resolve, reject) => {
    const file = Object.assign(document.createElement(tag), details);
    file.addEventListener("load", resolve);
    file.addEventListener("error", () => reject(new Error("The terminal couldn't be loaded. Is Allnighter still open?")));
    document.head.append(file);
  });
}

let library; // half a megabyte, so it's loaded with the first terminal
function loadLibrary() {
  library ??= Promise.all([
    loadFile("link", { rel: "stylesheet", href: "/static/xterm/xterm.css" }),
    loadFile("script", { src: "/static/xterm/xterm.js" }).then(() => loadFile("script", { src: "/static/xterm/addon-fit.js" })),
  ]).catch((error) => { library = undefined; throw error; });
  return library;
}

function handleKey(screen, event) {
  if (event.type !== "keydown") return true;
  if (event.key === "F6") {
    event.preventDefault();
    find("terminal-hide").focus();
    return false;
  }
  if (!event.ctrlKey || event.altKey) return true;
  if (event.key.toLowerCase() === "v") return false; // the browser pastes
  if (event.key.toLowerCase() === "c" && screen.hasSelection()) { // without a selection, Ctrl+C is for the program
    event.preventDefault();
    navigator.clipboard.writeText(screen.getSelection()).catch(() => {});
    screen.clearSelection();
    return false;
  }
  return true;
}

function drawTerminal(id) {
  const box = makeElement("div", "terminal-box");
  find("terminal-screen").append(box);
  const screen = new Terminal({ fontSize: 13, fontFamily: "Cascadia Mono, Consolas, monospace", theme: { background: "#16161a" } });
  const fit = new FitAddon.FitAddon();
  const entry = { screen, box, fit, socket: null, isOver: false, isOld: false };
  screen.loadAddon(fit);
  screen.open(box);
  screen.attachCustomKeyEventHandler((event) => handleKey(screen, event));
  const send = (message) => { if (entry.socket?.readyState === WebSocket.OPEN) entry.socket.send(JSON.stringify(message)); };
  screen.onData((text) => { if (!entry.isOld) send({ type: text }); });
  screen.onResize(({ rows, cols }) => send({ rows, cols }));
  entry.sendSize = () => send({ rows: screen.rows, cols: screen.cols });
  screens[id] = entry;
  connectTerminal(id);
  return entry;
}

function connectTerminal(id) {
  const entry = screens[id];
  entry.socket = new WebSocket(`ws://${location.host}/terminal/${id}`);
  entry.socket.addEventListener("open", () => entry.sendSize());
  entry.socket.addEventListener("message", (event) => {
    const { text, again } = JSON.parse(event.data);
    if (!again) return entry.screen.write(text);
    entry.isOld = true; // programs ask their terminal things, and answering an old question would type into the program
    entry.screen.reset();
    entry.screen.write(text, () => { entry.isOld = false; });
  });
  entry.socket.addEventListener("close", ({ code }) => {
    if (code === TERMINAL_ENDED) entry.isOver = true;
    else if (screens[id] === entry) setTimeout(() => { if (screens[id] === entry && plan.terminals.some((terminal) => terminal.id === id)) connectTerminal(id); }, 2000);
    describeTerminal();
  });
}

function describeTerminal() {
  const entry = screens[shownTerminal];
  if (!entry) return;
  find("terminal-state").textContent = entry.isOver ? "It has ended." : entry.socket.readyState > WebSocket.OPEN ? "Not connected. I try again." : "";
  find("terminal-end").textContent = entry.isOver ? "Close" : "End it";
  find("terminal-hint").hidden = entry.isOver;
}

function nameTerminal(terminal) {
  const same = plan.terminals.filter(({ agent }) => agent === terminal.agent);
  return getAgentName(terminal.agent) + (same.length > 1 ? ` ${same.indexOf(terminal) + 1}` : "");
}

async function showTerminal(id) {
  try {
    await loadLibrary();
  } catch (error) {
    tellPerson(error.message);
    return;
  }
  if (!find("talk").hidden) find("talk-close").click(); // all three have the same place
  closeTask();
  shownTerminal = id;
  sessionStorage.setItem("terminal", id); // after a reload it's open again
  find("terminal").hidden = false;
  const entry = screens[id] || drawTerminal(id);
  for (const [name, { box }] of Object.entries(screens)) box.hidden = name !== id;
  entry.fit.fit();
  entry.screen.focus();
  showTerminals();
  describeTerminal();
}

function hideTerminal() {
  sessionStorage.removeItem("terminal");
  find("terminal").hidden = true;
  showTerminals();
  if (!find("terminal-show").hidden) find("terminal-show").focus({ preventScroll: true });
}

async function endTerminal() {
  const id = shownTerminal;
  if (!screens[id].isOver) {
    if (!await askPerson("End this terminal?", "End it", "What the agent is doing right now stops. The conversation is saved, and you can open it again: on the page Agents, or on the page Now if it's a teammate's work.")) return;
    await act("terminal/end", { id });
  }
  screens[id].socket.close();
  screens[id].screen.dispose();
  screens[id].box.remove();
  delete screens[id];
  const next = plan.terminals.find((terminal) => terminal.id !== id);
  if (next) showTerminal(next.id);
  else hideTerminal();
}

// Called with every look at the plan.
function showTerminals() {
  const { terminals } = plan;
  const before = sessionStorage.getItem("terminal");
  if (before && !shownTerminal) { // the page was loaded again
    shownTerminal = before;
    if (terminals.some(({ id }) => id === before)) showTerminal(before);
    else sessionStorage.removeItem("terminal");
  }
  const isHidden = find("terminal").hidden, current = terminals.find(({ id }) => id === shownTerminal);
  find("terminal-show").hidden = !isHidden || !terminals.length;
  if (terminals.length) find("terminal-show").textContent = `Show ${nameTerminal(current || terminals[0])}`;
  if (current) find("terminal-title").textContent = nameTerminal(current);
  redraw("terminal-tabs", [terminals, shownTerminal], () => terminals.length < 2 ? [] : terminals.map((terminal) => {
    const tab = makeButton(nameTerminal(terminal), () => showTerminal(terminal.id), "quiet");
    tab.setAttribute("aria-pressed", String(terminal.id === shownTerminal));
    return tab;
  }));
}

find("terminal-show").addEventListener("click", () => showTerminal((plan.terminals.find(({ id }) => id === shownTerminal) || plan.terminals[0]).id));
find("terminal-hide").addEventListener("click", hideTerminal);
find("terminal-end").addEventListener("click", endTerminal);
new ResizeObserver(() => { if (!find("terminal").hidden) screens[shownTerminal]?.fit.fit(); }).observe(find("terminal-screen"));
find("own-window").checked = localStorage.getItem("own-window") === "yes";
find("own-window").addEventListener("change", () => localStorage.setItem("own-window", find("own-window").checked ? "yes" : "no"));
