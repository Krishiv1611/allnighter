// The page "Rules": what must be submitted, how judges score, and what else counts.

function capitalise(text) {
  return text ? text[0].toUpperCase() + text.slice(1) : "";
}

// The card with the next step has the one main button of its page.
function hasNextStep(page) {
  const card = find("now").closest(`#page-${page}`);
  return Boolean(card) && !find("now").hidden;
}

// What the plan knows about each point that must be submitted. Only a link that Python opened on this very code is verified.
const POINT_STATES = {
  opened: ["done", "good", "Verified"], broken: ["bad", "bad", "Link doesn't open"], said: ["todo", "link", "Claimed"], missing: ["warn", "warn", "Missing"],
  confirmed: ["done", "good", "Confirmed"], needless: ["done", "muted", "Not needed"], unknown: ["todo", "", ""],
};

function describePoint({ name, answer, state, why }) {
  if (plan.submission || state !== "missing") return { name, detail: why || answer, state };
  // Nobody has written the answers yet, so only these two can be known.
  if (/video/i.test(name)) return plan.video ? { name, detail: "The video is made. Upload it before you submit.", state: "unknown" } : { name, detail: "", state: "missing" };
  if (/\b(live|online|hosted|deployed)\b.*\b(demo|link|url|app|site|version)\b|\bdemo (link|url)\b/i.test(name)) return { name, detail: plan.online, state: plan.online ? "said" : "missing" };
  return { name, detail: "", state: "unknown" };
}

function makePoint({ name, detail, state }) {
  const [icon, tone, word] = POINT_STATES[state];
  const row = makeElement("li", "row"), words = makeElement("div", "words"), mark = makeIcon(icon);
  mark.classList.add(`tone-${tone || "muted"}`);
  words.append(makeElement("b", "", capitalise(name)));
  if (detail) {
    const more = makeElement("span", "detail");
    more.append(/^https?:\/\/\S+$/.test(detail) ? makeLink(detail, detail) : detail);
    words.append(more);
  }
  row.append(mark, words, ...(word ? [makeLabel(word, tone)] : []));
  return row;
}

function makeCriterion({ name, means, weight }, sum) {
  const share = Math.round((weight / sum) * 100);
  const row = makeElement("li"), words = makeElement("div"), bar = makeElement("div", "bar");
  words.append(makeElement("b", "", name), ...(means ? [" ", makeElement("span", "tone-muted", capitalise(means))] : []));
  bar.append(makeElement("i"));
  bar.firstChild.style.width = `${share}%`;
  row.append(words, makeElement("b", "share", `${share}%`), bar);
  return row;
}

function showRules() {
  find("judges-link").hidden = !plan.winners?.judges;
  const { brief } = plan;
  find("rules-block").hidden = !brief;
  find("rules-empty").hidden = Boolean(brief);
  if (!brief) {
    tellHead("rules", "Rules", findPage("rules").lead);
    const isAbove = hasNextStep("rules"); // then the field for the link stands on this page already
    redraw("rules-empty", isAbove, () => {
      const link = makeElement("a", "button", "Paste the link");
      link.href = "#/tonight";
      return [makeBlank("rules", "No rules yet", "An agent reads the hackathon's page. Then this page shows what you must submit and how judges score.", !isAbove && link)];
    });
    return;
  }
  tellHead("rules", "Rules", `${brief.name}, ${brief.deadline_time > Date.now() / 1000 ? "ends" : "ended"} ${formatDate(brief.deadline_time)}`);
  const missing = brief.unconfirmed || [];
  find("unconfirmed").hidden = missing.length === 0;
  find("unconfirmed").textContent = `Check these yourself, because no saved page confirms them: ${missing.join("; ")}`;

  const points = plan.answers.map(describePoint);
  redraw("must", points, () => points.map(makePoint));
  find("must-hint").hidden = !points.some(({ state }) => state === "said");
  const sum = brief.criteria.reduce((total, item) => total + item.weight, 0);
  redraw("criteria", brief.criteria, () => brief.criteria.map((item) => makeCriterion(item, sum)));

  const list = (value) => (Array.isArray(value) ? value.join("; ") : value);
  redraw("rules-more", [brief, plan.begins], () => makeFacts([
    ["How judging works", capitalise(brief.judging)], ["Prizes", list(brief.tracks)], ["Tools of the sponsors", brief.sponsors ? "" : list(brief.sponsor_tools)],
    ["It begins", plan.begins && formatDate(plan.begins)], ["Deadline", formatDate(brief.deadline_time)], ["Also to submit", brief.hand_ins?.map((item) => `${item.what}${item.due ? `, until ${formatDate(item.due)}` : ""}`).join("; ")],
    ["Live final", brief.final?.time && `${formatDate(brief.final.time)}. ${brief.final.how || ""}`], ["Team", brief.team_size?.length ? `${brief.team_size.join(" to ")} people` : ""], ["Who may enter", brief.who_may_enter],
    ["Code from before the start", brief.old_code], ["AI judges", brief.ai_judges], ["Video", brief.video_seconds && `At most ${brief.video_seconds} seconds`],
    ["Will judges see a user interface?", brief.frontend ? "Yes, so design counts" : "No"], ["Read from", list(brief.sources)],
  ]));

  const others = plan.credits.filter((use) => !plan.sponsors.some((item) => item.tool === use.tool)).map(({ tool }) => ({ tool, counts: "no" }));
  const sponsors = [...plan.sponsors, ...others];
  find("sponsors-block").hidden = sponsors.length === 0;
  redraw("sponsors", [sponsors, plan.credits], () => sponsors.map(makeSponsor));
}

// ---------- Sponsors ----------

const HOW_IT_COUNTS = { must: ["warn", "Required"], criterion: ["good", "Judges score it"], prize: ["link", "Has its own prize"], no: ["", "Brings no points"] };

function makeSponsor(item) {
  const row = makeElement("li", "row sponsor"), words = makeElement("div", "words");
  const [tone, text] = HOW_IT_COUNTS[item.counts];
  words.append(makeElement("b", "", item.tool));
  if (item.why && item.counts !== "criterion") words.append(makeElement("span", "detail", item.why));
  if (item.credits) {
    const credits = makeElement("span", "detail", `Credits: ${item.credits}. `);
    if (item.claim) credits.append(makeLink(item.claim, "Get them"));
    words.append(credits);
  }
  const use = plan.credits.find(({ tool }) => tool === item.tool);
  if (use) {
    const bar = makeElement("div", "bar");
    bar.append(makeElement("i"));
    bar.firstChild.style.width = `${Math.min(100, (use.paid / use.limit) * 100)}%`;
    words.append(bar, makeElement("span", "detail", `${formatNumber(use.paid)} of ${formatNumber(use.limit)} paid calls used, ${formatNumber(use.saved)} more answered from saved copies. Now at most ${formatNumber(use.allowed)}, the rest is kept for the end.`));
  }
  row.append(words, makeLabel(item.share ? `${text}: ${Math.round(item.share * 100)}% of all points` : text, tone));
  return row;
}

// ---------- What people need less often ----------

find("judges-link").querySelector("a").addEventListener("click", (event) => {
  event.preventDefault();
  showWhoJudges();
});

function showWhoJudges() {
  goTo("research", () => {
    find("judges").querySelector("details").open = true;
    return find("judges");
  });
}

async function clearPlan() {
  if (!await askPerson(`Clear the plan of ${plan.brief.name} for the whole team?`, "Clear the plan", "Do this only if this project itself takes part in another hackathon. A new project belongs into a new folder. The code stays. Rules, rivals, ideas, tasks, proof and the video move into .allnighter/old.")) return;
  const answer = await act("fresh", {});
  if (answer) showToast(answer.said || "The plan is empty now.");
}

PAGE_MENUS.rules = () => (plan.brief ? [
  plan.winners?.judges && { name: "Who judges", detail: "What each of them cares about", icon: "team", work: showWhoJudges },
  { name: "The deadline changed", detail: "For the whole team", icon: "clock", work: () => openForm("deadline-dialog") },
  { name: "Use this project for another hackathon", detail: "Clears the plan for everybody", icon: "refresh", danger: true, work: clearPlan },
].filter(Boolean) : []);

connectForm("deadline-form", "plan/deadline", (fields) => ({ deadline: new Date(fields.deadline.value).toISOString() }), "Saved. Every agent works towards the new deadline.");
