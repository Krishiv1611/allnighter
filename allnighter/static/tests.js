// The page "Tests": what works, what doesn't, what judges will see, and the link that they open.

function countProblems(number) {
  return `${number} ${number === 1 ? "problem" : "problems"}`;
}

function describeTests(check) {
  if (!check) return "Nothing was tested yet";
  const ago = describeAgo(check.time);
  if (check.is_old) return `The code changed since the last test, ${ago}`;
  return `${check.problems.length ? countProblems(check.problems.length) : describePassed(check)}, checked ${ago}`;
}

// "building and testing, because I found no tests" has a name and a reason.
function splitReason(text) {
  const [, name, reason] = text.match(/^(.+?)(?:, because |: )(.+)$/s) || [];
  return (name ? [name, reason] : [text, ""]).map(capitalize);
}

function showCheck() {
  const { check, step } = plan, isCarded = hasCard("check");
  tellHead("check", "Tests", describeTests(check));
  placeButton("check", "start-check", !check && !isCarded && {
    icon: "check", title: "Not tested yet", text: "Allnighter builds the project, runs its tests, clicks through the demo and looks for leaked keys. It needs no AI, so do it as often as you like.",
  });
  find("start-check").hidden = isCarded && step === "check"; // the card has this button
  find("start-check").disabled = isJobRunning();
  showLiveLink();
  const isListed = isCarded && step === "fix"; // the card has these problems already
  const forPeople = find("online").hidden ? check?.person || [] : []; // it's about the link, and that has its own row
  const problems = isListed ? [] : check?.problems || [], untested = check?.skipped || [], passed = check?.passed || [];
  find("problems-block").hidden = !problems.length && !forPeople.length;
  find("problems-count").textContent = problems.length + forPeople.length;
  redraw("check-list", [problems, forPeople], () => shorten("check-list", [
    ...problems.map((text) => makeResult("bad", "bad", ...splitProblem(text))),
    ...forPeople.map((text) => makeResult("person", "warn", ...splitProblem(text))),
  ], 6));
  find("untested-block").hidden = !untested.length;
  redraw("untested-list", untested, () => untested.map((text) => makeResult("warn", "warn", ...splitReason(text))));
  find("passed-block").hidden = !passed.length;
  find("passed-count").textContent = passed.length;
  redraw("passed-list", passed, () => passed.map((text) => makeResult("done", "good", capitalize(text))));
  showShots();
  showTest();
  showEyes("app");
}

function showShots() {
  const { desktop, phone } = plan.pictures;
  find("shots-block").hidden = !desktop && !phone;
  redraw("shots", [desktop, phone], () => [
    ...(desktop ? [makePicture("desktop", "Our project on a computer")] : []),
    ...(phone ? [makePicture("phone", "Our project on a phone")] : []),
  ]);
}

function showLiveLink() {
  const { online, demo, hosting, me } = plan;
  const isOurs = !hosting?.by || ["me", me].includes(hosting.by);
  const follows = !hosting?.commit ? "" : hosting.host === "pages" ? " Each push goes there by itself." : ` Newer versions go there by themselves after a passed test on ${isOurs ? "this laptop" : `${hosting.by}'s laptop`}.`;
  find("online").hidden = !demo && !online;
  redraw("online-text", [online, demo, follows], () => (online ? [makeLink(online, online), `${follows && "."}${follows}`] : [`Not online yet. So far it runs only on a laptop: ${demo}`]));
  find("host").hidden = !isOurs || hosting?.host === "pages" || Boolean(online && !hosting);
  find("host").textContent = hosting?.commit ? "Put the newest version online" : "Put it online";
  find("host").disabled = isJobRunning();
}

// ---------- The deep test: agents that try to break it ----------

function showTest() {
  const { test, step } = plan, looks = test?.looks || [];
  find("test-block").hidden = !test;
  find("test-text").textContent = !test ? "" : step === "test" ? `Round ${Math.max(1, test.round)} is going on.`
    : test.serious ? `Round ${test.round} found serious problems. They are tasks now, and agents test again after the repair.` : `Round ${test.round} found nothing serious.`;
  redraw("test-list", [looks, Math.floor(Date.now() / 60000)], () => looks.map((look) => makeLook(look.name, look)));
}

async function startDeepTest() {
  const more = "They are the agents that built the least of it. One uses the project like a real user, one attacks it, and one reads its code and its tests. What they find becomes tasks. This also happens by itself when the tasks are done and the tests have passed.";
  if (plan.test || await askPerson("Let 3 agents try to break it?", "Start the deep test", more)) startWork("test");
}

PAGE_MENUS.check = () => [
  plan.brief && !isJobRunning() && { name: "Deep test with 3 agents", detail: "They try to break the project", icon: "spark", work: startDeepTest },
  { name: "Save a link of your own", detail: "If you put the project online yourself", icon: "link", work: () => openForm("online-dialog") },
].filter(Boolean);

connectStart("start-check", "check-result", () => ({ what: "check" }));
connectForm("online-form", "plan/online", (fields) => ({ link: fields.link.value }));
connectStart("host", "host-result", async () => {
  const { name, keys } = JSON.parse(await ask("/api/host"));
  const more = `Everybody on the internet can open it then.${name === "Vercel" ? " If you aren't signed in to Vercel, a window opens for that. The free plan is enough." : ""}${keys.length ? ` These settings from your .env are copied to your Vercel account, because the project needs them: ${keys.join(", ")}. Visitors can use the project with them, so they can use up your credits.` : ""}`;
  return await askPerson(`Put the project on ${name}?`, "Put it online", more) && { what: "host", keys };
});
