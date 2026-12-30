// The page "Proof": what we can show the judges, and what would convince them.

// The place of a proof: a link, a file that opens in a new tab, or only its name if it isn't on this laptop.
function makeSource({ id, shown, proof }) {
  if (shown === "link") return makeLink(proof, proof);
  return shown ? Object.assign(makeElement("a", "", proof), { href: `/api/proof/${id}`, target: "_blank", rel: "noopener noreferrer" }) : proof;
}

// Nobody can confirm what they can't see, so the window shows it.
async function confirmClaim(item) {
  const link = item.shown === "picture" ? makeSource(item) : makeElement("p");
  if (item.shown === "picture") {
    link.className = "proof-picture";
    link.replaceChildren(Object.assign(makeElement("img"), { src: link.href, alt: item.proof }));
  } else link.append("Open it first: ", makeSource(item));
  link.tabIndex = -1;
  if (await openDialog(`Does this show it: ${item.claim}?`, "Your video and your answers repeat what you confirm here.", "Yes, it shows this", link)) act("evidence/confirm", { id: item.id });
}

async function stopRun(item) {
  if (await askPerson(`Stop the run "${item.claim}"?`, "Stop the run", "What happened until now is saved. To go on, somebody has to start it again.")) act("evidence/stop", { id: item.id });
}

function makeClaim(item) {
  const waits = item.attached && !item.verified && !item.running, isHere = Boolean(item.shown);
  const [icon, tone, state] = item.verified ? ["done", "good", "Confirmed"] : item.running ? ["clock", "link", "Running"] : item.attached ? ["person", "warn", "Not confirmed"] : ["bad", "bad", "Not confirmed"];
  const source = makeElement("span", "detail", `${capitalize(item.how)}. `);
  source.append(makeSource(item), waits && !isHere ? ". This file isn't on this laptop yet, so somebody who has it must confirm it." : "");
  const right = waits && isHere ? makeButton("Confirm", () => confirmClaim(item)) : makeLabel(state, tone);
  return makeResult(icon, tone, item.claim, source, right, ...(item.running ? [makeButton("Stop", () => stopRun(item))] : []));
}

function showEvidence() {
  const { evidence, proof_plan: chosen, idea } = plan, waits = (item) => !item.verified && (item.attached || item.running);
  placeButton("proof", "add-proof", !evidence.length && {
    icon: "proof", title: "No proof yet", text: "One strong proof beats ten claims. Add a merged pull request, a link or a file. The agents collect more by themselves.",
  });
  find("claims-block").hidden = !evidence.length;
  find("claims-count").textContent = `${evidence.filter((item) => item.verified).length} of ${evidence.length} confirmed`;
  redraw("evidence", evidence, () => (evidence.length ? shorten("evidence", [...evidence.filter(waits), ...evidence.filter((item) => !waits(item))].map(makeClaim), 6) : []));
  showProofPlan(chosen, idea);
  showRivalProof();
}

// ---------- What would convince these judges ----------

function describeProofState(proof) {
  const task = plan.tasks.find(({ id }) => id === proof.task), result = plan.evidence.findLast((entry) => entry.task === proof.task);
  if (result) return result.verified ? ["done", "good", "Confirmed"] : result.running ? ["clock", "link", "Running"] : ["person", "warn", "Not confirmed"];
  if (!task || task.status === "dropped") return ["close", "muted", "Dropped"];
  if (task.holder) return ["clock", "link", `${describeHolder(task.holder)} is on it`];
  return proof.by_hand ? ["person", "warn", "Needs one of you"] : ["todo", "muted", "An agent does it"];
}

function makeProof(proof) {
  const [icon, tone, state] = describeProofState(proof), task = plan.tasks.find(({ id }) => id === proof.task);
  const time = `About ${describeDuration(proof.hours * 3600)}${proof.minutes ? `, with ${Math.round(proof.minutes)} minutes of your time` : ""}`;
  const details = makeElement("details"), change = (status) => act("task/change", { id: task.id, status });
  details.append(makeElement("summary", "", "Why this one"), makeElement("p", "", proof.why), makeElement("p", "detail", `${time}. A judge could doubt it: ${proof.doubt}`));
  const row = makeResult(icon, tone, proof.claim, proof.how, makeLabel(state, tone === "muted" ? "" : tone));
  row.querySelector(".words").append(details);
  if (task?.status === "open") row.append(makeMore(`More for "${proof.claim}"`, () => [{
    name: "Drop it", detail: "Nobody works on it any more", icon: "delete", work: async () => {
      if (await change("dropped")) showToast("Dropped.", () => change("open"));
    },
  }]));
  return row;
}

function showProofPlan(chosen, idea) {
  const { tasks, evidence } = plan, proofs = [...(chosen?.chosen || [])].sort((a, b) => b.value - a.value);
  find("proof-plan-block").hidden = !idea || !chosen;
  redraw("proof-plan", [proofs, tasks, evidence], () => (proofs.length ? shorten("proof-plan", proofs.map(makeProof), 3) : [makeElement("li", "nobody", "No suggested proof fits the time that is left.")]));
  const others = chosen?.others || [];
  find("not-chosen-block").hidden = !others.length;
  find("not-chosen-count").textContent = others.length;
  redraw("not-chosen", others, () => others.map((proof) => makeResult("close", "muted", proof.claim, `Not chosen, because ${proof.why_not}.`)));
  const open = tasks.filter((task) => task.kind === "evidence" && task.status === "open");
  redraw("proof-task", open.map((task) => [task.id, task.title]), () => [makeOption("", "None, it's something else"), ...open.map((task) => makeOption(task.id, task.title))]);
}

function makeRivalProof(row) {
  const item = makeElement("li"), bar = makeElement("div", "bar"), [tone, text, icon] = row.ours === "proven" ? ["good", "We have it", "done"] : row.ours ? ["warn", "We're on it", "clock"] : ["", "We don't", ""];
  bar.append(makeElement("i"));
  bar.firstChild.style.width = `${(100 * row.count) / row.of}%`;
  item.append(makeElement("b", "", capitalize(row.meaning)), makeElement("span", "numbers", `${row.count} of ${row.of} rivals`), bar);
  item.append(makeElement("span", "detail", row.examples.length ? `${row.examples[0].name}: ${row.examples[0].text}` : ""), makeLabel(text, tone, icon));
  return item;
}

function showRivalProof() {
  const known = plan.proof_kinds.filter((row) => row.of);
  find("proof-kinds-block").hidden = !known.length;
  redraw("proof-kinds", known, () => (known.length ? shorten("proof-kinds", known.map(makeRivalProof), 6) : []));
}

PAGE_MENUS.proof = () => [
  plan.idea && !isJobRunning() && { name: plan.proof_plan ? "Choose the proof again" : "Choose the proof now", detail: "An agent looks at the rivals, the judges and the time left", icon: "spark", work: () => startWork("evidence") },
  { name: "Prove that it runs for hours", detail: "A long run that Allnighter measures", icon: "clock", work: () => openForm("run-dialog") },
].filter(Boolean);

connectForm("evidence-form", "plan/evidence", (fields) => ({ claim: fields.claim.value, proof: fields.proof.value, task: fields.task.value }), "Checked and saved. See the result under Claims.");
find("add-proof").addEventListener("click", () => openForm("proof-dialog"));
find("copy-run").addEventListener("click", () => copyText(find("run-command"), find("run-copied")));
