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

function makeSticker(page) {
  const sticker = makeShape("svg", { class: "sticker", viewBox: "0 0 100 100", "aria-hidden": "true" });
  sticker.append(makeShape("use", { href: `/static/stickers.svg#${page}` }));
  return sticker;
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
    getSelection().selectAllChildren(source);
    result.className = "result bad";
    result.textContent = "This window may not copy. The text is selected now, so press Ctrl+C.";
  }
}

// Don't replace a menu or a text field while someone is using it.
function isInUse(element) {
  const active = document.activeElement;
  return ["SELECT", "INPUT", "TEXTAREA"].includes(active.tagName) && element.contains(active);
}

// Draw a part again only if its data changed. Otherwise the focus and the selected text would get lost.
const drawn = {};
function redraw(id, data, makeChildren, element = find(id)) {
  const text = JSON.stringify(data);
  if (drawn[id] === text || isInUse(element)) return;
  drawn[id] = text;
  element.replaceChildren(...makeChildren());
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

// Send a form, say what happened, and empty it if it worked.
function connectForm(id, path, makeData, doneText) {
  const form = find(id);
  const result = makeElement("p", "result");
  result.setAttribute("role", "status");
  form.append(result);
  let isSending = false;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (isSending) return; // two quick presses of Enter are one message
    const button = event.submitter || form.querySelector("button");
    const data = makeData(form.elements);
    if (!data) return; // the person changed their mind
    isSending = button.disabled = true;
    try {
      const answer = await sendToAllnighter(path, data);
      result.className = "result";
      result.textContent = doneText || answer.said;
      if (path !== "plan/read") form.reset(); // reading can still fail, and then the person needs what they pasted
      if ("goesOn" in form.dataset) form.querySelector("textarea").focus(); // a chat
      else document.activeElement.blur();
    } catch (error) {
      result.className = "result bad";
      result.textContent = error.message;
    }
    isSending = button.disabled = false;
    refresh();
  });
}
