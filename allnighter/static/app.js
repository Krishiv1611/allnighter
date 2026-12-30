// Shows one page at a time, and asks for the newest data every few seconds.

const REFRESH_EVERY = 4000; // milliseconds
let lastWork = "";
let newestQuestion = 0;
const NOT_THERE = "Allnighter doesn't answer";

function getPage() {
  const [page] = location.hash.slice(2).split("/"); // "#/rules", because "#rules" would jump to an element with that name. "#/build/3f2a" is one task on the page Tasks
  return PAGES.some((known) => known.page === page) ? page : "tonight";
}

function showPage() {
  const shown = getPage();
  document.body.dataset.page = shown;
  for (const { page } of PAGES) find(`page-${page}`).hidden = page !== shown;
  closeMenu();
  showPlace(shown);
}

// A link that leads to one part of a page. getPart runs when that page is there.
let getPart = null;
function goTo(page, get) {
  getPart = get;
  if (getPage() === page) showPart();
  else location.hash = `#/${page}`;
}

function showPart() {
  const part = getPart?.();
  getPart = null;
  if (!part) return;
  if (part.hidden) part.parentElement.querySelector(":scope > .more button")?.click(); // further down in a long list
  part.scrollIntoView({ block: "center" });
  if (!part.matches("input, button")) part.tabIndex = -1;
  part.focus({ preventScroll: true });
}

// The question "a team, or alone?" stands on the Overview and on People until it's answered. Whoever was invited has to join before anything else.
function placeChoice() {
  const { has_team: hasTeam, solo, repository } = plan;
  const page = getPage(), choice = find("no-team");
  choice.hidden = hasTeam || Boolean(solo) || !["tonight", "team"].includes(page);
  if (choice.hidden) return;
  const slot = document.querySelector(page === "team" ? "#page-team .team-slot" : repository ? "#join-slot" : isFirstUse() ? "#setup .team-slot" : "#needs .team-slot");
  if (choice.parentElement !== slot) slot.append(choice);
  const isNext = wantsTeam && !repository && page === "team"; // they pressed "Play with a team" already
  find("choose-title").textContent = isNext ? "Now put this project on GitHub" : repository ? "Join your team" : "Do you play with a team, or alone?";
  find("start-team").hidden = isNext;
  find("choose-text").textContent = isNext ? 'Press "Create it on GitHub" below. After that, your friends can join.' : repository ? "Only this laptop sees this plan so far. Join, and the whole team sees the same one. The project's owner goes first."
    : "Your friends need this project on GitHub before they can join.";
  find("start-team").textContent = repository ? "Join the team" : "Play with a team";
  find("start-team").className = repository ? "main" : "";
  find("start-solo").disabled = !getChosenAgent();
}

// The card with the next step stands on the Overview, and on the page of its own step.
function placeNow() {
  const stage = getStage(plan.part), page = getPage() === stage?.page ? stage.page : "tonight";
  const slot = document.querySelector(`#page-${page} .now-slot`);
  if (find("now").parentElement !== slot) slot.append(find("now"));
}

function showEverything(newPlan) {
  plan = newPlan;
  document.body.classList.remove("loading");
  document.title = `${PAGES.find(({ page }) => page === getPage()).name} - ${plan.name}`;
  find("project-name").textContent = plan.name;
  for (const show of [
    showJob, showTime, showNow, placeNow, showWaiting, showSetup, showPilot, placeChoice, showEvents, showFirst, showPageLinks, showInbox, showLid, showRules, showResearch, showFindings, showIdeas, showName, showPlanTasks,
    showCheck, showEvidence, showRank, showVideo, showSubmission, showPeople, showKeys, showTogether, showNotes, showRoles, showModels, showAgents, showTalk, showTerminals,
  ]) show();
}

async function ask(path) {
  const response = await fetch(path).catch(() => { throw new Error(NOT_THERE); });
  if (response.status === 404) chosenTask = null; // this task was deleted
  if (!response.ok) throw new Error(`The server answered ${response.status}`);
  return response.text();
}

async function refresh() {
  const question = ++newestQuestion;
  try {
    const newPlan = await ask("/api/plan");
    if (question !== newestQuestion) return; // an old answer would take back for a moment what the person has just done
    showEverything(JSON.parse(newPlan));
    if (getPage() === "agents") {
      const work = await ask(chosenTask ? `/api/project?task=${chosenTask}` : "/api/project");
      if (work !== lastWork) showProject(JSON.parse(work)); // only redraw when something changed
      lastWork = work;
    }
    if (getPage() === "activity") showActivity(JSON.parse(await ask("/api/sessions")));
    find("connection").textContent = "";
  } catch (error) {
    const isThere = error.message !== NOT_THERE;
    if (isThere) console.error(error);
    find("connection").textContent = isThere ? "Something on this page went wrong. It tries again by itself."
      : `Not connected. ${startPort ? "Open Allnighter from the Start menu" : "Start Allnighter again"}, and this page goes on by itself.`;
  }
}

async function keepRefreshing() {
  if (!document.hidden) await refresh();
  setTimeout(keepRefreshing, REFRESH_EVERY);
}

window.addEventListener("hashchange", () => {
  const isSamePage = document.body.dataset.page === getPage(); // only a task was opened or closed
  showPage();
  if (plan) showEverything(plan); // at once, and then with the newest data
  refresh();
  if (!isSamePage) window.scrollTo(0, 0);
  showPart();
});
// Its address would be the name of a page.
document.querySelector(".skip").addEventListener("click", (event) => {
  event.preventDefault();
  find("main").focus();
});
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });

// The Windows app has a first page with all projects. It tells us where that is.
const startPort = Number(new URLSearchParams(location.search).get("start"));
find("links").value = new URLSearchParams(location.search).get("link") || ""; // they had it already when they named the hackathon
let isLeaving = false;
if (startPort) {
  find("all-projects").hidden = false;
  find("all-projects").href = `http://127.0.0.1:${startPort}/`;
  find("all-projects").addEventListener("click", () => { isLeaving = true; });
  window.addEventListener("beforeunload", (event) => {
    const isBusy = plan && (isJobRunning() || plan.talk.some(({ state }) => state === "working") || plan.searches.some(({ problem }) => !problem));
    if (!isLeaving && isBusy) event.preventDefault(); // closing the window stops these agents
  });
}
buildFrame();
// Whatever sticks to the top is as high as the frame, also when its words need two rows.
new ResizeObserver(([{ target }]) => document.documentElement.style.setProperty("--top", `${target.offsetHeight}px`)).observe(document.querySelector(".top"));
showPage();
keepRefreshing();
