// "Keys and settings" on the People page. The page gets names and states, and never a value.

const KEY_STATES = {
  same: ["here", "Same as the team's"],
  coming: ["stopped", "On its way"],
  different: ["stopped", "Yours is different"],
  removed: ["stopped", "Not on this laptop"],
  here: ["here", "Only on this laptop"],
  example: ["", "Not set"],
  missing: ["stopped", "Empty"],
};

function describeKey(key) {
  const by = key.by && (key.by !== plan.me ? `${key.by} shares it` : key.state === "same" ? "" : "You share it");
  return [
    by && (key.state === "coming" ? `${by}. It arrives while their Allnighter is open` : by),
    key.state === "example" && `The example says: ${key.example}`,
    !key.by && key.others.length && `${key.others.join(" and ")} ${key.others.length === 1 ? "has" : "have"} it`,
    key.rule && !key.by && `Everybody needs their own. The rules say: ${key.rule}`,
    key.hint,
  ].filter(Boolean).map((part) => part.replace(/[.:]?$/, ".")).join(" ");
}

async function shareKeys(keys, button) {
  const personal = keys.filter((key) => key.rule);
  if (personal.length && !await askPerson(`Did the organisers allow your team to share ${personal[0].id}?`, "Yes, share it", `The rules say: ${personal[0].rule}`)) return;
  await waitWith(button, "Locking...", async () => {
    find("keys-result").textContent = (await act("settings/share", { ids: keys.map((key) => key.id), allowed: personal.length > 0 }))?.said || "";
  });
}

function typeKey(key) {
  const field = find("keys-text");
  field.value = `${field.value.trim() ? `${field.value.trimEnd()}\n` : ""}${key.id.split("/").pop()}=`;
  field.focus();
  field.scrollIntoView({ block: "center" });
}

function makeKey(key) {
  const item = makeElement("li");
  const words = makeElement("div"), buttons = makeElement("div", "buttons");
  const [look, state] = KEY_STATES[key.state];
  const shown = key.state === "here" && !plan.has_team ? "On this laptop" : key.state === "same" && key.by === plan.me ? "Shared with the team" : state;
  words.append(makeElement("b", "", key.id), makeLabel(shown, look === "here" ? "good" : look ? "warn" : ""), makeElement("span", "detail", describeKey(key)));
  if (["different", "removed"].includes(key.state)) {
    buttons.append(makeButton("Use the team's", async () => {
      if (key.state === "different" && !await askPerson(`Replace your ${key.id}?`, "Use the team's", "Your own value is gone then. The team's comes in its place.")) return;
      find("keys-result").textContent = (await act("settings/theirs", { id: key.id }))?.said || "";
    }));
  }
  if (plan.has_team && ["here", "different"].includes(key.state)) buttons.append(makeButton(key.by ? "Share mine instead" : "Share", (button) => shareKeys([key], button), key.rule ? "quiet" : ""));
  buttons.append(makeButton(["missing", "example", "coming", "removed"].includes(key.state) ? "Type it" : "Change", () => typeKey(key), "quiet"));
  if (key.by) buttons.append(makeButton("Stop sharing", async () => {
    if (!await askPerson(`Stop sharing ${key.id}?`, "Stop sharing", "Laptops that have it keep it. New teammates don't get it.")) return;
    find("keys-result").textContent = (await act("settings/stop", { id: key.id }))?.said || "";
  }, "quiet"));
  item.append(words, buttons);
  return item;
}

function showKeys() {
  const { list, problem } = plan.settings;
  find("keys-hint").textContent = plan.has_team ? "Type each one once. Allnighter writes it into .env on this laptop and on your teammates' laptops."
    : "Type each one here, and Allnighter writes it into the right .env file. As soon as you have a team, you can share them with one click.";
  find("keys-share-row").hidden = !plan.has_team;
  find("keys-problem").hidden = !problem;
  find("keys-problem").textContent = problem;
  const order = ["different", "removed", "missing", "coming", "here", "same", "example"];
  const sorted = [...list].sort((one, other) => order.indexOf(one.state) - order.indexOf(other.state));
  redraw("keys-list", [sorted, plan.has_team, plan.me], () => (sorted.length ? shorten("keys-list", sorted.map(makeKey), 6)
    : [makeElement("li", "nobody", "This project needs none yet. The names in its .env.example will stand here.")]));
  const open = sorted.filter((key) => key.state === "here" && !key.rule);
  redraw("keys-all", [open.map((key) => key.id), plan.has_team], () => (plan.has_team && open.length > 1 ? [makeButton(`Share all ${open.length} with the team`, (button) => shareKeys(open, button))] : []));
}

connectForm("keys-form", "plan/settings", (fields) => ({ text: fields.text.value, share: plan.has_team && fields.share.checked }));
