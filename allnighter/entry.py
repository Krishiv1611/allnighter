"""What the hackathon's rules ask for, one by one: who can answer each of them, and what is settled.

An agent answers what the project shows. Only a person, or a link that Python opened, settles a rule.
"""
import hashlib
import re
import time

from allnighter.board import get, put, read_board
from allnighter.final_check import find_links
from allnighter.hackathon import NO_ANSWER

# Which kind of rule it is. The first one that fits counts, and everything else is about the product.
# shortcut: the rule's own words decide, because a board holds only texts. A person can settle every rule, so a wrong guess costs a click. Let the step "read" sort them if it guesses wrong often.
KINDS = {
    "handing": r"^(submit|hand in|upload|send)\b.*\b(form|page|before|by|until|deadline)\b|\blate (entries|submissions)\b",
    "forbids": r"^(no|not|nothing|never|do not|don't|avoid)\s|\b(must|may) not\b|\bnot (allowed|for)\b|\b(prohibited|forbidden)\b",
    "person": r"\b(members?|register(ed)?|registration|eligib\w+|residents?|age|years old|adults?|students?|employees?|representative|consents?|approval|per (person|team)|teams? (of|has|size|must|may|can))\b",
    "video": r"\bvideo\b",
}


def make_id(rule):
    return hashlib.sha1(rule.encode()).hexdigest()[:8]


def sort_rule(rule):
    return next((kind for kind, words in KINDS.items() if re.search(words, rule, re.IGNORECASE)), "product")


def describe_answers(board, version):
    """How we met each rule. A tick needs a person, or a link that Python opened on this very code."""
    submission, final = board.get("submission") or {}, board.get("final") or {}
    if final.get("code_version") != version:
        final = {}
    answers = []
    for rule in (board.get("brief") or {}).get("must", []):
        saved, answer = board.get(f"rule/{make_id(rule)}") or {}, str(submission.get("must", {}).get(rule) or "")
        if saved.get("answer") and (not answer or saved["answered"] > submission.get("time", 0)):
            answer = saved["answer"]
        links = find_links(answer)
        if saved.get("needless"):
            state = "needless"
        elif any(problem.startswith(f"{link} ") for link in links for problem in final.get("problems", [])):
            state = "broken"
        elif saved.get("settled_by") and saved["seen"] in ("", answer):  # another answer needs another look, but not a fact about the team itself
            state = "confirmed"
        elif links and all(link in final.get("opened", []) for link in links):
            state = "opened"
        else:
            state = "said" if answer else "missing"
        answers.append({
            "id": make_id(rule), "name": rule, "kind": sort_rule(rule), "answer": answer, "state": state,
            "by": saved.get("settled_by", ""), "why": saved.get("needless", ""),
        })
    return answers


def find_rules(board, ids):
    rules = {make_id(rule): rule for rule in (board.get("brief") or {}).get("must", [])}
    if not isinstance(ids, list) or not ids or not all(isinstance(one, str) and one in rules for one in ids):
        raise ValueError("The organisers' rules are different by now. Look at the list again.")
    return {one: rules[one] for one in ids}


def settle_rules(project, ids, person, why="", undo=False):
    """A person says that these are true for us, or why one of them doesn't count for us."""
    board = read_board(project)
    seen = {answer["id"]: answer["answer"] for answer in describe_answers(board, "")}
    for one, rule in find_rules(board, ids).items():
        settled = {"settled_by": "", "seen": "", "needless": ""} if undo else {"settled_by": person, "seen": seen[one], "needless": why}
        put(project, f"rule/{one}", {**(board.get(f"rule/{one}") or {}), "rule": rule, "time": time.time(), **settled})


def answer_rule(project, rule_id, answer):
    """An agent's answer to one rule. The whole entry comes later, with the step "submit"."""
    board, answer = read_board(project), answer.strip()
    [rule] = find_rules(board, [rule_id]).values()
    if NO_ANSWER.fullmatch(answer) or len(answer) > 500:
        raise ValueError("Answer with a link that starts with https://, a file, or one or two true sentences. At most 500 characters.")
    put(project, f"rule/{rule_id}", {**(board.get(f"rule/{rule_id}") or {}), "rule": rule, "answer": answer, "answered": time.time(), "time": time.time()})


def list_unanswered(project):
    """What an agent can answer now, as text for it."""
    if not get(project, "brief"):
        raise ValueError("Nobody has read the hackathon's rules yet.")
    rules = [answer for answer in describe_answers(read_board(project), "") if answer["kind"] == "product" and answer["state"] == "missing"]
    if not rules:
        return "Every rule about the product has an answer."
    return "\n".join([
        "These rules have no answer yet. For each one that the project meets by now, look at its code and its live link, and save one true answer: "
        'allnighter answer <ID> "a link with https://, a file, or one or two sentences that a judge can check"',
        "Leave out what isn't true yet, and tell the user what is missing for it. Never promise something.", "",
        *(f"{rule['id']}  {rule['name']}" for rule in rules),
    ])


def list_settled(board):
    """For whoever writes the entry: what is answered already, and what a person confirmed."""
    known = {}
    for answer in describe_answers(board, ""):
        if answer["state"] == "needless":
            known[answer["name"]] = f"It doesn't count for us, says {answer['by']}: {answer['why']}"
        elif answer["state"] == "confirmed":
            known[answer["name"]] = answer["answer"] or f"Yes. {answer['by']} confirmed it"
        elif answer["answer"]:
            known[answer["name"]] = answer["answer"]
    return known
