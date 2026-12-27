// Shows one of four pages, and asks for the newest data every few seconds.

const REFRESH_EVERY = 4000; // milliseconds
const PAGES = ["plan", "rivals", "proof", "agents"];
let lastWork = "";

function getPage() {
  const page = location.hash.slice(2); // "#/plan", because "#plan" would jump to an element with that name
  return PAGES.includes(page) ? page : "plan";
}

function showPage() {
  for (const page of PAGES) {
    find(`page-${page}`).hidden = page !== getPage();
    const link = document.querySelector(`nav a[href="#/${page}"]`);
    if (page === getPage()) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

async function ask(path) {
  const response = await fetch(path);
  if (response.status === 404) chosenTask = null; // this task was deleted
  if (!response.ok) throw new Error(`The server answered ${response.status}`);
  return response.text();
}

async function refresh() {
  try {
    showPlan(JSON.parse(await ask("/api/plan")));
    if (getPage() === "agents") {
      const work = await ask(chosenTask ? `/api/project?task=${chosenTask}` : "/api/project");
      if (work !== lastWork) showProject(JSON.parse(work)); // only redraw when something changed
      lastWork = work;
    }
    find("connection").textContent = "";
  } catch (error) {
    if (!(error instanceof TypeError) || !/fetch/i.test(error.message)) console.error(error);
    find("connection").textContent = "Not connected. Run: allnighter open";
  }
}

async function keepRefreshing() {
  if (!document.hidden) await refresh();
  setTimeout(keepRefreshing, REFRESH_EVERY);
}

window.addEventListener("hashchange", () => { showPage(); refresh(); window.scrollTo(0, 0); });
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
showPage();
keepRefreshing();
