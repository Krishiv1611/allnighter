// The bar at the bottom: what runs right now on this laptop, or how it ended.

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

// These pages say already what Autopilot does. A failure is always shown.
function isToldAbove(job) {
  return !job.ended && job.name === "autopilot" && getPilotState() === "working" && ["tonight", "chat"].includes(getPage());
}

function nameJob(job) {
  const step = job.step === "read" ? JOB_NAMES.read : STEPS[job.step]?.[0]; // the title of "read" is a question
  const work = !job.ended && findOwnWork(); // Autopilot does many steps in one job
  return job.name !== "autopilot" ? step || JOB_NAMES[job.name] : work ? `Autopilot: ${nameWork(work)}` : "Autopilot";
}

// The last line is often about the push. What the agent itself said is more important, and stood hidden above it.
function describeJob(job, isFailure) {
  const last = job.lines.findLast((line) => line.trim()) || "";
  if (isFailure) return `${last} ${adviseAfter(last, canOpenConversation(job))}`;
  const [, said] = (job.result === "finished" && ["step", "read", "replan"].includes(job.name) && job.lines.findLast((line) => / new tokens: /.test(line))?.match(/ new tokens: (.*)/)) || [];
  return said ? `${said}${last.endsWith(said) ? "" : ` ${last}`}` : (!job.ended && job.doing) || last;
}

function canOpenConversation(job) { // to say what was wrong, or to ask why
  return Boolean(job.can_ask) && ["step", "read", "loop", "first", "replan"].includes(job.name);
}

const JOB_MARKS = { finished: ["done", "good"], stopped: ["stop", "warn"], failed: ["bad", "bad"], found: ["warn", "warn"] };

function showJob() {
  const { job } = plan;
  showLine();
  const hideJob = !job || job.started === closedJob || isToldAbove(job);
  find("job").querySelector(".job-line").hidden = hideJob;
  if (hideJob) find("job-log").hidden = true;
  find("job").hidden = hideJob && find("turns").hidden;
  if (!job) return;
  const foundProblems = job.result === "failed" && plan[job.name]?.problems?.length && plan[job.name].time >= job.started; // a check that finds something has worked
  const isFailure = job.result === "failed" && !foundProblems, state = !job.ended ? "running" : foundProblems ? "found" : job.result;
  const ends = { finished: "finished", stopped: "stopped", failed: "it didn't work", found: "finished, and found problems" };
  const time = describeDuration((job.ended || Date.now() / 1000) - job.started);
  find("job").className = `job ${state}`;
  redraw("job-mark", state, () => {
    if (state === "running") return [makeElement("span", "turning")];
    const [name, tone] = JOB_MARKS[state], mark = makeIcon(name);
    mark.classList.add(`tone-${tone}`);
    return [mark];
  });
  find("job-title").textContent = job.ended ? `${nameJob(job)}: ${ends[state]} after ${time}` : `${nameJob(job)}, ${time}`;
  find("job-last").textContent = describeJob(job, isFailure);
  find("job-watch").hidden = Boolean(job.ended) || getPage() === "chat";
  find("job-stop").hidden = Boolean(job.ended);
  find("job-close").hidden = !job.ended;
  find("job-open").hidden = !isFailure || !canOpenConversation(job);
  const text = job.lines.join("\n"), log = find("job-log");
  if (log.textContent === text) return;
  const isAtEnd = log.scrollTop + log.clientHeight >= log.scrollHeight - 20;
  log.textContent = text;
  if (isAtEnd) log.scrollTop = log.scrollHeight;
}

function showLog(isShown) {
  const log = find("job-log");
  log.hidden = !isShown;
  if (!isShown) return;
  log.scrollTop = log.scrollHeight;
  log.focus({ preventScroll: true });
}

const jobMore = makeMore("More about what runs", () => [
  { name: find("job-log").hidden ? "Show everything it printed" : "Hide what it printed", icon: "terminal", work: () => showLog(find("job-log").hidden) },
  canOpenConversation(plan.job) && { name: "Open its conversation", detail: "To ask about it, or to say what was wrong", icon: "chat", work: () => openAgent({ last_step: true }) },
]);
find("job-close").before(jobMore);

find("job-stop").addEventListener("click", () => (plan.job?.name === "autopilot" && plan.autopilot.on ? turnPilotOff() : act("stop", {})));
find("job-open").addEventListener("click", () => openAgent({ last_step: true }));
find("job-close").addEventListener("click", () => {
  closedJob = plan.job.started;
  localStorage.setItem("closed-job", closedJob);
  showJob();
});
// The chat and the terminal end above this bar. Otherwise they lie on its button "Stop".
new ResizeObserver(() => document.body.style.setProperty("--job-height", `${find("job").offsetHeight}px`)).observe(find("job"));

function nameQueuedJob({ what, title }) {
  if (what === "build" || what === "task") return title ? `Build: ${title}` : "Build the next free task";
  return { step: "The next step", loop: "Keep going without you", first: "Go for first place", replan: "Make the plan better" }[what] || JOB_NAMES[what] || what;
}

// What waits until the agents of this laptop are free. One after another, because two would change the same files.
let turnsOpen = false;
function showLine() {
  const { waiting, is_paused: isPaused, left_out: leftOut } = plan.line;
  const toggle = find("turns-toggle");
  toggle.hidden = !waiting.length;
  toggle.textContent = `${waiting.length} waiting`;
  toggle.setAttribute("aria-expanded", String(turnsOpen));
  find("turns").hidden = (!waiting.length && !leftOut) || (Boolean(isJobRunning()) && !turnsOpen && !leftOut);
  find("turns-left-out").textContent = leftOut ? `Left out: ${nameQueuedJob(leftOut)}. ${leftOut.why}` : "";
  find("turns-go").hidden = !isPaused || isJobRunning();
  redraw("turns-list", [waiting, isPaused], () => shorten("turns-list", waiting.map((item, place) => {
    const row = makeElement("li");
    row.append(makeElement("span", "detail", place ? "Then" : isPaused ? "Paused" : "Next"), makeElement("b", "", nameQueuedJob(item)), makeButton("Remove", () => act("line/leave", { id: item.id }), "quiet"));
    return row;
  }), 2));
}

find("turns-toggle").addEventListener("click", () => {
  turnsOpen = !turnsOpen;
  showLine();
});
find("turns-go").addEventListener("click", () => act("line/go", {}));
