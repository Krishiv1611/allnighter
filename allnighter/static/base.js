// Small helpers that every part of the page uses.

function find(id) {
  return document.getElementById(id);
}

// We always use textContent, so recorded text can never run as HTML.
function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

const SVG = "http://www.w3.org/2000/svg";

function makeShape(tag, attributes, text) {
  const shape = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) shape.setAttribute(name, value);
  if (text) shape.textContent = text;
  return shape;
}

function makeIcon(name) {
  const icon = makeShape("svg", { class: "icon", viewBox: "0 0 24 24", "aria-hidden": "true" });
  icon.append(makeShape("use", { href: `/static/icons.svg#${name}` }));
  return icon;
}

async function sendToAllnighter(path, data) {
  const response = await fetch(`/api/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Allnighter": "1" },
    body: JSON.stringify(data),
  }).catch(() => null);
  if (!response) throw new Error("Allnighter doesn't answer. Is it still open?");
  const answer = await response.json().catch(() => null); // no JSON: an error inside Allnighter
  if (!response.ok) throw new Error(typeof answer?.detail === "string" ? answer.detail : "Something went wrong inside Allnighter. Please try it again.");
  return answer;
}

// Copy a text, and say in `result` if it worked. Otherwise the text that stands in `source` is selected, so that the keyboard can copy it.
async function copyText(source, result) {
  try {
    await navigator.clipboard.writeText(source.textContent);
    result.className = "result";
    result.textContent = "Copied.";
  } catch {
    const details = source.closest("details");
    if (details) details.open = true;
    getSelection().selectAllChildren(source);
    result.className = "result bad";
    result.textContent = "This window may not copy. The text is selected now, so press Ctrl+C.";
  }
}

// Don't replace a menu or a text field while someone is using it, or text that someone has selected.
function isInUse(element) {
  const active = document.activeElement, selection = getSelection();
  if (!selection.isCollapsed && selection.containsNode(element, true)) return true;
  return ["SELECT", "INPUT", "TEXTAREA"].includes(active.tagName) && element.contains(active);
}

// The words that a person finds a part by: those of its row, and its own. A part that is drawn again has the same ones.
function getWords(part) {
  if (part.id) return part.id;
  const row = part.closest("li, article, section");
  const own = part.tagName === "DETAILS" ? [...(row || document).querySelectorAll("details")].indexOf(part) : part.getAttribute("aria-label") || part.textContent || part.value;
  return [row?.querySelector("b, h3, h4")?.textContent, part.tagName, own].join("|");
}

function focusPart(element, words) {
  const parts = [...element.querySelectorAll("a, button, select, input, textarea, summary")];
  parts.find((part) => getWords(part) === words)?.focus({ preventScroll: true });
}

// Draw a part again only if its data changed. What the person opened stays open, and the keyboard stays where it was.
const drawn = {};
function redraw(id, data, makeChildren, element = find(id)) {
  const text = JSON.stringify(data);
  if (drawn[id] === text || isInUse(element)) return;
  drawn[id] = text;
  const opened = new Set([...element.querySelectorAll("details[open]")].map(getWords));
  const active = document.activeElement !== element && element.contains(document.activeElement) && getWords(document.activeElement);
  element.replaceChildren(...makeChildren());
  for (const details of element.querySelectorAll("details")) if (opened.has(getWords(details))) details.open = true;
  if (active) focusPart(element, active);
}

// Only the first rows of a long list, and a button for the rest. A list that the person opened stays open.
const openLists = new Set();
function shorten(id, rows, count) {
  const rest = rows.slice(count);
  if (rest.length < 2) return rows; // the button needs as much room as one row
  const button = makeButton("", () => {
    openLists[openLists.has(id) ? "delete" : "add"](id);
    show();
    if (!openLists.has(id)) button.scrollIntoView({ block: "nearest" });
  }, "quiet");
  const show = () => {
    for (const row of rest) row.hidden = !openLists.has(id);
    button.textContent = openLists.has(id) ? "Show fewer" : `Show ${formatNumber(rest.length)} more`;
  };
  show();
  const last = makeElement(rows[0].tagName, "more");
  if (rows[0].cells) last.insertCell().colSpan = rows[0].cells.length; // a row of a table
  (last.firstChild || last).append(button);
  return [...rows, last];
}

// ---------- Small parts that look the same everywhere ----------

// A state in a pill. tone: "good", "warn", "bad", "link", or nothing for a quiet one.
function makeLabel(text, tone = "", icon = "") {
  const label = makeElement("span", `label ${tone}`.trim());
  label.append(...(icon ? [makeIcon(icon)] : []), text);
  return label;
}

// The first letter of a person, always in the same colour. Without a name: nobody has it yet.
function makeFace(name, isLarge = false) {
  const order = plan ? plan.people.map((person) => person.name).indexOf(name) : 0;
  const face = makeElement("span", `face ${name ? ["", "three", "two", "four"][Math.max(0, order) % 4] : "none"}${isLarge ? " large" : ""}`, name ? (name === "me" ? "You" : name)[0].toUpperCase() : "?");
  face.title = name ? describePerson(name) : "Nobody yet";
  face.setAttribute("aria-hidden", "true"); // the name stands beside it, or in a .for-readers
  return face;
}

// Nothing here yet: an icon, a title, one sentence, and at most one button or link.
function makeBlank(icon, title, text, action) {
  const blank = makeElement("div", "blank");
  blank.append(makeIcon(icon), makeElement("h2", "", title), makeElement("p", "", text), ...(action ? [action] : []));
  return blank;
}

// A box with a head. count and action stand at the right of its title.
function makeBox(title, ...children) {
  const box = makeElement("section", "box"), head = makeElement("header");
  head.append(makeElement("h2", "", title));
  box.append(head, ...children);
  return box;
}

// ---------- Menus: what people need less often stands behind one button ----------

// items: { name, detail, icon, work, href, chosen, danger }, and null for a line between them.
// The keyboard goes back to the button before `work` runs, so that a "Cancel" in a dialog leads back there too.
function openMenu(opener, items, empty = "") {
  if (opener.getAttribute("aria-expanded") === "true") return closeMenu();
  closeMenu();
  const menu = makeElement("div", "menu");
  menu.id = "open-menu";
  menu.popover = "auto";
  menu.append(...items.map((item) => {
    if (!item) return makeElement("hr");
    const row = item.href ? makeElement("a") : makeElement("button"), words = makeElement("span", "words", item.name);
    if (item.href) row.href = item.href;
    else row.type = "button";
    if (item.detail) words.append(makeElement("span", "detail", item.detail));
    if (item.danger) row.className = "danger";
    row.append(...(item.icon ? [makeIcon(item.icon)] : []), words);
    if (item.chosen) {
      const mark = makeIcon("done");
      mark.classList.add("chosen");
      row.append(mark, makeElement("span", "for-readers", " (chosen)"));
    }
    row.addEventListener("click", () => {
      closeMenu();
      item.work?.(opener);
    });
    return row;
  }), ...(items.length ? [] : [makeElement("p", "", empty)]));
  (opener.closest("dialog") || document.body).append(menu);
  const place = opener.getBoundingClientRect();
  opener.setAttribute("aria-expanded", "true");
  menu.opener = opener;
  menu.addEventListener("toggle", (event) => {
    if (event.newState !== "closed") return;
    opener.setAttribute("aria-expanded", "false");
    menu.remove();
  });
  menu.showPopover();
  const { offsetWidth: width, offsetHeight: height } = menu, fitsBelow = place.bottom + height + 12 < innerHeight;
  menu.style.top = `${fitsBelow ? place.bottom + 6 : Math.max(8, place.top - height - 6)}px`;
  menu.style.left = `${Math.max(8, Math.min(innerWidth - width - 8, place.left < innerWidth / 2 && place.left + width < innerWidth ? place.left : place.right - width))}px`;
  menu.querySelector("button, a")?.focus();
}

function closeMenu() {
  const menu = find("open-menu");
  if (!menu) return;
  const hadFocus = menu.contains(document.activeElement);
  menu.hidePopover();
  if (hadFocus) menu.opener.focus({ preventScroll: true });
}

document.addEventListener("keydown", (event) => {
  const menu = event.target.closest?.("#open-menu");
  if (!menu || !["ArrowDown", "ArrowUp", "Tab"].includes(event.key)) return;
  if (event.key === "Tab") return closeMenu();
  event.preventDefault();
  const rows = [...menu.querySelectorAll("button, a")], next = rows.indexOf(document.activeElement) + (event.key === "ArrowDown" ? 1 : -1);
  rows.at(next % rows.length).focus();
});

// The button with three dots. listItems runs when it's pressed, so the menu always shows the newest state.
function makeMore(label, listItems) {
  const button = makeButton("", () => openMenu(button, listItems().filter((item) => item !== false && item !== undefined)), "icon-button");
  button.setAttribute("aria-label", label);
  button.setAttribute("aria-haspopup", "true");
  button.append(makeIcon("more"));
  return button;
}

// ---------- Forms that open only when a person asks for them ----------

// <dialog id="task-dialog" aria-labelledby="..."> with a form in it. It closes when the form has worked, or with "Cancel".
function openForm(id) {
  const dialog = find(id);
  if (!dialog.querySelector(".dialog-buttons")) {
    const buttons = makeElement("div", "dialog-buttons"), form = dialog.querySelector("form"), send = form?.querySelector(":scope > button:last-of-type");
    buttons.append(makeButton(send ? "Cancel" : "Close", () => dialog.close()), ...(send ? [send] : []));
    if (send) send.classList.add("main");
    (form || dialog).append(buttons);
  }
  dialog.showModal();
  dialog.querySelector("input:not([type=hidden]), textarea, select")?.focus();
}

// ---------- Our own small windows, because the browser's can't say what their buttons do ----------

// Resolves to true only if the person pressed the button `action`. Its name says what happens: "Drop the task".
function openDialog(title, text, action, field) {
  const dialog = makeElement("dialog");
  const form = makeElement("form");
  form.method = "dialog";
  const leave = makeButton(action ? "Cancel" : "Close", () => dialog.close());
  const buttons = makeElement("div", "dialog-buttons");
  buttons.append(leave, ...(action ? [Object.assign(makeElement("button", "main", action), { value: "yes" })] : []));
  form.append(makeElement("h2", "", title), ...(text ? [makeElement("p", "", text)] : []), ...(field ? [field] : []), buttons);
  dialog.setAttribute("aria-label", title);
  dialog.append(form);
  document.body.append(dialog);
  dialog.showModal();
  (field || leave).focus(); // Enter alone changes nothing
  return new Promise((done) => dialog.addEventListener("close", () => {
    dialog.remove();
    done(dialog.returnValue === "yes");
  }));
}

function tellPerson(text) {
  return openDialog(text);
}

// One sentence at the edge of the window that goes away by itself: "Autopilot is on."
// With `undo` it has a button that takes the last action back, and stays longer.
let toastTimer = 0;
function showToast(text, undo) {
  clearTimeout(toastTimer);
  find("toast").textContent = text;
  if (undo) find("toast").append(makeButton("Undo", () => {
    find("toast").textContent = "";
    undo();
  }));
  toastTimer = setTimeout(() => { find("toast").textContent = ""; }, undo ? 10000 : 6000);
}

function askPerson(question, action, more = "") {
  return openDialog(question, more, action);
}

async function askForText(question, action) {
  const field = makeElement("input");
  field.required = true;
  field.setAttribute("aria-label", question);
  return (await openDialog(question, "", action, field)) ? field.value.trim() : "";
}

// ---------- Forms, numbers and times ----------

function formatNumber(number) {
  return number.toLocaleString("en"); // 3,000,000
}

function readNumber(field) {
  return Number(field.value.replace(/\D/g, ""));
}

// A browser shows no commas in its own field for numbers, and nobody can read 3000000. So these are text.
for (const field of document.querySelectorAll("[data-most]")) {
  field.addEventListener("change", () => {
    const { least, most } = field.dataset, number = readNumber(field);
    if (number) field.value = formatNumber(number);
    field.setCustomValidity(number >= least && number <= most ? "" : `Write a number between ${formatNumber(Number(least))} and ${formatNumber(Number(most))}.`);
  });
}

function makeOption(value, text, selected) {
  const option = makeElement("option", "", text);
  option.value = value;
  option.selected = option.defaultSelected = selected; // a form that is emptied goes back to it
  return option;
}

function makeButton(text, onClick, className = "") {
  const button = makeElement("button", className, text);
  button.type = "button";
  button.addEventListener("click", () => onClick(button));
  return button;
}

function formatTime(seconds, options = { hour: "2-digit", minute: "2-digit" }) {
  return new Date(seconds * 1000).toLocaleString([], options);
}

// "Wed, Dec 30, 05:06 AM", and with the year if it isn't this one.
function formatDate(seconds) {
  const year = new Date(seconds * 1000).getFullYear() === new Date().getFullYear() ? {} : { year: "numeric" };
  return formatTime(seconds, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", ...year });
}

// "Wed 03:45 AM". A weekday alone says nothing about a day that is further away.
function formatDay(seconds) {
  const isNear = Math.abs(seconds - Date.now() / 1000) < 6 * 24 * 3600;
  return isNear ? formatTime(seconds, { weekday: "short", hour: "2-digit", minute: "2-digit" }) : formatDate(seconds);
}

// Send a form, say what happened, and empty it if it worked.
function connectForm(id, path, makeData, doneText) {
  const form = find(id);
  const result = makeElement("p", "result");
  result.setAttribute("role", "status");
  form.append(result);
  form.addEventListener("input", () => { result.textContent = ""; }); // "Saved" beside a new text would be wrong
  let isSending = false;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (isSending) return; // two quick presses of Enter are one message
    const button = event.submitter || form.querySelector("button");
    isSending = true; // also while the page asks something
    try {
      const data = await makeData(form.elements);
      if (!data) return; // the person changed their mind
      button.disabled = true;
      const answer = await sendToAllnighter(path, data);
      result.className = "result";
      result.textContent = (path === "plan/start" && answer.said) || doneText || answer.said || "";
      const dialog = form.closest("dialog");
      if (dialog) {
        dialog.close();
        showToast(result.textContent);
        result.textContent = "";
      }
      if (path !== "plan/read") form.reset(); // reading can still fail, and then the person needs what they pasted
      if ("goesOn" in form.dataset) form.querySelector("textarea").focus(); // a chat
    } catch (error) {
      result.className = "result bad";
      result.textContent = error.message;
    } finally {
      isSending = button.disabled = false;
    }
    if (result.textContent) result.scrollIntoView({ block: "nearest" }); // a form at the edge of the window seemed to do nothing
    refresh();
  });
}
