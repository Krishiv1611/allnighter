"""How careful the team's agents are with tokens. One choice for the whole team, because all laptops follow one plan.

Most tokens don't go into building. They go into testing again, comparing again and improving again. So this file
holds how often that happens, and hackathon.py, testing.py and judge.py ask it.
The hook reads the board, so this file needs only Python's standard library.
"""
DEFAULT = "balanced"
PACES = {
    "saver": {
        "name": "Save tokens", "text": "One round of tests, a smaller model for building, and it stops improving as soon as a round brings nothing.",
        "rounds": 1,  # of testing, at most
        "repeats_all": False,  # in a later round: all three testers, or only those that found something serious
        "after_new_work": (),  # who tests again after something new was built. The check without AI always runs
        "wishes": 0,  # that a tester may add to the plan. Each one is new code, and new code is tested again
        "repairs": 4,  # small ones that share one session, because each session reads the project again before it begins
        "new_rivals": 8, "judges": 1,  # in each comparison after the first one
        "plateau": 1,  # comparisons without a better score, before it stops improving
        "idle": 2,  # the same on the way to first place
    },
    "balanced": {
        "name": "Balanced", "text": "Tests again only what had serious bugs, repairs small bugs together, and stops improving after two rounds without a gain.",
        "rounds": 2, "repeats_all": False, "after_new_work": ("user",), "wishes": 1, "repairs": 3, "new_rivals": 15, "judges": 2, "plateau": 2, "idle": 4,
    },
    "thorough": {
        "name": "Thorough", "text": "Three testers look at everything again after each change, for up to three rounds. This can use several times as many tokens.",
        "rounds": 3, "repeats_all": True, "after_new_work": ("user", "attacker", "code"), "wishes": 2, "repairs": 1, "new_rivals": 30, "judges": 9, "plateau": 3, "idle": 6,
    },
}


def name_pace(board):
    return board["pace"] if board.get("pace") in PACES else DEFAULT


def get_pace(board):
    return PACES[name_pace(board)]


def check_pace(name):
    if name not in PACES:
        raise ValueError(f"Choose one of these: {', '.join(PACES)}")
    return name


def describe_paces(board):
    """For the page."""
    return {"chosen": name_pace(board), "choices": [{"id": pace, "name": details["name"], "text": details["text"]} for pace, details in PACES.items()]}
