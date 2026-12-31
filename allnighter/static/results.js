// What the pages Tests, Proof, Rank, Video and Entry share.

function capitalize(text) {
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
}

// "Dead button: Share does nothing. Make it work." has a title and what to do about it. A long first sentence stays whole.
function splitProblem(text) {
  const [, title, rest] = text.match(/^(.{8,160}?[.!?])\s+(\S.*)$/s) || [];
  return title ? [title, rest] : [text, ""];
}

// One row: what it is with an icon, a muted line, and what belongs to the right, such as a label or a button.
function makeResult(icon, tone, title, detail, ...right) {
  const row = makeElement("li", "row"), mark = makeIcon(icon), words = makeElement("div", "words");
  mark.classList.add(`tone-${tone}`);
  words.append(makeElement("b", "", title));
  if (detail) words.append(typeof detail === "string" ? makeElement("span", "detail", detail) : detail);
  row.append(mark, words, ...right);
  return row;
}

function makePicture(name, alt) {
  const link = Object.assign(makeElement("a"), { href: `/api/file/${name}?${plan.pictures[name]}`, target: "_blank", rel: "noopener" });
  link.append(Object.assign(makeElement("img"), { src: link.href, alt, loading: "lazy" }));
  return link;
}

// ---------- The one button of a page ----------

// The card with the next step stands on the page of its stage. Then a page leaves the main button to it.
function hasCard(page) {
  return find("now").closest(".page")?.id === `page-${page}`;
}

function hasCardButton(page) {
  return hasCard(page) && [...find("now").querySelectorAll(".main")].some((button) => !button.closest("[hidden]"));
}

// The button stands beside the page's title. While there is nothing to show yet, it stands in the empty place, which says what belongs there.
// blank: { icon, title, text, link }, or nothing. link: [text, page], if something else has to be done first, or false, if nobody can do anything now.
function placeButton(page, id, blank) {
  const button = find(id), acts = find(`page-${page}`).querySelector(".page-acts"), slot = find(`${page}-blank`);
  const isInBlank = Boolean(blank) && blank.link === undefined;
  button.className = hasCardButton(page) ? "" : "main";
  button.hidden = Boolean(blank) && !isInBlank;
  if (!isInBlank && button.parentElement !== acts) acts.prepend(button);
  slot.hidden = !blank;
  redraw(slot.id, blank || null, () => {
    if (!blank) return [];
    const link = blank.link && makeElement("a", hasCardButton(page) ? "button" : "button main", blank.link[0]);
    if (link) link.href = `#/${blank.link[1]}`;
    return [makeBlank(blank.icon, blank.title, blank.text, isInBlank ? button : link)];
  });
}

// For a row in a menu: start this work, and say why if it doesn't start. A button uses connectStart.
async function startWork(what) {
  let problem = "";
  try {
    const { said } = await sendToAllnighter("plan/start", { what });
    if (said) showToast(said);
  } catch (error) {
    problem = error.message;
  }
  await refresh();
  if (problem) tellPerson(problem);
  else if (isJobRunning()) find("job").focus({ preventScroll: true });
}

// ---------- What an agent found that looked at the project ----------

function makeLook(name, look) {
  const [icon, tone, text] = look.serious ? ["bad", "bad", `${look.serious} serious`] : look.found ? ["warn", "warn", `${look.found} small`] : ["done", "good", "Nothing found"];
  const row = makeResult(icon, tone, name, `${look.agent ? `${getAgentName(look.agent)}, ` : ""}${describeAgo(look.time)}: ${look.summary}`, makeLabel(text, tone));
  const details = makeElement("details"), list = makeElement("ul", "plain-list");
  list.append(...makeItems(look.tried));
  details.append(makeElement("summary", "", look.tried.length === 1 ? "What it tried" : `${look.tried.length} things that it tried`), list);
  row.querySelector(".words").append(details);
  return row;
}

// What an agent that knows nothing about the project saw in the pictures.
function showEyes(what) {
  const seen = plan.eyes[what];
  find(`eyes-${what}-block`).hidden = !seen?.what;
  redraw(`eyes-${what}`, seen || null, () => {
    if (!seen?.what) return [];
    const facts = makeElement("dl", "facts"), list = makeElement("ul", "list");
    facts.append(...makeFacts([["What they think it is", seen.what], ["For whom", seen.who], ["What confused them", seen.confused || "Nothing"], ["What they would tell another judge", seen.retell]]));
    list.append(...seen.weaknesses.map((item) => makeResult("warn", "warn", item.problem, `Better: ${item.fix}`)));
    return [facts, list];
  });
}
