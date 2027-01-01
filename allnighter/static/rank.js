// The page "Rank": how an AI judge compares us with the rivals, and what would raise us.

const RANK_LEAD = "An estimate by AI agents, not by the judges.";

// ---------- Our score over time ----------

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

// ---------- The parts of the page ----------

function ordinal(n) {
  const s = ["th", "st", "nd", "rd"], v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
}

function pointsToWin(gap) {
  return Math.max(0, (gap.weight * (gap.best - gap.ours)) / 10);
}

function askForPlan({ criterion, ours, best }) {
  return `Plan one task that wins points for "${criterion}". We have ${ours.toFixed(1)} of 10 there, and the best rival has ${best.toFixed(1)}. Look at the last comparison and our code first, then save it with: allnighter task new --criterion "${criterion}"`;
}

function isPlanning(gap) {
  return plan.talk.some(({ text, state }) => text === askForPlan(gap) && state === "working");
}

// One calm bar per criterion: ours in white, the best rival as a mark, sorted by points to win.
function makeGap(gap) {
  const item = makeElement("li");
  const line = makeElement("div", "gap");
  const gain = pointsToWin(gap);
  line.setAttribute("role", "img");
  line.setAttribute("aria-label", `${gap.criterion}: we ${gap.ours.toFixed(1)}, best ${gap.best.toFixed(1)} of 10${gain ? `, ${gain.toFixed(1)} points to win` : ""}`);
  const fill = makeElement("span", "ours-bar");
  fill.style.width = `${Math.max(0, Math.min(100, gap.ours * 10))}%`;
  const mark = makeElement("i", "best");
  mark.style.left = `${Math.max(0, Math.min(100, gap.best * 10))}%`;
  line.append(fill, mark);
  item.append(
    makeElement("b", "", gap.criterion),
    makeElement("span", "numbers detail", gain > 0 ? `+${gain.toFixed(1)} pts` : `We ${gap.ours.toFixed(1)}, best ${gap.best.toFixed(1)}`),
    line,
  );
  const matching = (plan.tasks || []).filter((t) => t.status === "open" && (t.criterion || "").toLowerCase() === gap.criterion.toLowerCase());
  if (matching.length) {
    const sub = makeElement("span", "detail");
    matching.slice(0, 2).forEach((t, idx) => {
      if (idx) sub.append(", ");
      const link = makeElement("a", "", t.title);
      link.href = `#/build/${t.id}`;
      sub.append(link);
    });
    item.append(sub);
  } else if (gain > 0 && getChosenAgent() && !isPlanning(gap)) {
    item.append(makeButton("Plan something for this", (button) => waitWith(button, "Asking...", async () => {
      if (await act("talk", makeTalkData(askForPlan(gap), "do"))) showToast("An agent plans a task for it. It tells you on the page Ask.");
    }), "quiet plan-gap"));
  } else if (gain > 0) item.append(makeElement("span", "detail", isPlanning(gap) ? "An agent plans a task for this" : "No task works on this yet"));
  return item;
}

// What costs us the most points, as [title, one sentence].
function findBiggestGap(ranking, notes) {
  const [gap] = ranking.gaps, weights = ranking.gaps.reduce((sum, { weight }) => sum + weight, 0);
  if (gap && gap.best > gap.ours) return [`Get better at "${gap.criterion}"`, `We have ${gap.ours.toFixed(1)} of 10 there, and the best rival has ${gap.best.toFixed(1)}. It counts for ${Math.round((100 * gap.weight) / weights)}% of the points.`];
  return notes.length ? splitProblem(notes[0]) : ["Nothing specific", "We are ahead in every criterion, and the AI judge found nothing weak."];
}

function showRaise(ranking) {
  const isListed = hasCard("rank") && plan.step === "improve"; // the card has these already
  const missing = isListed ? [] : ranking.missing.map((name) => `Strong rivals have this and we don't: ${name}`);
  const notes = [...new Set(ranking.judges_said.filter(Boolean)), ...missing], [title, text] = findBiggestGap(ranking, notes);
  find("raise-name").textContent = title;
  find("raise-text").textContent = text;
  find("weak-block").hidden = !notes.length;
  find("weak-count").textContent = notes.length;
  redraw("weak", notes, () => makeItems(notes));
}

const LEADER_VERDICTS = { take: ["plus", "link", "We take it"], have: ["done", "good", "We have it"], skip: ["close", "muted", "Not for us"] };

function showLeaders() {
  const items = plan.leaders_have?.items || [];
  find("leaders-block").hidden = !items.length;
  find("leaders-count").textContent = items.length;
  redraw("leaders", items, () => (items.length ? shorten("leaders", items.map(({ feature, who, where, verdict, why }) => {
    const [icon, tone, text] = LEADER_VERDICTS[verdict];
    return makeResult(icon, tone, feature, `${who.join(", ")}, seen in the ${where === "readme" ? "README" : where}. ${why}`, makeLabel(text, tone === "muted" ? "" : tone));
  }), 6) : []));
}

function showProjects(ranking, isBare) {
  const bare = ranking.without_video, us = plan.title || plan.idea?.name || "Our project";
  const table = isBare ? [...ranking.table].sort((one, other) => bare.totals[other.name] - bare.totals[one.name]) : ranking.table;
  find("bare-head").hidden = !bare;
  find("projects-title").textContent = ranking.field ? `The ${table.length} projects with a score` : `All ${table.length} projects`;
  redraw("rivals", [table, bare, us], () => shorten("rivals", table.map((entry, index) => {
    const isUs = entry.name === "us", row = makeElement("tr", isUs ? "us" : ""), name = makeElement("td");
    name.append(isUs ? makeElement("b", "", `${us} (you)`) : makeProjectLink(entry.name));
    row.append(makeElement("td", "number", String(index + 1)), name, makeElement("td", "wide-only", entry.best || ""));
    if (bare) row.append(makeElement("td", "number", String(bare.totals[entry.name])));
    row.append(makeElement("td", "number", String(entry.total)));
    return row;
  }), Math.max(8, 1 + table.findIndex((row) => row.name === "us")))); // our own row is always there
}

// How sure this is, in full sentences. Few people need it, so it's folded.
function describeRank(ranking, isBare) {
  const bare = ranking.without_video, shown = isBare ? bare : ranking;
  // The place that our worst and our best single score would give. One average can be luck.
  const [worst, best] = [ranking.lowest, ranking.highest].map((points) => 1 + ranking.table.filter((row) => row.name !== "us" && row.total > points).length);
  return [
    `We have ${shown.total} of 100 points.`,
    bare && (isBare ? `If the missing video counts too: place ${ranking.field?.place ?? ranking.rank} with ${ranking.total} points.` : `Without the video: place ${ranking.field?.bare ?? bare.rank} with ${bare.total} points.`),
    !isBare && !ranking.field && worst > best && `The single scores put us between place ${best} and ${worst}.`,
    "The agents read READMEs and lists of files, and don't know which project is ours.",
    ranking.field && `An agent had a first look at everybody, and ${formatNumber(ranking.field.of - 1)} go for the same prize as you. ${ranking.of - 1} of them have a score, the strongest first. The others count where the first look puts them, so the place is rough. Each comparison scores up to 30 more.`,
    !ranking.field && ranking.found >= ranking.of && `They compared ${ranking.of - 1} of the ${ranking.found} rivals that we found. Each comparison adds up to 30 more, the most promising first. Rivals without a README or code are left out.`,
    ranking.reached ? (!isBare && !ranking.field && worst > ranking.rank ? "This place is our target, but not every score agrees." : "We reached our target.") : ranking.stuck && "The last rounds didn't help, so real proof matters more now.",
  ].filter(Boolean).join(" ");
}

// What the first comparison needs, or the way to start it.
function describeNoRank() {
  const { rivals, brief, has_readme: hasReadme } = plan, blank = { icon: "rank", title: "Not compared yet" };
  if (!brief) return { ...blank, text: "The agents score every project with the judges' own criteria. First they have to read the hackathon's rules.", link: ["Open Rules", "rules"] };
  if (!rivals) return { ...blank, text: "The agents score you and your rivals with the judges' own criteria. First look for rivals.", link: ["Open Research", "research"] };
  if (!hasReadme) return { ...blank, text: "Judges read the README first, and your project has none yet. The agents write it with the first task, and the first comparison follows by itself.", link: ["Open Tasks", "build"] };
  return { ...blank, text: `The agents score your project and ${rivals === 1 ? "1 rival" : `${formatNumber(rivals)} rivals`} with the judges' own criteria, without knowing which one is yours.` };
}

function showRank() {
  const { ranking, history } = plan, isCarded = hasCard("rank");
  placeButton("rank", "start-rank", !ranking && !(isCarded && plan.step === "rank") && describeNoRank());
  find("start-rank").textContent = ranking ? "Compare again" : "Compare with the rivals";
  find("start-rank").disabled = false;
  if (isCarded && (ranking || plan.step === "rank")) find("start-rank").hidden = true; // the card has the button, or the menu
  find("rank-block").hidden = !ranking;
  if (!ranking) return tellHead("rank", "Not compared yet", RANK_LEAD);
  const isBare = Boolean(ranking.without_video && !plan.video); // the video is made at the very end, so until then its points say nothing about our work
  const shown = isBare ? ranking.without_video : ranking;
  const place = `${ranking.field ? "About " : ""}${ordinal(ranking.place.rank)} of ${ranking.place.of}`;
  tellHead("rank", place, [RANK_LEAD, isBare && "The video doesn't count yet.", ranking.is_old && "The code changed since then."].filter(Boolean).join(" "));
  showRaise(ranking);
  showProjects(ranking, isBare);
  const sortedGaps = [...ranking.gaps].sort((a, b) => pointsToWin(b) - pointsToWin(a));
  find("gaps").closest("section").hidden = !sortedGaps.length;
  redraw("gaps", [sortedGaps, sortedGaps.map(isPlanning), getChosenAgent(), plan.tasks.map(({ id, title, status, criterion }) => [id, title, status, criterion])], () => shorten("gaps", sortedGaps.map(makeGap), 5));
  showLeaders();
  find("rank-text").textContent = describeRank(ranking, isBare);
  find("chart-block").hidden = history.length < 2; // one point is no line
  const width = Math.min(860, find("chart").clientWidth); // 0 while it's folded
  if (width) redraw("chart", [history, width], () => makeChart(history, width));
}

PAGE_MENUS.rank = () => [
  plan.ranking && hasCard("rank") && { name: "Compare again", detail: "The agents score every project once more", icon: "refresh", work: () => startWork("rank") },
].filter(Boolean);

connectStart("start-rank", "rank-result", () => ({ what: "rank" }));
find("chart-block").querySelector("details").addEventListener("toggle", showRank);
