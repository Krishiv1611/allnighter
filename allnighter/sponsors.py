"""Sponsors: whose tools judges want to see, and what they give us for it.

Where the use of a tool brings points, it has to carry the product. So Python refuses
an idea without it, a plan that forgets it, and warns when no code uses it.
The hook reads this file through hackathon.py, so it needs only Python's standard library.
"""
import re

COUNTS = {  # how much the use of a tool brings, the strongest first
    "must": "we are disqualified without it", "criterion": "judges score its use", "prize": "it has a prize of its own", "no": "its use brings no points",
}
SMALL_WORDS = ("a", "an", "and", "any", "the", "of", "or", "for", "to", "in", "on", "with", "use", "ai", "api", "sdk")


def mentions(text, name, share=0.5):
    """Does a text name this tool or criterion? At least this share of its words must be there.

    It compares only the start of each word, so that "innovative" counts for "Innovation".
    """
    words = [word for word in re.findall(r"[^\W\d_]{2,}", re.sub(r"\(.*?\)", "", name.lower())) if word not in SMALL_WORDS]
    text = text.lower()
    found = sum(bool(re.search(rf"(?<![^\W\d_]){re.escape(word[:5])}", text)) for word in words)
    return not words or found and found >= share * len(words)


def check_sponsors(brief):
    """Check what the agent read about the sponsors. Returns the brief, with the names of all tools."""
    sponsors, criteria = brief.get("sponsors") or [], {item["name"].lower(): item["name"] for item in brief["criteria"]}
    if not isinstance(sponsors, list) or not all(isinstance(item, dict) and item.get("tool") for item in sponsors):
        raise ValueError('"sponsors" must be a list like this: [{"tool": "Gemini API", "counts": "criterion", "why": "the criterion\'s name", "credits": "25 dollars each"}]')
    for item in sponsors:
        if item.get("counts") not in COUNTS:
            raise ValueError(f"{item['tool']}: \"counts\" is one of {', '.join(COUNTS)}.")
        if item["counts"] == "criterion" and str(item.get("why", "")).lower() not in criteria:
            raise ValueError(f"{item['tool']}: for a criterion, \"why\" is its name: {', '.join(criteria.values())}.")
    if not sponsors:
        return brief
    return {**brief, "sponsors": sponsors, "sponsor_tools": [item["tool"] for item in sponsors]}


def get_share(brief, item):
    """The share of all points, if the use of this tool is a criterion."""
    weights = {criterion["name"].lower(): criterion["weight"] for criterion in brief["criteria"]}
    return weights.get(str(item.get("why", "")).lower(), 0) / sum(weights.values()) if item["counts"] == "criterion" else 0


def list_focus(brief):
    """The sponsors whose tool brings us something, the most important first."""
    order = list(COUNTS)
    return sorted((item for item in brief.get("sponsors", []) if item["counts"] != "no"), key=lambda item: (order.index(item["counts"]), -get_share(brief, item)))


def list_needed(brief):
    """(tools that every idea must use, tools of which it needs at least one)"""
    focus = list_focus(brief)
    return [item["tool"] for item in focus if item["counts"] == "must"], [item["tool"] for item in focus if item["counts"] == "criterion"]


def check_idea_use(idea, brief):
    """An idea without the tools that judges score starts with a disadvantage that no good work makes up for."""
    uses = idea.get("sponsors") or {}
    if not isinstance(uses, dict):
        raise ValueError('"sponsors" of an idea says what each tool does in the main path: {"Gemini API": "reads the photo of the menu"}')
    every, one_of = list_needed(brief)
    missing = [tool for tool in every if not uses.get(tool)] + ([" or ".join(one_of)] if one_of and not any(uses.get(tool) for tool in one_of) else [])
    if missing:
        raise ValueError(f"{idea['name']}: judges look at the use of {', '.join(missing)}. Say in \"sponsors\" what it does in the main path, or replace the idea.")


def list_used(idea, brief):
    """The scored tools that this idea promised to use."""
    every, one_of = list_needed(brief)
    return [tool for tool in every + one_of if (idea.get("sponsors") or {}).get(tool)]


def check_first_task(tasks, idea, brief):
    first = " ".join(str(task) for task in tasks if isinstance(task, dict) and task.get("first"))
    missing = [tool for tool in list_used(idea, brief) if not mentions(first, tool)]
    if missing:
        raise ValueError(f"Judges look at the use of {', '.join(missing)}, so it belongs into the main path. Say in the first task what it does there.")


def find_unused(idea, brief, texts):
    """The scored tools that appear in none of these texts, which are the project's code."""
    everything = "\n".join(texts)
    return [tool for tool in list_used(idea, brief) if not mentions(everything, tool)]


def describe_sponsor(brief, item):
    reason = f"{COUNTS[item['counts']]}{f' ({share:.0%} of all points)' if (share := get_share(brief, item)) else ''}"
    return ". ".join(filter(None, [f"{item['tool']}: {reason}", item["counts"] == "prize" and item.get("why"), item.get("credits") and f"Credits: {item['credits']}"]))


def describe_sponsors(brief):
    """For an agent that finds, plans or builds the idea."""
    if not brief.get("sponsors"):  # a brief from version 0.2.0 knows only their names
        return f"Sponsors' tools: {', '.join(map(str, brief['sponsor_tools']))}" if brief.get("sponsor_tools") else ""
    focus = list_focus(brief)
    lines = ["Sponsors:", *(f"- {describe_sponsor(brief, item)}" for item in focus + [item for item in brief["sponsors"] if item["counts"] == "no"])]
    if focus:
        lines.append(
            "Where their use counts, build around it: the main path must be impossible, or clearly worse, without the tool. "
            "Use what only this tool can do. A call at the edge, such as a summary that nobody asked for, convinces no judge.")
    return "\n".join(lines)
