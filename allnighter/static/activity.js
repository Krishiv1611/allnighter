// The page Activity: what people and agents did, and where the tokens went.

const RESULT_WORDS = { done: ["Done", "good", "done"], nothing: ["No change", ""], failed: ["Failed", "bad", "bad"], limit: ["Usage limit", "warn", "clock"], stopped: ["Stopped", "", "stop"] };
const OTHER_STEPS = { talk: "Your messages", scout: "Research", other: "Short questions" };

function nameStep(step) {
  return OTHER_STEPS[step] || STEPS[step.split("-")[0]]?.[0] || step;
}

// 1234567 is "1.2M". The exact number stands in the table.
function shortenNumber(number) {
  return number >= 1e6 ? `${(number / 1e6).toFixed(1)}M` : number >= 1e3 ? `${Math.round(number / 1e3)}k` : String(number);
}

// ---------- The tokens ----------

function makeToday(today, limit) {
  const line = makeElement("div", "tokens-line"), bar = makeElement("div", "bar"), part = makeElement("i", today >= limit ? "full" : "");
  line.append(makeElement("b", "number", formatNumber(today)), makeElement("span", "number tone-muted", `of ${formatNumber(limit)} that Autopilot may use`));
  part.style.width = `${Math.min(1, today / limit) * 100}%`;
  bar.append(part);
  bar.setAttribute("aria-hidden", "true"); // the numbers say it
  return [line, bar];
}

// One column for each day. The number of a day stands below the chart while the mouse or the keyboard is on it.
function makeDays({ days, total, count, wasted }) {
  const most = Math.max(...days.map((day) => day.tokens), 1);
  const columns = makeElement("ul", "days"), tip = makeElement("p", "hint");
  const describe = (day) => `${formatTime(day.time, { weekday: "short", day: "numeric", month: "short" })}: ${formatNumber(day.tokens)} new tokens`;
  const usual = `Last 14 days: ${shortenNumber(total)} new tokens in ${count} ${count === 1 ? "session" : "sessions"}.${wasted ? ` ${Math.round((wasted / total) * 100)}% of them went into sessions without a result.` : ""}`;
  tip.textContent = usual;
  columns.setAttribute("aria-label", "New tokens each day");
  columns.append(...days.map((day) => {
    const column = makeElement("li"), bar = makeElement("i");
    bar.style.height = `${(day.tokens / most) * 100}%`;
    column.tabIndex = 0;
    column.setAttribute("aria-label", describe(day));
    for (const event of ["mouseenter", "focus"]) column.addEventListener(event, () => { tip.textContent = describe(day); });
    for (const event of ["mouseleave", "blur"]) column.addEventListener(event, () => { tip.textContent = usual; });
    column.append(bar);
    return column;
  }));
  const ends = makeElement("div", "days-ends");
  ends.append(makeElement("span", "", formatTime(days[0].time, { day: "numeric", month: "short" })), makeElement("span", "", "Today"));
  return [columns, ends, tip];
}

function makeStepRow(step, most) {
  const row = makeElement("tr"), bar = makeElement("div", "bar"), part = makeElement("i");
  part.style.width = `${(step.tokens / (most || 1)) * 100}%`;
  bar.append(part);
  for (const [content, className] of [[nameStep(step.step), ""], [bar, "bar-cell"], [formatNumber(step.tokens), "number"], [String(step.sessions), "number"], [formatNumber(step.wasted), "number"]]) {
    const cell = makeElement("td", className);
    cell.append(content);
    row.append(cell);
  }
  return row;
}

// ---------- One list of what happened: the team's news, and the sessions on this laptop ----------

let lastActivity = null;
let feedShown = localStorage.getItem("feed-shown") || "all"; // or "mine"

function nameSession(session) {
  return session.title && !/^The hackathon's step/.test(session.title) ? session.title : nameStep(session.step);
}

function listFeed(sessions) {
  const finished = (session) => `finished: ${nameSession(session)}`;
  const news = plan.events.map((event) => ({ ...event, text: nameSteps(event.text), isMine: event.person === plan.me }))
    // Our agent finished a task, and its session says the same with more details
    .filter((event) => !event.isMine || !sessions.some((session) => session.result === "done" && event.text === finished(session) && Math.abs(session.time - event.time) < 600));
  return [...news, ...sessions.map((session) => ({ ...session, person: plan.me, isMine: true, isSession: true }))].sort((one, other) => other.time - one.time);
}

function makeFeedRow(item) {
  const row = makeElement("li", "row"), words = makeElement("div", "words"), facts = makeElement("div", "feed-facts");
  const isNew = Date.now() / 1000 - item.time < 24 * 3600;
  if (item.isSession) {
    const [word, tone, icon] = RESULT_WORDS[item.result] || RESULT_WORDS.done;
    words.append(makeElement("span", "", `Your ${getAgentName(item.agent)}: ${nameSession(item)}`), ...(item.said ? [makeElement("span", "detail feed-said", item.said)] : []));
    facts.append(makeLabel(word, tone, icon), makeElement("span", "number", [item.minutes && (item.minutes < 1 ? "under 1 min" : `${Math.round(item.minutes)} min`), `${shortenNumber(item.tokens)} tokens`].filter(Boolean).join(", ")));
  } else {
    const link = makeElement("a", "", `${describePerson(item.person)} ${item.text}`);
    link.href = `#/${item.page}`;
    words.append(link);
  }
  facts.append(makeElement("time", "", isNew ? describeAgo(item.time) : formatDay(item.time)));
  row.append(makeFace(item.person), words, facts);
  return row;
}

function showFeed() {
  const feed = listFeed(lastActivity.newest), hasOthers = !plan.solo && plan.people.length > 1;
  const shown = feedShown === "mine" && hasOthers ? feed.filter((item) => item.isMine) : feed;
  find("feed-filter").hidden = !hasOthers;
  for (const name of ["all", "mine"]) find(`feed-${name}`).setAttribute("aria-pressed", feedShown === name);
  redraw("feed", [shown, plan.me, Math.floor(Date.now() / 60000)], () => {
    if (shown.length) return shorten("feed", shown.map(makeFeedRow), 12);
    const item = makeElement("li");
    item.append(makeBlank("clock", "Nothing happened yet", "Finished tasks, checks, decisions and the work of your agents appear here."));
    return [item];
  });
}

function showActivity(activity) {
  const { today, total, count, wasted, days, steps } = activity, limit = plan.autopilot.tokens;
  lastActivity = activity;
  redraw("tokens-today", [today, limit], () => makeToday(today, limit));
  redraw("days", [days, total, count, wasted], () => (count ? makeDays(activity) : []));
  find("steps-box").hidden = !steps.length;
  redraw("step-rows", steps, () => steps.map((step) => makeStepRow(step, steps[0].tokens)));
  showFeed();
}

for (const name of ["all", "mine"]) {
  find(`feed-${name}`).addEventListener("click", () => {
    feedShown = name;
    localStorage.setItem("feed-shown", name);
    showFeed();
  });
}

PAGE_MENUS.activity = () => [
  { name: "What is counted here", icon: "help", work: () => tellAbout("the numbers", [
    ["New tokens", "What an agent reads for the first time and what it writes. They count toward Autopilot's limit for one day."],
    ["Only this laptop", "Each laptop counts its own sessions. The news of your teammates come from the plan that you share."],
    ["Not counted", "What you do in an agent's own window."],
  ]) },
  { name: "Change Autopilot's daily limit", icon: "settings", href: "#/settings" },
];
