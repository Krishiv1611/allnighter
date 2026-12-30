// The page "Entry": is everything there that the rules ask for, the answers for the form, and the word that somebody has submitted it.

function describeVideoFile() {
  const { video, pictures } = plan;
  return !video ? "Allnighter has made no video yet." : pictures.video ? "The video is on this laptop: .allnighter/video/final.mp4" : describeVideoPlace(video);
}

// ---------- The list of what the rules ask for ----------

const ENTRY_STATES = { // the icon, its colour, and the word
  verified: ["done", "good", "Verified"], written: ["done", "good", "Written"], made: ["done", "good", "Made"], claimed: ["chat", "muted", "Claimed"],
  missing: ["warn", "warn", "Missing"], untested: ["warn", "warn", "Not tested"], broken: ["bad", "bad", "Doesn't work"],
};

// An agent wrote these answers. Only a link that opened for a stranger counts as verified.
function describeRule({ name, answer, state }) {
  const isVideo = /\bvideo\b/i.test(name);
  const said = { opened: "Opens for a new visitor:", broken: "Doesn't open for a new visitor:", said: "The agent says:", missing: "Nobody has answered this yet." }[state];
  return { name: capitalize(name), state: { opened: "verified", broken: "broken", said: "claimed", missing: "missing" }[state], detail: `${said} ${answer}`.trim() + (isVideo && state !== "opened" ? `${/[.!?]$/.test(answer || said) ? "" : "."} ${describeVideoFile()}` : "") };
}

function describeVisit(final) {
  const name = "Works for a new visitor";
  if (!final) return { name, state: "untested", test: true, detail: "Allnighter opens your public repository and every link, and installs a fresh copy." };
  if (final.is_old) return { name, state: "untested", test: true, detail: `The code changed since the last test, ${describeAgo(final.time)}.` };
  if (final.problems.length) return { name, state: "broken", test: true, detail: `${countProblems(final.problems.length)}. They stand below.` };
  return { name, state: "verified", detail: "A new visitor can open, install and try everything." };
}

function listEntry() {
  const { answers, submission, video, online, brief, final } = plan, names = answers.map(({ name }) => name).join(" ");
  const rows = answers.map(describeRule);
  if (brief && brief.video_seconds !== 0 && !/\bvideo\b/i.test(names)) rows.push({ name: "Video", state: video ? "made" : "missing", detail: describeVideoFile() });
  if (!/\b(live|demo|deployed|online|url)\b/i.test(names) && (online || plan.demo)) rows.push({ name: "Live link", state: online ? "claimed" : "missing", detail: online ? `Saved by your team: ${online}` : "The project runs only on a laptop. Put it online on the page Tests." });
  rows.push({ name: "Answers for the form", state: submission?.text ? "written" : "missing", detail: submission?.text ? "Read them once yourself. An agent wrote them." : "An agent writes them when the video is ready." });
  rows.push(describeVisit(final));
  return rows;
}

function makeEntryRow({ name, state, detail, test }, canTest) {
  const [icon, tone, word] = ENTRY_STATES[state], label = makeLabel(word, tone === "muted" ? "" : tone);
  const actBtn = test && canTest ? makeButton("Test as a new visitor", () => startWork("final"))
    : name === "Video" && state === "missing" ? Object.assign(makeElement("a", "button", "Open"), { href: "#/video" })
    : name === "Live link" && state === "missing" ? Object.assign(makeElement("a", "button", "Open"), { href: "#/check" })
    : null;
  return makeResult(icon, tone, name, detail, label, ...(actBtn ? [actBtn] : []));
}

function isNearTheEnd() {
  return Boolean(plan.brief) && Date.now() / 1000 >= plan.brief.last_call;
}

function showSubmission() {
  const { submission, submitted, final, jury, step } = plan, rows = listEntry();
  const goodCount = rows.filter(({ state }) => ENTRY_STATES[state][1] === "good").length;
  const isReady = rows.every(({ state }) => ["verified", "written", "made", "claimed"].includes(state));
  tellHead("submit", submitted ? "Submitted" : `${goodCount} of ${rows.length} ready`, submitted ? "Keep the project online until the winners are named." : "You submit it yourself. No agent ever does");
  find("ready-count").textContent = `${goodCount} of ${rows.length}`;
  const canTest = !(hasCard("submit") && step === "final"); // the card has this button
  redraw("met", [rows, canTest], () => rows.map((row) => makeEntryRow(row, canTest)));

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
