"""The people who decide.

The rules say what judges must score. But people fill that in after a long row of entries, and talk about them from memory.
So an idea has to be strong in both: in the criteria, and in what a person remembers and repeats. The step "research" finds out
who judges and how, and every later step that shapes what they see reads it here.
"""
HUMAN_SHARE = 0.3  # shortcut: a guess, because no study says how much it decides. Change it when we have seen real results of several hackathons
HOW_PEOPLE_JUDGE = (
    "They see one entry after another, with a few minutes for each. They compare it with the ones they just saw, not with an ideal, and later they talk about it from memory. "
    "What stays: one plain sentence that they can repeat, one named user, and one moment that they saw working. An honest limit helps too. "
    "What costs points: background before the product appears, a platform with many parts, a claim without anything to see, and silence about what was built in this hackathon."
)


def describe_judges(board):
    """For every agent that shapes what judges see."""
    judges, brief = (board.get("winners") or {}).get("judges") or {}, board.get("brief") or {}
    lines = ["THE PEOPLE WHO JUDGE. The criteria are half of it. " + HOW_PEOPLE_JUDGE, f"How it goes here: {judges.get('how') or brief.get('judging') or 'unknown'}"]
    lines += [f"- {person['who']}{', ' + person['work'] if person.get('work') else ''}: cares about {person['cares']}" for person in judges.get("people", [])[:8]]
    lines += ["What they notice: " + "; ".join(judges["notice"][:5])] if judges.get("notice") else []
    lines.append("Show them what is true in the way that they understand best. Never flatter them, and never claim something to please them.")
    return "\n".join(lines)
