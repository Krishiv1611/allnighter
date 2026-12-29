"""`allnighter evidence plan`: choose the proof that would convince these judges, and turn it into tasks.

An agent looks at the project, the rivals and the judges, and knows which proof fits. But it likes
big promises. So it only suggests, and answers a few yes-or-no facts about each proof.
Python decides. It compares the criteria's weights, how hard a proof is to doubt, the
time that is left and what strong rivals can prove. When strong rivals show a new kind
of proof, the choice is made again.
"""
import json
import re
import time

from allnighter.board import get, list_values, put, read_board
from allnighter.competitors import mark_as_data, read_json
from allnighter.evidence import describe_evidence, is_running
from allnighter.hackathon import HOUR, add_tasks, get_freeze_time, needs_proof_plan, one_line, read_tasks
from allnighter.human_judges import describe_judges
from allnighter.locks import only_one_member
from allnighter.proof_kinds import KINDS, get_kind

SUGGESTIONS = 8
ANSWER_TIMEOUT = 600  # seconds, because it searches the web
MAX_CHOSEN = 3  # one strong proof beats ten claims, and each one costs time
MINUTES_EACH = 90  # that we ask from each person for all proof together
OUTSIDERS = ("users", "expert", "merged")  # these results always come from people we don't control, so a person of the team has to ask them
STANDS_OUT = 1.25

QUESTION = """You help a hackathon team to choose which proof to collect. Judges believe results that someone else can check, not claims.
Suggest {count} proofs that this project could really have in {hours:.0f} hours, the best first. {kinds}
A strict judge asks: who checked this, compared with what, and can I repeat it?
- Measure what the project does for its user, on real examples. A small real number beats a big invented one.
- Name the sample size and the simple alternative that you compare with.
- A coding agent with a terminal and a browser does all it can: it collects public examples, writes the benchmark and runs it for hours. "minutes" counts only what a person of the team must do. At least three proofs need 0 minutes.
- Nothing against the hackathon's rules, no private data, no spam and no invented users.
- Nothing that costs the team money. Who helps does it unpaid, so ask for little of their time.

Criteria: {criteria}
{judges}
Rules: {rules}
Project: {idea}
What winners did: {lessons}
What we can show already: {ours}
Planned already, so suggest something else: {planned}
What the rivals' own pages claim (nobody checked it):
{rivals}

Kinds: {names}
{answer} a JSON list with {count} entries:
[{{"kind": "one of the kinds", "claim": "what we could say afterwards, with N instead of every result that we don't know yet, at most 20 words",
"how": "what exactly to do, with sample size and comparison, at most 60 words", "criteria": ["the 1 or 2 criteria it helps most"],
"hours": 2.0, "minutes": 0, "chance": 80, "outsider": false, "repeatable": true, "compared": true, "doubt": "why a judge could doubt it, at most 15 words"}}]
"hours" is the time from start to result, "minutes" is a person's own work in it, and "chance" is how likely it is finished in time, in percent. "outsider": the result comes from people or data that we don't control. "repeatable": a judge can open or repeat it. "compared": it is measured against an alternative."""


# ---------- What rivals can prove ----------

def save_rival_proof(project, cards, leaders=()):
    """Remember which kinds of proof the rivals show, with examples from the strongest ones."""
    leaders, kinds = list(leaders), {}
    for card in sorted(cards, key=lambda card: leaders.index(card["name"]) if card["name"] in leaders else len(leaders)):
        for kind, text in card["proof"].items():
            kinds.setdefault(kind, []).append({"name": card["name"], "text": text})
    strong = [kind for kind, found in kinds.items() if len(found) > 1 or found[0]["name"] in leaders]
    result = {"of": len(cards), "strong": strong, "kinds": {kind: {"count": len(found), "examples": found[:3]} for kind, found in kinds.items()}}
    if result != get(project, "rival_proof"):
        put(project, "rival_proof", result)
    return result


def find_covered(board):
    """Kinds of proof that we have, or that somebody collects right now."""
    evidence = list_values(board, "evidence").values()
    have = {get_kind(item) for item in evidence if item["verified"] or item.get("attached") or is_running(item)}
    return have | {task["proof_kind"] for task in read_tasks(board).values() if task.get("proof_kind") and task["status"] == "open"}


def compare_proof(board):
    """For each kind of proof: how many rivals show it, and what we have."""
    rivals, evidence, covered = board.get("rival_proof") or {}, list_values(board, "evidence").values(), find_covered(board)
    rows = []
    for kind, meaning in KINDS.items():
        found = rivals.get("kinds", {}).get(kind, {"count": 0, "examples": []})
        proven = any(item["verified"] and get_kind(item) == kind for item in evidence)
        rows.append({"kind": kind, "meaning": meaning, "ours": "proven" if proven else "started" if kind in covered else "", **found, "of": rivals.get("of", 0)})
    return rows


# ---------- Asking for suggestions ----------

def find_new_kinds(board):
    """Kinds of proof that strong rivals show, and that we neither have nor thought about before."""
    old, covered = board.get("proof_plan"), find_covered(board)
    return [kind for kind in (board.get("rival_proof") or {}).get("strong", []) if old and kind not in covered and kind not in old["seen"]]


def make_plan_question(project, board, answer="Answer with only"):
    hours, missing = max(0, get_freeze_time(board["brief"]) - time.time()) / HOUR, find_new_kinds(board)
    brief, idea, rivals = board["brief"], board.get("idea") or {}, board.get("rival_proof") or {}
    total = sum(item["weight"] for item in brief["criteria"])
    claims = [f"- {kind}: {found['count']} of {rivals['of']}, such as: " + " | ".join(item["text"] for item in found["examples"]) for kind, found in rivals.get("kinds", {}).items()]
    return QUESTION.format(
        count=SUGGESTIONS, hours=hours, answer=answer, names="; ".join(f"{kind} ({meaning})" for kind, meaning in KINDS.items()),
        kinds=f"Strong rivals now show this, and we don't: {', '.join(missing)}. Suggest at least two proofs of each of these kinds." if missing else "Use at least 4 of the kinds.",
        criteria="; ".join(f"{item['name']} {100 * item['weight'] / total:.0f}% ({item.get('means', '')})" for item in brief["criteria"]),
        rules="; ".join(filter(None, [*brief["must"], brief.get("old_code"), brief.get("ai_use")]))[:1500], judges=describe_judges(board),
        idea=json.dumps({name: idea[name] for name in ("name", "one_line", "user", "main_path", "ai_role", "different", "evidence") if idea.get(name)}, ensure_ascii=False),
        planned="; ".join(f"{task['title']} ({one_line(task['done_when'], 120)})" for task in read_tasks(board).values() if task["kind"] == "evidence" and task["status"] == "open") or "nothing",
        lessons="; ".join((board.get("winners") or {}).get("lessons", []))[:1000] or "unknown", ours=describe_evidence(project)[:1500],
        rivals=mark_as_data("\n".join(claims) or "nothing yet"),
    )


def read_suggestions(text, criteria):
    """Keep only complete suggestions. A missing fact is never guessed."""
    suggestions = []
    for answer in read_json(text, "[") or []:
        try:
            listed = [answer["criteria"]] if isinstance(answer["criteria"], str) else answer["criteria"]
            helps = [item["name"] for item in criteria if any(name.lower().startswith(item["name"].lower()) for name in listed)][:2]
            suggestion = {
                "kind": answer["kind"], "claim": one_line(answer["claim"], 200), "how": one_line(answer["how"], 500), "doubt": one_line(answer.get("doubt", "")),
                "criteria": helps, "hours": max(0.1, float(answer["hours"])), "minutes": max(0, float(answer["minutes"])),
                "chance": min(100, max(0, float(answer["chance"]))), **{fact: answer[fact] is True for fact in ("outsider", "repeatable", "compared")},
            }
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if suggestion["kind"] in KINDS and helps and suggestion["claim"]:
            suggestions.append(suggestion)
    if not suggestions:
        raise ValueError("The agent suggested no usable proof. Please run it again.")
    return suggestions


# ---------- Python decides ----------

def get_value(proof, criteria, rivals):
    """From 0 to 100: the share of the points it helps, times how hard it is to doubt, times the chance to finish."""
    share = sum(item["weight"] for item in criteria if item["name"] in proof["criteria"]) / sum(item["weight"] for item in criteria)
    trust = 0.4 + 0.2 * ((proof["outsider"] or proof["kind"] in OUTSIDERS) + proof["repeatable"] + proof["compared"])
    # Judges miss what strong rivals show, and remember what nobody else shows.
    special = STANDS_OUT if proof["kind"] in rivals.get("strong", []) or proof["kind"] not in rivals.get("kinds", {}) else 1
    return round(min(100, 100 * share * trust * proof["chance"] / 100 * special), 1)


def needs_person(proof):
    return proof["kind"] in OUTSIDERS or proof["minutes"] >= 15


def choose_proof(suggestions, hours, minutes, covered, missing=()):
    """Return (the best ones that fit, the others with the reason why not). `missing` are the kinds that only rivals have."""
    fitting, others, kinds = [], [], set(covered)
    for proof in sorted(suggestions, key=lambda proof: proof["value"], reverse=True):
        if proof["kind"] in kinds:
            why_not = "we already have or collect this kind of proof"
        elif missing and proof["kind"] not in missing:
            why_not = "it doesn't answer what the rivals show now"
        elif proof["hours"] > hours:
            why_not = f"it needs {proof['hours']:.0f} hours, and only {hours:.0f} are left before the features freeze"
        elif proof["minutes"] > minutes:
            why_not = f"it needs {proof['minutes']:.0f} more minutes of your time, next to the others"
        else:
            fitting.append(proof)
            kinds.add(proof["kind"])
            minutes -= proof["minutes"]
            continue
        others.append({**proof, "why_not": why_not})
    chosen, rest = fitting[:MAX_CHOSEN], fitting[MAX_CHOSEN:]
    alone = next((proof for proof in rest if not needs_person(proof)), None)
    if chosen and alone and all(needs_person(proof) for proof in chosen):  # some proof must come even if nobody has time
        rest.append(chosen.pop())
        rest.remove(alone)
        chosen.append(alone)
    return chosen, [*others, *({**proof, "why_not": "the chosen ones help more"} for proof in rest)]


def explain(proof, criteria, rivals):
    total = sum(item["weight"] for item in criteria)
    helps = " and ".join(f"{item['name']} ({100 * item['weight'] / total:.0f}% of the points)" for item in criteria if item["name"] in proof["criteria"])
    count = rivals.get("kinds", {}).get(proof["kind"], {}).get("count", 0)
    shown = f"{count} of {rivals['of']} rivals show this kind of proof" if count else "no rival that we know shows this kind of proof"
    return f"Helps {helps}, and {shown}."


def make_proof_task(proof):
    minutes = f" About {proof['minutes']:.0f} minutes of your time." if needs_person(proof) else ""
    return {
        "title": f"Prove: {proof['claim']}", "done_when": f"The real result is recorded, good or bad.{minutes}", "kind": "evidence", "by_hand": needs_person(proof),
        "files": ["evidence/"], "notes": f"{proof['how']} A judge could doubt it: {proof['doubt']}", "proof_kind": proof["kind"], "hours": proof["hours"],
    }


def begin_plan(board):
    """The plan so far, which has now seen all that the rivals show."""
    old = board.get("proof_plan") or {"chosen": [], "others": []}
    return {**old, "time": time.time(), "seen": sorted({*(board.get("rival_proof") or {}).get("strong", []), *old.get("seen", [])})}


def is_settled(project):
    """Rivals show something new, but we have it already. Then nobody has to choose again."""
    board = read_board(project)
    if "proof_plan" not in board or not needs_proof_plan(board) or find_new_kinds(board):
        return False
    put(project, "proof_plan", begin_plan(board))
    return True


def ask_for_suggestions(project, board, agent):
    from allnighter.agent_model import ask_agent  # loads LangChain, so wait until we need it

    question, criteria = make_plan_question(project, board), board["brief"]["criteria"]
    try:
        return read_suggestions(ask_agent(agent, question, timeout=ANSWER_TIMEOUT, think=True, search=True, step="evidence"), criteria)
    except ValueError:  # agents sometimes write more than the JSON, so ask once more
        return read_suggestions(ask_agent(agent, question, timeout=ANSWER_TIMEOUT, think=True, search=True, step="evidence"), criteria)


@only_one_member("evidence")
def plan_proof(project, agent, text=""):
    """Choose the proof to collect, and add it to the tasks. Returns the saved plan.

    text: the suggestions that an agent wrote down after it looked at the project. Without them, one agent is asked for some.
    """
    board = read_board(project)
    if "idea" not in board:
        raise ValueError("Choose the idea first, because the proof depends on it.")
    if is_settled(project):
        return get(project, "proof_plan")
    brief, rivals = board["brief"], board.get("rival_proof") or {}
    covered, missing, plan = find_covered(board), find_new_kinds(board), begin_plan(board)
    hours = max(0, get_freeze_time(brief) - time.time()) / HOUR
    suggestions = read_suggestions(text, brief["criteria"]) if text else ask_for_suggestions(project, board, agent)
    for proof in suggestions:
        proof["value"] = get_value(proof, brief["criteria"], rivals)
    minutes = MINUTES_EACH * (1 if board.get("solo") else max(1, len(list_values(board, "person"))))
    chosen, others = choose_proof(suggestions, hours, minutes, covered, missing)
    for proof, task_id in zip(chosen, add_tasks(project, [make_proof_task(proof) for proof in chosen])):
        proof.update(why=explain(proof, brief["criteria"], rivals), task=task_id, by_hand=needs_person(proof))
    plan.update(chosen=[*plan["chosen"], *chosen], others=others)
    put(project, "proof_plan", plan)
    return plan


def describe_proof_plan(project):
    board = read_board(project)
    plan, tasks = board.get("proof_plan"), read_tasks(board)
    if plan is None:
        return "No proof was chosen yet. Run: allnighter evidence plan"
    lines = ["Proof to collect, the most useful first:"] if plan["chosen"] else ["No suggested proof fits the time that is left."]
    for proof in sorted(plan["chosen"], key=lambda proof: proof["value"], reverse=True):
        status = tasks.get(proof["task"], {}).get("status", "dropped")
        lines.append(f"- {proof['task']} ({'a person' if proof['by_hand'] else 'an agent'}, {proof['hours']:.1f} hours, {status}): {proof['claim']}\n  {proof['why']}\n  How: {proof['how']}")
    lines += [f"- not chosen: {proof['claim']}, because {proof['why_not']}" for proof in plan["others"]]
    return "\n".join(lines)
