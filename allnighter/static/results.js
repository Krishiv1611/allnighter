// From the first check to the submission: the pages "Check", "Proof", "Rank", "Video" and "Submit", and what runs right now.

function makeChecked(status, statusText, title, detail) {
  const item = makeElement("li");
  item.append(makeElement("span", `status ${status}`, statusText), makeElement("b", "", title));
  if (detail) item.append(makeElement("span", "detail", detail));
  return item;
}

function makePicture(name, alt) {
  const image = makeElement("img");
  Object.assign(image, { src: `/api/file/${name}?${plan.pictures[name]}`, alt, loading: "lazy" });
  return image;
}

// What an agent that knows nothing about the project saw in the pictures.
function showEyes(what) {
  const seen = plan.eyes[what];
  find(`eyes-${what}-block`).hidden = !seen?.what;
  redraw(`eyes-${what}`, seen || null, () => {
    if (!seen?.what) return [];
    const list = makeElement("ul", "list");
    list.append(...seen.weaknesses.map((item) => makeChecked("Outdated", "Unclear", item.problem, `Better: ${item.fix}`)));
    return [makeElement("p", "", `${seen.what} For: ${seen.who}`), makeElement("p", "detail", `What confused them: ${seen.confused || "nothing"}`), ...(seen.retell ? [makeElement("p", "detail", `What they would tell another judge an hour later: ${seen.retell}`)] : []), list];
  });
}

// ---------- Check ----------

function showCheck() {
  const { check, pictures } = plan;
  showEyes("app");
  showTest();
  find("start-check").disabled = false;
  find("check-text").textContent = !check ? "Not checked yet. This part needs no AI, so do it as often as you like." : check.is_old ? "The code changed since this check, so run it again."
    : check.problems.length ? "These problems are on the newest code. An agent repairs them as its next step." : `${describePassed(check)}, on the newest code.`;
  redraw("check-list", check, () => (check ? shorten("check-list", [
    ...check.problems.map((text) => makeChecked("Failed", "Problem", text)),
    ...(check.person || []).map((text) => makeChecked("Outdated", "For you", text)),
    ...check.passed.map((text) => makeChecked("Proven", "Passed", text)),
    ...check.skipped.map((text) => makeChecked("Unknown", "Skipped", text)),
  ], check.problems.length + 6) : []));
  find("online-block").hidden = !plan.demo && !plan.online;
  const { hosting } = plan;
  const isOurs = !hosting?.by || ["me", plan.me].includes(hosting.by);
  const follows = !hosting?.commit ? "" : hosting.host === "pages" ? " Each push goes there by itself." : ` Newer versions go there by themselves after a passed check on ${isOurs ? "this laptop" : `${hosting.by}'s laptop`}.`;
  redraw("online-text", [plan.online, plan.demo, hosting, plan.me], () => (plan.online ? ["Judges get ", makeLink(plan.online, plan.online), `. The agents put it into the README and the answers.${follows}`] : [`So far the project works only on a laptop: ${plan.demo}. Allnighter can put it on GitHub Pages or Vercel, whichever fits.`]));
  find("host").hidden = !isOurs || hosting?.host === "pages" || Boolean(plan.online && !hosting);
  find("host").textContent = hosting?.commit ? "Put the newest version online" : "Put it online";
  find("host").disabled = false;
  find("shots-text").textContent = pictures.desktop || pictures.phone ? "Python clicked through the demo and took these at its end." : "After a check, pictures of the demo on a computer and on a phone appear here.";
  redraw("shots", [pictures.desktop, pictures.phone], () => [
    ...(pictures.desktop ? [makePicture("desktop", "Our project on a computer")] : []),
    ...(pictures.phone ? [makePicture("phone", "Our project on a phone")] : []),
  ]);
}

// ---------- What agents found that tried to break it ----------

function makeLook(name, look) {
  const [status, text] = look.serious ? ["Failed", `${look.serious} serious`] : look.found ? ["Outdated", `${look.found} small`] : ["Proven", "Nothing found"];
  const who = look.agent ? `${getAgentName(look.agent)}, ` : "";
  const item = makeChecked(status, text, name, `${who}${describeAgo(look.time)}: ${look.summary}`);
  const details = makeElement("details");
  const list = makeElement("ul", "plain-list");
  list.append(...makeItems(look.tried));
  details.append(makeElement("summary", "", `${look.tried.length} things that it tried`), list);
  item.append(details);
  return item;
}

function showTest() {
  const { test, brief, step } = plan;
  const looks = test?.looks || [];
  find("start-test").disabled = !brief;
  find("test-text").textContent = !test ? "Nobody tried yet. This happens by itself when the tasks are done and the check has passed."
    : step === "test" ? `Round ${Math.max(1, test.round)} is going on.`
    : test.serious ? `Round ${test.round} found serious problems. They are tasks now, and agents test again after the repair.` : `Round ${test.round} found nothing serious.`;
  redraw("test-list", [looks, Math.floor(Date.now() / 60000)], () => looks.map((look) => makeLook(look.name, look)));
}

// ---------- Proof ----------

function makeProof(proof) {
  const item = makeElement("li");
  const task = plan.tasks.find(({ id }) => id === proof.task);
  const result = plan.evidence.findLast((entry) => entry.task === proof.task);
  const state = result?.verified ? ["Proven", "Proven"] : result?.running ? ["Outdated", "Running"] : result ? ["Outdated", "Recorded, not confirmed"]
    : !task ? ["Unknown", "Dropped"] : task.holder ? ["Outdated", `${describeHolder(task.holder)} is on it`] : ["Unknown", proof.by_hand ? "Needs one of you" : "An agent will do it"];
  item.append(
    makeElement("span", `status ${state[0]}`, state[1]), makeElement("b", "", proof.claim), makeElement("p", "", proof.how), makeElement("p", "detail", proof.why),
    makeElement("p", "detail", `About ${describeDuration(proof.hours * 3600)}${proof.minutes ? `, with ${Math.round(proof.minutes)} minutes of your time` : ""}. A judge could doubt it: ${proof.doubt}`),
  );
  if (task?.status === "open") item.append(makeButton("Drop", () => act("task/change", { id: task.id, status: "dropped" }), "quiet"));
  return item;
}

function showProofPlan() {
  const { proof_plan: chosen, proof_kinds: kinds, tasks, evidence, idea } = plan;
  const proofs = [...(chosen?.chosen || [])].sort((a, b) => b.value - a.value);
  find("proof-plan-text").textContent = !idea ? "Choose the idea first. Then an agent suggests proof that fits it."
    : !chosen ? "Nothing is chosen yet. This happens by itself after the work is split into tasks."
    : proofs.length ? "Chosen by the criteria, the time left, how hard it is to doubt, and what strong rivals show. If they show something new, more is added."
    : "No suggested proof fits the time that is left.";
  redraw("proof-plan", [proofs, tasks, evidence], () => shorten("proof-plan", proofs.map(makeProof), 3));
  find("not-chosen-block").hidden = !chosen?.others.length;
  redraw("not-chosen", chosen?.others || [], () => makeItems((chosen?.others || []).map((proof) => `${proof.claim} Not chosen, because ${proof.why_not}.`)));
  find("start-evidence").hidden = !idea;
  find("start-evidence").textContent = chosen ? "Choose again" : "Choose the proof now";
  find("start-evidence").disabled = false;
  const known = kinds.filter((row) => row.of);
  redraw("proof-kinds", known, () => shorten("proof-kinds", (known.length ? known : [null]).map((row) => {
    if (!row) return makeElement("li", "nobody", "No rival's README has been read yet. That happens before the proof is chosen, and with each comparison.");
    const item = makeElement("li");
    const bar = makeElement("div", "bar");
    bar.append(makeElement("i"));
    bar.firstChild.style.width = `${(100 * row.count) / row.of}%`;
    item.append(
      makeElement("b", "", `${row.meaning[0].toUpperCase()}${row.meaning.slice(1)}`), makeElement("span", "numbers", `${row.count} of ${row.of} rivals`), bar,
      makeElement("span", `status ${row.ours === "proven" ? "Proven" : row.ours ? "Outdated" : "Unknown"}`, row.ours === "proven" ? "We have it" : row.ours ? "We're on it" : "We don't"),
    );
    if (row.examples.length) item.append(makeElement("span", "detail", `${row.examples[0].name}: ${row.examples[0].text}`));
    return item;
  }), 4));
  const open = tasks.filter((task) => task.kind === "evidence" && task.status === "open");
  redraw("proof-task", open.map((task) => [task.id, task.title]), () => [makeOption("", "None, it's something else"), ...open.map((task) => makeOption(task.id, task.title))]);
}

// Nobody can confirm what they can't see.
function makeSight({ id, shown, proof, claim }) {
  const address = shown === "link" ? proof : `/api/proof/${id}`;
  const link = Object.assign(makeElement("a", shown === "picture" ? "proof-picture" : "proof-link", shown === "picture" ? "" : "Open it"), { href: address, target: "_blank", rel: "noopener noreferrer" });
  if (shown === "picture") link.append(Object.assign(makeElement("img"), { src: address, alt: `${proof}, for: ${claim}`, loading: "lazy" }));
  return link;
}

function showEvidence() {
  showProofPlan();
  const { evidence } = plan;
  redraw("evidence", evidence, () => (evidence.length
    ? shorten("evidence", evidence.map((item) => {
      const [status, text] = item.verified ? ["Proven", item.measured ? "Measured" : "Verified"] : item.running ? ["Outdated", "Running"] : item.attached ? ["Outdated", "Attached"] : ["Failed", "Not verified"];
      const row = makeChecked(status, text, item.claim, `${item.how}. ${item.proof}`);
      if (item.shown) row.append(makeSight(item));
      if (item.attached && !item.verified) {
        row.append(item.shown ? makeButton(item.shown === "picture" ? "I looked at it, and it shows this" : "I read it, and it shows this", () => act("evidence/confirm", { id: item.id }))
          : makeElement("p", "detail", "This file isn't on this laptop yet, so somebody who has it must confirm it."));
      }
      if (item.running) row.append(makeButton("Stop this run", () => act("evidence/stop", { id: item.id })));
      return row;
    }), 5)
    : [makeElement("li", "nobody", "Nothing yet. One strong proof beats ten claims.")]));
}

// ---------- Rank ----------

// One line: our score from 0 to 100. Move along it, or use the arrow keys, to read each comparison.
function makeChart(history, width) {
  const [height, left, right, top, bottom] = [220, 36, 44, 16, 28];
  const x = (index) => left + (history.length === 1 ? 0.5 : index / (history.length - 1)) * (width - left - right);
  const y = (total) => top + (1 - total / 100) * (height - top - bottom);
  const last = history.at(-1);
  const svg = makeShape("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", tabindex: 0, "aria-label": `Our score over ${history.length} comparisons, now ${last.total} of 100 points` });
  for (const total of [0, 50, 100]) {
    svg.append(makeShape("line", { class: "grid", x1: left, x2: width - right, y1: y(total), y2: y(total) }), makeShape("text", { class: "tick", x: left - 8, y: y(total) + 4, "text-anchor": "end" }, String(total)));
  }
  svg.append(
    makeShape("text", { class: "tick", x: x(0), y: height - 6, "text-anchor": history.length === 1 ? "middle" : "start" }, formatDay(history[0].time)),
    makeShape("polyline", { class: "line", points: history.map((entry, index) => `${x(index)},${y(entry.total)}`).join(" ") }),
    makeShape("circle", { class: "dot", cx: x(history.length - 1), cy: y(last.total), r: 5 }),
    makeShape("text", { class: "value", x: x(history.length - 1) + 12, y: y(last.total) + 5 }, String(last.total)),
  );
  if (history.length > 1) svg.append(makeShape("text", { class: "tick", x: x(history.length - 1), y: height - 6, "text-anchor": "end" }, formatDay(last.time)));

  const cross = makeShape("line", { class: "cross", y1: top, y2: height - bottom });
  const tip = makeElement("p", "tip");
  tip.setAttribute("role", "status");
  let chosen = history.length - 1;
  const show = (index) => {
    chosen = Math.min(history.length - 1, Math.max(0, index));
    const entry = history[chosen];
    cross.setAttribute("x1", x(chosen));
    cross.setAttribute("x2", x(chosen));
    svg.append(cross);
    tip.replaceChildren(makeElement("b", "", `${entry.total} points`), ` Place ${entry.rank}, ${formatDay(entry.time)}`);
  };
  const hide = () => { cross.remove(); tip.textContent = ""; };
  svg.addEventListener("pointermove", (event) => {
    const box = svg.getBoundingClientRect();
    const place = ((event.clientX - box.left) / box.width) * width;
    show(Math.round(((place - left) / (width - left - right)) * (history.length - 1)));
  });
  svg.addEventListener("pointerleave", hide);
  svg.addEventListener("focus", () => show(chosen));
  svg.addEventListener("blur", hide);
  svg.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (step) { event.preventDefault(); show(chosen + step); }
  });
  return [svg, tip];
}

// Two marks on a line from 0 to 10: ours is full, the best rival's is empty.
function makeGap(gap) {
  const item = makeElement("li");
  const line = makeElement("div", "gap");
  for (const [name, value] of [["best", gap.best], ["ours", gap.ours]]) {
    const mark = makeElement("i", name);
    mark.style.left = `${value * 10}%`;
    line.append(mark);
  }
  const between = makeElement("span", "between");
  between.style.left = `${Math.min(gap.ours, gap.best) * 10}%`;
  between.style.width = `${Math.abs(gap.best - gap.ours) * 10}%`;
  line.prepend(between);
  item.append(makeElement("b", "", `${gap.criterion}, weight ${gap.weight}`), makeElement("span", "numbers", `We ${gap.ours.toFixed(1)}, best ${gap.best.toFixed(1)}`), line);
  return item;
}

function makeCells(cells) {
  const row = makeElement("tr");
  row.append(...cells.map(([text, className]) => makeElement("td", className, String(text))));
  return row;
}

function showRank() {
  const { ranking, rivals, brief } = plan;
  find("rank-block").hidden = !ranking;
  find("start-rank").disabled = !rivals || !brief || !plan.has_readme;
  find("start-rank").textContent = ranking ? "Compare us again" : "Compare us now";
  if (!ranking) {
    find("rank-title").textContent = "Not compared yet";
    find("rank-text").textContent = !brief ? "First read the hackathon's rules." : rivals ? `${rivals} rivals are waiting. ${plan.has_readme ? "Start it here, or let the agents do it as their step." : "Judges read the README first, and your project has none yet. The agents write it with the first tasks."}` : "First look for rivals on the Research page.";
    return;
  }
  const bare = ranking.without_video;
  const isBare = Boolean(bare && !plan.video); // the video is made at the very end, so until then its points say nothing about our work
  const shown = isBare ? bare : ranking;
  const table = isBare ? [...ranking.table].sort((one, other) => bare.totals[other.name] - bare.totals[one.name]) : ranking.table;
  find("rank-title").textContent = `Place ${shown.rank} of ${ranking.of}${isBare ? ", without the video" : ""}`;
  const old = ranking.is_old ? " The code changed since then." : "";
  // The place that our worst and our best single score would give. One average can be luck.
  const [worst, best] = [ranking.lowest, ranking.highest].map((points) => 1 + ranking.table.filter((row) => row.name !== "us" && row.total > points).length);
  const between = !isBare && worst > best ? ` The single scores put us between place ${best} and ${worst}.` : "";
  const next = ranking.reached ? (!isBare && worst > ranking.rank ? " That is our target, but not every score agrees." : " We reached our target.") : ranking.stuck ? " The last rounds didn't help, so real proof matters more now." : "";
  const other = !bare ? "" : isBare ? ` If the missing video counts too: place ${ranking.rank} with ${ranking.total} points.` : ` Without the video: place ${bare.rank} with ${bare.total} points.`;
  find("rank-text").textContent = `${shown.total} of 100 points.${other} This is an AI's estimate from READMEs and file lists, not the jury's.${ranking.found >= ranking.of ? ` It compares ${ranking.of - 1} of the ${ranking.found} rivals that we found. Each comparison adds up to 30 more, the most promising first. Rivals without a README or code are left out.` : ""}${between}${old}${next}`;
  const width = Math.min(860, find("chart").clientWidth); // 0 while another page is shown
  if (width) redraw("chart", [plan.history, width], () => makeChart(plan.history, width));
  redraw("gaps", ranking.gaps, () => shorten("gaps", ranking.gaps.map(makeGap), 5));
  const weak = [...new Set(ranking.judges_said.filter(Boolean)), ...ranking.missing.map((name) => `Strong rivals have this and we don't: ${name}`)];
  redraw("weak", weak, () => (weak.length ? shorten("weak", makeItems(weak), 5) : [makeElement("li", "nobody", "The judge found nothing specific.")]));
  const { items: seen = [], time: seenAt = 0 } = plan.leaders_have || {};
  find("leaders-text").textContent = seenAt >= ranking.time ? "An agent looked at their live demos, READMEs and code. What we take becomes a task, built our own way." : "After each comparison an agent opens their live demos, READMEs and code, and says here what we take.";
  redraw("leaders", seen, () => shorten("leaders", seen.map(({ feature, who, where, verdict, why }) => makeChecked({ take: "Proven", have: "Unknown", skip: "Outdated" }[verdict], { take: "We take it", have: "We have it", skip: "Not for us" }[verdict], feature, `${who.join(", ")}, seen in the ${where === "readme" ? "README" : where}. ${why}`)), 6));
  find("bare-head").hidden = !bare;
  redraw("rivals", [table, bare], () => shorten("rivals", table.map((entry, index) => {
    const isUs = entry.name === "us";
    const row = makeCells([[index + 1, "number"], [""], [entry.total, "number"], ...(bare ? [[bare.totals[entry.name], "number"]] : []), [entry.best || ""]]);
    if (isUs) row.className = "us";
    row.children[1].append(isUs ? makeElement("b", "", "Our project") : makeProjectLink(entry.name));
    return row;
  }), Math.max(8, 1 + table.findIndex((row) => row.name === "us")))); // our own row is always there
}

// ---------- Video ----------

function showVideo() {
  const { video, pictures } = plan;
  showEyes("video");
  showVoice();
  find("start-preview").disabled = find("start-video").disabled = !plan.scenes.length;
  find("video").hidden = !pictures.video;
  const address = pictures.video ? `/api/file/video?${pictures.video}` : "";
  if (address && find("video").getAttribute("src") !== address) find("video").src = address;
  find("video-title").textContent = video ? "The finished video" : "No video yet";
  find("video-text").textContent = pictures.video ? [`${video?.seconds} seconds.`, video?.voice && `Voice: ${video.voice}.`, video?.music && `Music: ${video.music}.`].filter(Boolean).join(" ")
    : video ? describeVideoPlace(video) : "First an agent writes the story, when the project is ready. Then you can press these.";
  find("scenes-block").hidden = !pictures.overview;
  if (pictures.overview) find("overview").src = `/api/file/overview?${pictures.overview}`;
}

function describeVideoPlace(video) {
  return video.person === plan.me ? "You made the video, but its file isn't in this folder. Make it again, or look on your other laptop." : `The video is on ${video.person}'s laptop. Ask them for the file.`;
}

// ---------- Submit: everybody sees the answers, so any of you can hand them in ----------

function showSubmission() {
  const { submission, video, pictures, answers, final } = plan;
  find("submission-block").hidden = !submission?.text;
  if (submission?.text && find("submission").textContent !== submission.text) find("submission").textContent = submission.text;
  find("submission-video").textContent = !submission ? "An agent writes them when the video is ready." : !video ? "There is no video yet."
    : pictures.video ? "The video is on this laptop: .allnighter/video/final.mp4" : describeVideoPlace(video);
  redraw("met", answers, () => answers.map(({ name, answer, state }) => {
    const item = makeElement("li", state === "opened" ? "met" : "", name);
    const before = { opened: "Opens for a stranger: ", broken: "Doesn't open for a stranger: ", said: "The agent says: ", missing: "Not answered yet" }[state];
    item.append(makeElement("span", "detail", before + answer));
    return item;
  }));
  showHandingIn();
  find("start-final").disabled = false;
  find("final-text").textContent = !final ? "Python opens your public repository and every link, and installs a fresh copy. After that, an agent plays the jury."
    : final.is_old ? "The code changed since the last look." : final.problems.length ? "A stranger still runs into these:" : "A stranger can open, install and test everything.";
  redraw("final-list", final, () => (final?.problems || []).map((text) => makeChecked("Failed", "Problem", text)));
  find("jury-block").hidden = !plan.jury;
  redraw("jury", [plan.jury, Math.floor(Date.now() / 60000)], () => (plan.jury ? [makeLook(plan.jury.round > 1 ? "Second look, after the repairs" : "First look", plan.jury)] : []));
}

// No program can see whether somebody pressed Submit on the hackathon's page, so this stays until a person says it.
function showHandingIn() {
  const { brief, submitted } = plan, now = Date.now() / 1000;
  const isLate = Boolean(brief) && now >= brief.deadline_time;
  find("hand-in").hidden = !brief || Boolean(submitted) || now < brief.last_call || now > brief.deadline_time + 24 * 3600;
  redraw("hand-in", [isLate, isLate || Math.floor(now / 60)], () => {
    const link = makeElement("a", "", "Say that it's done");
    link.href = "#/submit";
    return [isLate ? "The deadline has passed, and nobody has said that your entry was handed in. Look at the hackathon's page now. " : `Only ${brief ? describeLeft(brief.deadline_time) : ""}, and nobody has said that the entry is handed in. `, link];
  });
  find("submitted-block").hidden = !brief;
  find("submitted-form").hidden = Boolean(submitted);
  find("submitted-undo").hidden = !submitted;
  redraw("submitted-text", submitted, () => (submitted ? [`Yes. ${describePerson(submitted.by)} said so on ${formatDate(submitted.time)}. `, ...(submitted.link ? [makeLink(submitted.link, submitted.link)] : [])]
    : ["You do that on the hackathon's own page, at least an hour before the end. Look there once more for changed rules. No agent can see it, so say it here."]));
}

// ---------- Roles of your own, on the page Agents ----------

function showRoles() {
  const own = plan.roles.filter((role) => !["builder", "reviewer"].includes(role.name));
  redraw("roles", own, () => own.map((role) => {
    const row = makeElement("li");
    row.append(
      makeElement("b", "", role.name), makeElement("span", "detail", role.can_edit ? role.text : `${role.text} It can't edit files.`),
      makeButton("Remove", async () => {
        if (await askPerson(`Remove the role "${role.name}" for the whole team?`, "Remove the role")) act("role/remove", { name: role.name });
      }, "quiet"),
    );
    return row;
  }));
}

// ---------- What runs right now ----------

let closedJob = Number(localStorage.getItem("closed-job")); // the person closed the message about this job, also before they loaded the page again

function isJobRunning() {
  return Boolean(plan.job && !plan.job.ended);
}

// What a person can do after a failure. The reasons are words of the agents' programs.
function adviseAfter(reason, hasConversation) {
  if (/limit|usage|quota|credit|429/i.test(reason)) return plan.agents.filter((agent) => agent.here).length > 1 ? "Choose another agent, or try again when the limit is over." : "Try again when the limit is over, or let a teammate's agent do it.";
  if (/sign(ed)? ?in|log(ged)? ?in|\bauth|not logged|401/i.test(reason)) return "Open this agent on the page Agents, and sign in there.";
  if (/network|internet|connect|resolve|timed? ?out/i.test(reason)) return "Check the internet, then start it again.";
  return hasConversation ? "Start it again, or press \"Open its conversation\" and ask what went wrong." : "Start it again, or look at everything it printed.";
}

function nameJob({ what, title }) {
  if (what === "build") return title ? `Build: ${title}` : "Build the next free task";
  return { step: "The next step", loop: "Keep going without you", first: "Go for first place", replan: "Make the plan better" }[what] || JOB_NAMES[what];
}

// What waits until the agents of this laptop are free. One after another, because two would change the same files.
function showLine() {
  const { waiting, is_paused: isPaused, left_out: leftOut } = plan.line;
  find("turns").hidden = !waiting.length && !leftOut;
  find("turns-left-out").textContent = leftOut ? `Left out: ${nameJob(leftOut)}. ${leftOut.why}` : "";
  find("turns-go").hidden = !isPaused || isJobRunning();
  redraw("turns-list", [waiting, isPaused], () => shorten("turns-list", waiting.map((item, place) => {
    const row = makeElement("li");
    row.append(makeElement("span", "detail", place ? "Then" : isPaused ? "Paused" : "Next"), makeElement("b", "", nameJob(item)), makeButton("Remove", () => act("line/leave", { id: item.id }), "quiet"));
    return row;
  }), 2));
}

function showJob() {
  const { job } = plan;
  showLine();
  find("job").hidden = (!job || job.started === closedJob) && find("turns").hidden;
  if (!job) return;
  const foundProblems = job.result === "failed" && plan[job.name]?.problems?.length && plan[job.name].time >= job.started; // a check that finds something has worked
  const ends = { finished: "Finished", stopped: "Stopped", failed: foundProblems ? "Finished, and found problems" : "It didn't work" };
  const time = describeDuration((job.ended || Date.now() / 1000) - job.started);
  find("job").className = `job ${!job.ended ? "running" : foundProblems ? "stopped" : job.result}`;
  const step = job.step === "read" ? JOB_NAMES.read : STEPS[job.step]?.[0]; // the title of "read" is a question
  const work = !job.ended && findOwnWork(); // Autopilot does many steps in one job
  const what = job.name !== "autopilot" ? step || JOB_NAMES[job.name] : work ? `Autopilot: ${nameWork(work)}` : "Autopilot";
  find("job-title").textContent = job.ended ? `${what}: ${ends[job.result].toLowerCase()} after ${time}` : `${what}, ${time}`;
  find("job-stop").hidden = Boolean(job.ended);
  find("job-close").hidden = !job.ended;
  find("job-open").hidden = !job.can_ask || !["step", "read", "loop", "first", "replan"].includes(job.name); // to say what was wrong, or to ask why
  const last = job.lines.findLast((line) => line.trim()) || "";
  // The last line is often about the push. What the agent itself said is more important, and stood hidden above it.
  const [, said] = (job.result === "finished" && ["step", "read", "replan"].includes(job.name) && job.lines.findLast((line) => / new tokens: /.test(line))?.match(/ new tokens: (.*)/)) || [];
  find("job-last").textContent = job.result === "failed" && !foundProblems ? `${last} ${adviseAfter(last, !find("job-open").hidden)}` : said ? `${said}${last.endsWith(said) ? "" : ` ${last}`}` : (!job.ended && job.doing) || last;
  const text = job.lines.join("\n");
  const log = find("job-log");
  if (log.textContent === text) return;
  const isAtEnd = log.scrollTop + log.clientHeight >= log.scrollHeight - 20;
  log.textContent = text;
  if (isAtEnd) log.scrollTop = log.scrollHeight;
}

// ---------- Forms and buttons ----------

connectForm("evidence-form", "plan/evidence", (fields) => ({ claim: fields.claim.value, proof: fields.proof.value, task: fields.task.value }), "Checked and saved. See the result next to it.");
connectForm("online-form", "plan/online", (fields) => ({ link: fields.link.value }));
connectStart("host", "host-result", async () => {
  const { name, keys } = JSON.parse(await ask("/api/host"));
  const more = `Everybody on the internet can open it then.${name === "Vercel" ? " If you aren't signed in to Vercel, a window opens for that. The free plan is enough." : ""}${keys.length ? ` These settings from your .env are copied to your Vercel account, because the project needs them: ${keys.join(", ")}. Visitors can use the project with them, so they can use up your credits.` : ""}`;
  return await askPerson(`Put the project on ${name}?`, "Put it online", more) && { what: "host", keys };
});
connectForm("submitted-form", "plan/submitted", (fields) => ({ link: fields.link.value }));
find("submitted-undo").addEventListener("click", () => act("submitted", { undo: true }));
connectForm("role-form", "plan/role", (fields) => ({ name: fields.name.value, text: fields.text.value, can_edit: fields.can_edit.checked }), "Saved. Now give it to an agent above.");
connectStart("start-evidence", "evidence-result", () => ({ what: "evidence" }));
connectStart("start-rank", "rank-result", () => ({ what: "rank" }));
connectStart("start-check", "check-result", () => ({ what: "check" }));
connectStart("start-test", "test-result", () => ({ what: "test" }));
connectStart("start-final", "final-result", () => ({ what: "final" }));
connectStart("start-preview", "video-result", () => ({ what: "preview" }));
connectStart("start-video", "video-result", () => ({ what: "video" }));
find("job-stop").addEventListener("click", () => (plan.job?.name === "autopilot" && plan.autopilot.on ? turnPilotOff() : act("stop", {})));
find("turns-go").addEventListener("click", () => act("line/go", {}));
find("job-open").addEventListener("click", () => openAgent({ last_step: true }));
find("job-close").addEventListener("click", () => {
  closedJob = plan.job.started;
  localStorage.setItem("closed-job", closedJob);
  showJob();
});
find("copy-submission").addEventListener("click", () => copyText(find("submission"), find("copy-result")));
// The chat and the terminal end above this bar. Otherwise they lie on its button "Stop".
new ResizeObserver(() => document.body.style.setProperty("--job-height", `${find("job").offsetHeight}px`)).observe(find("job"));
