// The page "Entry": is everything there that the rules ask for, the answers for the form, and the word that somebody has submitted it.

function describeVideoFile() {
  const { video, pictures } = plan;
  return !video ? "Allnighter has made no video yet." : pictures.video ? "The video is on this laptop: .allnighter/video/final.mp4" : describeVideoPlace(video);
}

// ---------- The points of the entry, sorted by who can do them ----------

const SETTLED = ["opened", "confirmed", "needless"];
const ASK_FOR_ANSWERS = "Answer the organisers' rules that nobody has answered yet: allnighter answer";

function describeAnswer({ kind, answer, state, by, why }) {
  if (state === "needless") return `${describePerson(by)} left it out: ${why}`;
  if (state === "confirmed") return `${describePerson(by)} confirmed it${answer ? `: ${answer}` : ""}`;
  if (state === "missing") return kind === "video" ? describeVideoFile() : "";
  return `${{ opened: "Opens for a new visitor:", broken: "Doesn't open for a new visitor:", said: "An agent says:" }[state]} ${answer}`;
}

function isAskedForAnswers() {
  return plan.talk.some(({ text, state }) => text === ASK_FOR_ANSWERS && state === "working");
}

async function settleRules(rules, said, why = "") {
  const ids = rules.map(({ id }) => id);
  if (await act("rule", { ids, why })) showToast(said, () => act("rule", { ids, undo: true }));
}

async function confirmBans(bans) {
  const list = makeElement("ul", "plain-list");
  list.append(...makeItems(bans.map(({ name, answer }) => `${capitalize(name)}${answer ? `. An agent says: ${answer}` : ""}`)));
  if (await openDialog("Does your project keep to all of these?", "", "Yes, all of them", list)) settleRules(bans, `You confirmed ${bans.length} rules.`);
}

async function leaveOutRule(rule) {
  const field = makeElement("input");
  field.maxLength = 300;
  field.setAttribute("aria-label", "Why you don't need it");
  field.placeholder = "Only finalists need it";
  if (!await openDialog("Why don't you need it?", capitalize(rule.name), "Leave it out", field)) return;
  if (field.value.trim()) settleRules([rule], "It doesn't count any more.", field.value.trim());
  else tellPerson("Write the reason, so that your team knows it too.");
}

// Each point: its group, one sentence, and the one thing to do about it.
function listEntry() {
  const { answers, submission, video, online, brief, final, submitted } = plan, names = answers.map(({ name }) => name).join(" ");
  const test = (name) => ({ name, work: () => startWork("final") }), bans = [], rows = [];
  for (const rule of answers) {
    const row = { name: capitalize(rule.name), detail: describeAnswer(rule), rule }, confirm = { name: "Confirm", work: () => settleRules([rule], "You confirmed it.") };
    if (rule.kind === "handing") rows.push({ ...row, group: "last", detail: "You press Submit yourself. No agent ever does.", isDone: Boolean(submitted), isExtra: true });
    else if (SETTLED.includes(rule.state)) rows.push({ ...row, group: "done", isDone: true });
    else if (rule.state === "broken") rows.push({ ...row, group: "you", button: test("Test again") });
    else if (rule.kind === "forbids") bans.push(rule);
    else if (rule.state === "said" || rule.kind === "person") rows.push({ ...row, group: "you", button: confirm });
    else rows.push({ ...row, group: rule.kind === "video" ? "last" : "agents", button: rule.kind === "video" && { name: "Open", href: "#/video" } });
  }
  if (bans.length === 1) rows.push({ name: capitalize(bans[0].name), detail: describeAnswer(bans[0]), rule: bans[0], group: "you", button: { name: "Confirm", work: () => settleRules(bans, "You confirmed it.") } });
  if (bans.length > 1) rows.push({ name: `${bans.length} rules forbid something`, detail: "Read them once, and say that your project keeps to them.", count: bans.length, group: "you", button: { name: "Read them", work: () => confirmBans(bans) } });
  if (!/\b(live|deployed|online|hosted|url)\b/i.test(names) && (online || plan.demo)) rows.push({ name: "Live link", isDone: Boolean(online), detail: online || "The project runs only on a laptop.", group: "you", button: { name: "Put it online", href: "#/check" } });
  if (brief.video_seconds !== 0 && !/\bvideo\b/i.test(names)) rows.push({ name: "Video", isDone: Boolean(video), detail: describeVideoFile(), group: "last", button: { name: "Open", href: "#/video" } });
  rows.push({ name: "Answers for the form", isDone: Boolean(submission?.text), detail: submission?.text ? "An agent wrote them, so read them once yourself." : "An agent writes them when the video is ready.", group: "last" });
  rows.push(describeVisit(final, test));
  return rows.map((row) => (row.isDone ? { ...row, group: "done" } : row));
}

function describeVisit(final, test) {
  const row = { name: "Works for a new visitor", group: "agents" };
  if (!final) return { ...row, button: test("Test it"), detail: "Allnighter opens every link and installs a fresh copy." };
  if (final.is_old) return { ...row, button: test("Test again"), detail: `The code changed since the last test, ${describeAgo(final.time)}.` };
  if (final.problems.length) return { ...row, button: test("Test again"), detail: `${countProblems(final.problems.length)}. They stand below.` };
  return { ...row, isDone: true, detail: "A new visitor can open, install and try everything." };
}

function makeEntryRow({ name, detail, rule, button, isDone, isExtra }, canTest) {
  const row = makeElement("li", "row"), words = makeElement("div", "words"), actions = [];
  const line = makeElement("span", "detail"), link = /^https?:\/\/\S+$/.test(rule?.answer || "") && detail.endsWith(rule.answer) ? rule.answer : ""; // so that a person can look before they confirm it
  line.append(link ? detail.slice(0, -link.length) : detail, ...(link ? [makeLink(link, link)] : []));
  words.append(makeElement("span", "", name), ...(detail ? [line] : []));
  if (button?.href) actions.push(Object.assign(makeElement("a", "button", button.name), { href: button.href }));
  else if (button && (canTest || !button.name.startsWith("Test"))) actions.push(makeButton(button.name, button.work));
  if (rule && !isExtra) actions.push(makeMore(`More about: ${name}`, () => (isDone
    ? [rule.state !== "opened" && { name: "Open again", icon: "undo", work: () => act("rule", { ids: [rule.id], undo: true }) }].filter(Boolean)
    : [{ name: "We don't need it", detail: "You say why", icon: "close", work: () => leaveOutRule(rule) }])));
  row.append(words, ...(rule?.state === "opened" ? actions.slice(1) : actions));
  return row;
}

function makeEntryBoxes(rows, canTest) {
  const boxes = [["you", "For you"], ["agents", "For the agents"], ["last", "At the very end"]].map(([group, title]) => {
    const own = rows.filter((row) => row.group === group), list = makeElement("ul", "list");
    if (!own.length) return null;
    list.append(...shorten(`entry-${group}`, own.map((row) => makeEntryRow(row, canTest)), 5));
    const box = makeBox(title, list);
    if (group === "agents" && isAskedForAnswers()) box.firstChild.append(makeElement("span", "detail push", "An agent looks for the answers"));
    else if (group === "agents" && own.some(({ rule }) => rule) && getChosenAgent()) {
      const ask = makeButton("Let an agent answer these", () => waitWith(ask, "Asking...", async () => {
        if (await act("talk", makeTalkData(ASK_FOR_ANSWERS, "do"))) showToast("An agent looks for the answers. It tells you on the page Ask.");
      }), "quiet push");
      box.firstChild.append(ask);
    }
    return box;
  });
  const done = rows.filter((row) => row.group === "done");
  if (done.length) {
    const box = makeElement("section", "box"), details = makeElement("details"), list = makeElement("ul", "list");
    details.id = "entry-done";
    details.append(makeElement("summary", "", `Show the ${done.length} finished ${done.length === 1 ? "point" : "points"}`), list);
    list.append(...done.map((row) => makeEntryRow({ ...row, button: null }, canTest)));
    box.append(details);
    boxes.push(box);
  }
  return boxes.filter(Boolean);
}

function isNearTheEnd() {
  return Boolean(plan.brief) && Date.now() / 1000 >= plan.brief.last_call;
}

function showSubmission() {
  const { submission, submitted, final, jury, step, brief } = plan, rows = brief ? listEntry() : [];
  const size = (list) => list.filter(({ isExtra }) => !isExtra).reduce((sum, { count = 1 }) => sum + count, 0); // the last press isn't a point
  const total = size(rows), done = size(rows.filter(({ isDone }) => isDone)), isReady = Boolean(brief) && done === total;
  tellHead("submit", submitted ? "Submitted" : !brief ? "Submit" : isReady ? "Ready to submit" : `${done} of ${total} ready`, submitted ? "Keep the project online until the winners are named." : "You submit it yourself. No agent ever does.");
  const canTest = !(hasCard("submit") && step === "final"); // the card has this button
  redraw("met", [rows, canTest, getChosenAgent(), isAskedForAnswers()], () => (brief ? makeEntryBoxes(rows, canTest) : [makeBlank("rules", "No rules yet", "An agent reads the hackathon's page first. Then this page shows what you must submit.")]));

  placeButton("submit", "open-submitted");
  find("open-submitted").hidden = !plan.brief || Boolean(submitted) || !(isReady || isNearTheEnd());
  const problems = final && !final.is_old ? final.problems : [];
  find("final-block").hidden = !problems.length;
  redraw("final-list", problems, () => problems.map((text) => makeResult("bad", "bad", ...splitProblem(text))));
  find("submission-block").hidden = !submission?.text;
  if (submission?.text && find("submission").textContent !== submission.text) find("submission").textContent = submission.text;
  find("jury-block").hidden = !jury;
  redraw("jury", [jury, Math.floor(Date.now() / 60000)], () => (jury ? [makeLook(jury.round > 1 ? "Second look, after the repairs" : "First look", jury)] : []));
  showHandingIn();
}

// ---------- Has somebody submitted it? ----------

// No program can see whether somebody pressed Submit on the hackathon's page, so this stays until a person says it.
function showHandingIn() {
  const { brief, submitted } = plan, now = Date.now() / 1000;
  const isLate = Boolean(brief) && now >= brief.deadline_time;
  find("hand-in").hidden = !brief || Boolean(submitted) || now < brief.last_call || now > brief.deadline_time + 24 * 3600;
  redraw("hand-in", [isLate, isLate || Math.floor(now / 60)], () => {
    const link = makeElement("a", "", "I have submitted it");
    link.href = "#/submit";
    link.addEventListener("click", (event) => {
      event.preventDefault();
      goTo("submit", () => openForm("submitted-dialog"));
    });
    return [isLate ? "The deadline has passed, and nobody has said that your entry was submitted. Look at the hackathon's page now. " : `Only ${brief ? describeLeft(brief.deadline_time) : ""}, and nobody has said that the entry is submitted. `, link];
  });
  find("submitted-block").hidden = !submitted;
  redraw("submitted-text", submitted, () => (submitted ? [`${describePerson(submitted.by)} said so on ${formatDate(submitted.time)}. Keep the project online until the winners are named. `, ...(submitted.link ? [makeLink(submitted.link, "Open the entry")] : [])] : []));
}

PAGE_MENUS.submit = () => [
  { name: "Test as a new visitor", detail: "Opens every link and installs a fresh copy", icon: "refresh", work: () => startWork("final") },
  plan.brief && !plan.submitted && find("open-submitted").hidden && { name: "I have submitted it", detail: "Tell your team and the agents", icon: "submit", work: () => openForm("submitted-dialog") },
].filter(Boolean);

find("open-submitted").addEventListener("click", () => openForm("submitted-dialog"));
connectForm("submitted-form", "plan/submitted", (fields) => ({ link: fields.link.value }), "Saved. Your team sees it now.");
find("submitted-undo").addEventListener("click", () => act("submitted", { undo: true }));
find("copy-submission").addEventListener("click", async () => {
  const result = find("copy-result");
  await copyText(find("submission"), result);
});
