// The page Activity: what the agents did on this laptop, and where the tokens went.

const RESULT_WORDS = { done: ["working", "Done"], nothing: ["Outdated", "No change"], failed: ["Failed", "Failed"], limit: ["Outdated", "Usage limit"], stopped: ["invited", "Stopped"] };
const OTHER_STEPS = { talk: "Your messages", scout: "Research", other: "Short questions" };

function nameStep(step) {
  return OTHER_STEPS[step] || STEPS[step.split("-")[0]]?.[0] || step;
}

// 1234567 is "1.2M". The exact number stands in the table.
function shortenNumber(number) {
  return number >= 1e6 ? `${(number / 1e6).toFixed(1)}M` : number >= 1e3 ? `${Math.round(number / 1e3)}k` : String(number);
}

function makeTile(name, value, text) {
  const tile = makeElement("div", "tile");
  tile.append(makeElement("dt", "", name), makeElement("dd", "", value), makeElement("dd", "detail", text));
  return tile;
}

// One column for each day. The number of a day stands below the chart while the mouse or the keyboard is on it.
function makeDays(days) {
  const most = Math.max(...days.map((day) => day.tokens), 1), box = makeElement("div", "days-box");
  const columns = makeElement("ul", "days"), tip = makeElement("p", "hint");
  const describe = (day) => `${formatTime(day.time, { weekday: "short", day: "numeric", month: "short" })}: ${formatNumber(day.tokens)} new tokens`;
  tip.textContent = `Highest day: ${formatNumber(most === 1 ? 0 : most)} new tokens`;
  columns.append(...days.map((day) => {
    const column = makeElement("li"), bar = makeElement("i");
    bar.style.height = `${(day.tokens / most) * 100}%`;
    column.tabIndex = 0;
    column.setAttribute("aria-label", describe(day));
    for (const event of ["mouseenter", "focus"]) column.addEventListener(event, () => { tip.textContent = describe(day); });
    column.append(bar);
    return column;
  }));
  const ends = makeElement("div", "days-ends");
  ends.append(makeElement("span", "", formatTime(days[0].time, { day: "numeric", month: "short" })), makeElement("span", "", "Today"));
  box.append(columns, ends, tip);
  return box;
}

function makeRowOf(cells) {
  const row = makeElement("tr");
  for (const [content, className] of cells) {
    const cell = makeElement("td", className);
    cell.append(content);
    row.append(cell);
  }
  return row;
}

function showActivity(activity) {
  const { today, total, count, wasted, days, steps, newest } = activity, limit = plan.autopilot.tokens;
  find("activity-empty").hidden = count > 0;
  find("activity-block").hidden = !count;
  if (!count) return;
  redraw("tiles", [today, total, count, wasted, limit], () => [
    makeTile("Today", shortenNumber(today), `new tokens, of ${formatNumber(limit)} for Autopilot`),
    makeTile("Last 14 days", shortenNumber(total), `new tokens in ${count} ${count === 1 ? "session" : "sessions"}`),
    makeTile("Without a result", `${total ? Math.round((wasted / total) * 100) : 0}%`, "of the tokens went into sessions that changed nothing, failed or were stopped"),
  ]);
  redraw("days", days, () => [makeDays(days)]);
  redraw("step-rows", steps, () => steps.map((step) => {
    const bar = makeElement("div", "bar");
    bar.append(makeElement("i"));
    bar.firstChild.style.width = `${(step.tokens / (steps[0].tokens || 1)) * 100}%`;
    return makeRowOf([[nameStep(step.step), ""], [bar, "bar-cell"], [formatNumber(step.tokens), "number"], [String(step.sessions), "number"], [step.wasted ? formatNumber(step.wasted) : "0", "number"]]);
  }));
  redraw("session-rows", newest, () => shorten("session-rows", newest.map((session) => {
    const [style, word] = RESULT_WORDS[session.result] || RESULT_WORDS.done, words = makeElement("div");
    words.append(makeElement("b", "", session.title && !/^The hackathon's step/.test(session.title) ? session.title : nameStep(session.step)), makeElement("span", "detail", session.said));
    return makeRowOf([[formatDay(session.time), "when"], [words, ""], [getAgentName(session.agent), ""], [makeElement("span", `status ${style}`, word), ""], [!session.minutes ? "" : session.minutes < 1 ? "under 1 min" : `${Math.round(session.minutes)} min`, "number"], [formatNumber(session.tokens), "number"]]);
  }), 12));
}
