// The page "People": who does what, and what the team decided.

// "Away, last seen 20 min ago", or what this person's agent does right now.
function describePresence(person) {
  if (person.work.length) return person.work.map(describeWork).join(". ");
  if (person.status === "invited") return plan.has_team ? "Invited. They accept GitHub's invitation, copy the project, and press \"Join the team\"" : "On your list. They can't see this plan yet";
  if (person.status === "away" && person.name !== plan.me) return `Away, last seen ${describeAgo(person.seen)}`;
  return person.doing ? `Does by hand: ${person.doing}` : "Nothing running";
}

function countTokens(person) {
  return Object.values(person.tokens).reduce((sum, tokens) => sum + tokens, 0);
}

async function removePerson({ name }) {
  const lose = plan.has_team ? " They lose the team's private repository on GitHub." : "";
  if (!await askPerson(`Remove ${name} from the team?`, `Remove ${name}`, `Their open tasks become free.${lose}`)) return;
  const said = (await act("member/remove", { name }))?.said;
  if (said) tellPerson(said); // it says what they can still open, so it may not go away by itself
}

function makePerson(person) {
  const { me, agents } = plan, isUs = person.name === me;
  const row = makeElement("li", "row"), words = makeElement("div", "words"), right = makeElement("div", "person-agents");
  const names = (isUs ? agents.filter((agent) => agent.here).map((agent) => agent.id) : person.agents).map(getAgentName).join(", ");
  words.append(makeElement("b", "", describePerson(person.name)), makeElement("span", "detail", describePresence(person)));
  if (plan.old.includes(person.name)) words.append(makeElement("span", "notice", "Has an old Allnighter, which doesn't see who does what. They should install the new one now."));
  right.append(names || (person.status === "invited" ? "" : "No agent yet"));
  if (countTokens(person)) right.append(makeElement("span", "detail", `${formatNumber(countTokens(person))} new tokens`));
  row.append(makeFace(person.name, true), words, right);
  if (!isUs) row.append(makeMore(`More for ${person.name}`, () => [{ name: "Remove from the team", icon: "delete", danger: true, work: () => removePerson(person) }]));
  return row;
}

function showPeople() {
  const { people, me, solo, has_team: hasTeam } = plan;
  const isAsked = !hasTeam && !solo; // the question on top of the page has the main button then
  find("member-open").hidden = Boolean(solo);
  find("member-open").className = isAsked ? "" : "main";
  find("member-text").textContent = hasTeam ? "GitHub invites them. They may then change this project's repository, and read the team's private one." : "You can give them tasks at once. They see this plan when it's on GitHub and all of you have joined the team.";
  find("member-send").textContent = hasTeam ? "Invite them" : "Add to the team";
  find("people-box").hidden = Boolean(solo);
  find("alone").hidden = !solo;
  redraw("alone", solo, () => (solo ? [makeBlank("person", `You work alone with ${getAgentName(solo)}`, "The plan fits one person, and nobody has to vote.", makeButton("Work with a team", leaveSolo, "main"))] : []));
  redraw("people", [people, plan.agents, plan.old, me, hasTeam, Math.floor(Date.now() / 60000)], () => people.map(makePerson));
  showSettings();
}

function leaveSolo() {
  return act("solo", { on: false });
}

const MEMORY_KINDS = { wants: "What you want", tried: "Didn't work", doubt: "Not settled yet" };

// The lead agent writes it, and every agent reads it before its work. What is wrong here leads all of them the wrong way, so a person can remove it.
function showMemory() {
  const { memory } = plan.lead;
  find("memory-box").hidden = !memory.length;
  find("memory-count").textContent = memory.length;
  redraw("memory", memory, () => shorten("memory", [...memory].reverse().map(({ id, kind, text }) => {
    const item = makeElement("li", "memory-point"), words = makeElement("div", "", text), remove = makeButton("Remove", () => act("memory/forget", { id }), "quiet");
    remove.setAttribute("aria-label", `Remove: ${text}`);
    words.append(makeElement("span", "detail", MEMORY_KINDS[kind] || kind));
    item.append(words, remove);
    return item;
  }), 5));
}

function showNotes() {
  const peopleNotes = plan.notes.filter((note) => note.by !== "agent");
  const agentNotes = plan.notes.filter((note) => note.by === "agent");
  const render = (note) => {
    const item = makeElement("li", "", note.text);
    item.append(makeElement("span", "detail", `${note.person === "me" ? "You" : describePerson(note.person)}, ${describeAgo(note.time)}`));
    return item;
  };
  showMemory();
  redraw("notes", [plan.notes, plan.me, Math.floor(Date.now() / 60000)], () => {
    if (!plan.notes.length) return [makeElement("li", "nobody", "Nothing yet. What you decide here, every agent hears with its next message.")];
    const items = peopleNotes.length ? shorten("notes", peopleNotes.map(render), 5) : [];
    if (agentNotes.length) {
      const box = makeElement("li"), details = makeElement("details"), list = makeElement("ul", "list");
      details.append(makeElement("summary", "", `What agents noted (${agentNotes.length})`), list);
      list.append(...agentNotes.map(render));
      box.append(details);
      items.push(box);
    }
    return items;
  });
}

PAGE_MENUS.team = () => [
  { name: plan.repository ? "Rename the repository" : "Put this project on GitHub", icon: "link", work: openRepository },
  plan.has_team && { name: "What teammates can see", icon: "settings", href: "#/settings" },
  { name: "How a team works together", icon: "help", work: tellAboutTeam },
];

// ---------- The project's repository. The team needs it first ----------

function openRepository() {
  const { repository, usual_team: friends, solo, name } = plan;
  find("repository-title").textContent = repository ? "Rename the repository" : "Put this project on GitHub";
  find("repository-text").textContent = repository ? `It's called ${repository} now. Your teammates' copies go on working.`
    : "It becomes a private repository. Your teammates need it before they can join. Any name works, and you can change it later."
      + (friends.length && !solo ? ` GitHub invites your usual team to it: ${friends.join(", ")}. They can read your unfinished work.` : "");
  find("repository-label").textContent = repository ? "New name" : "Name of the private repository";
  find("repository-button").textContent = repository ? "Rename it" : "Create it on GitHub";
  find("repository").placeholder = repository.split("/")[1] || name;
  openForm("repository-dialog");
}

connectForm("note-form", "plan/note", (fields) => ({ text: fields.text.value }), "Saved. Every agent hears it with its next message.");
connectForm("member-form", "plan/member/add", (fields) => ({ name: fields.name.value.trim() }));
connectForm("repository-form", "plan/repository", (fields) => ({ name: fields.name.value }));
document.addEventListener("DOMContentLoaded", () => addToHead("team", Object.assign(makeButton("Add a teammate", () => openForm("member-dialog")), { id: "member-open" }))); // app.js builds the head first
find("note-open").addEventListener("click", () => openForm("note-dialog"));

let wantsTeam = false; // before there is a repository
find("start-team").addEventListener("click", async () => {
  if (!plan.repository) { // first the repository, then the team
    wantsTeam = true;
    placeChoice();
    goTo("team", () => {
      openRepository();
      return find("repository");
    });
    return;
  }
  find("start-team").disabled = true;
  find("team-result").textContent = "Asking GitHub who is in your team.";
  try {
    const { said } = await sendToAllnighter("plan/team/look", {});
    find("team-result").textContent = "";
    if (await askPerson("Share this project with your team?", "Share it and join", said)) await sendToAllnighter("plan/start", { what: "team" });
  } catch (error) {
    find("team-result").textContent = error.message;
  }
  find("start-team").disabled = false;
  refresh();
});
find("start-solo").addEventListener("click", async () => {
  const agent = getChosenAgent();
  if (await askPerson(`Play alone with ${getAgentName(agent)}?`, "Play alone", "The plan gets smaller, nobody has to vote, and only this agent works. You can change it in the settings.")) act("solo", { on: true, agent });
});
