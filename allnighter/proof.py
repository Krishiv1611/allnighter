"""Decide what was really proven by a test, and what wasn't.

A false "Proven" is worse than a missed one: a missed one costs a rerun, but a
false one makes the next agent trust broken code. So when in doubt: Unknown.
"""
import re

# These only show information or prepare something. They don't run any tests.
INFORMATION_OPTIONS = {
    "--version", "-V", "--help", "-h",
    "--collect-only", "--collectonly", "--co", "--fixtures", "--fixtures-per-test", "--markers",  # pytest
    "--setup-plan", "--setup-only", "--cache-show",  # pytest
    "--no-run", "--list", "-list", "--listTests",  # cargo, go and jest
}
NO_TESTS_RAN = ("ran 0 tests", "no tests ran", "collected 0 items", "no tests found", "no test files found")


def simplify(command):
    """Write the same test command in one standard way.

    "CI=1 uv run pytest" and ".venv/Scripts/pytest.exe" both become "pytest".
    """
    command = command.strip()
    command = re.sub(r"^(?:\w+=\S*\s+)+", "", command)  # settings such as CI=1
    command = re.sub(r"^(?:uv|poetry|pipenv)\s+run\s+", "", command)

    program = re.match(r"\"[^\"]+\"|'[^']+'|\S+", command)
    if program is None:
        return ""
    rest = command[program.end():]
    name = re.split(r"[\\/]", program.group().strip("\"'"))[-1].lower().removesuffix(".exe")
    if re.fullmatch(r"python[\d.]*|py", name):
        # Options such as -B or "-X dev" don't change which tests run.
        command = "python" + re.sub(r"^(?:\s+-(?:[A-Zbdisuv]+|[XW]\s+\S+))+(?=\s+-m\b)", "", rest)
    elif name == "pytest":
        command = "pytest" + rest
    # "pnpm --filter web test" and "npx vitest run" are the same tests in another folder or through a helper.
    command = re.sub(r"^(npm|pnpm|yarn|bun)((?:\s+(?:--prefix|--filter|--dir|--cwd|-C|-F)[ =]\S+)+)", r"\1", command)
    command = re.sub(r"^(?:npx|bunx|yarn|pnpm(?: exec| dlx)?)\s+(?=(?:vitest|jest|playwright)\b)", "", command)
    return re.sub(r"^(npm|pnpm|yarn) run test(?=\s|$)", r"\1 test", command)


def is_test(part, test_commands):
    """True if this one command runs tests."""
    part = simplify(part)
    words = part.split()
    if INFORMATION_OPTIONS.intersection(words) or any(word.startswith("--coll") for word in words):
        return False
    known = [simplify(test_command) for test_command in test_commands]
    return any(part == test or part.startswith(test + " ") for test in known)


def split_command(command):
    """Split "cd app && pytest" into ["cd app ", "&&", " pytest"]."""
    # Symbols inside quotes, as in: pytest -k "a; b", don't separate commands.
    command = re.sub(r"\"[^\"]*\"|'[^']*'", lambda quoted: re.sub(r"[|;&\n]", " ", quoted.group()), command)
    command = re.sub(r"\d?>&\d", "", command)  # "2>&1" only moves error messages
    return re.split(r"(&&|\|\||[|;&\n])", command.strip(" ;\n"))


def is_test_command(command, test_commands):
    """True if any part of the command runs tests."""
    return any(is_test(part, test_commands) for part in split_command(command)[::2])


def result_is_clear(command, test_commands):
    """True if the command's result really is the result of its test.

    The terminal reports only the last part. "pytest | tail" and "pytest && other"
    could hide a failure, or change the code after the test. "cd app && pytest" is fine.
    """
    pieces = split_command(command)
    commands, symbols = pieces[::2], pieces[1::2]
    test_is_last = is_test(commands[-1], test_commands)
    tested_earlier = any(is_test(part, test_commands) for part in commands[:-1])
    symbol_before_test = symbols[-1] if symbols else ";"
    return test_is_last and not tested_earlier and symbol_before_test in ("&&", ";", "\n")


def get_status(event, test_commands, current_version):
    if event["passed"] is None or not result_is_clear(event["text"], test_commands):
        return "Unknown"
    if any(words in event["output"].lower() for words in NO_TESTS_RAN):
        return "Unknown"
    if not event["passed"]:
        return "Failed"
    if not event["code_version"]:
        return "Unknown"
    if event["code_version"] == current_version:
        return "Proven"
    return "Outdated"


def check_tests(events, test_commands, current_version):
    """Return the status of the newest run of each test command."""
    newest_runs = {}
    for event in events:
        if event["kind"] == "command" and is_test_command(event["text"], test_commands):
            newest_runs.pop(event["text"], None)  # a later run replaces an earlier one
            newest_runs[event["text"]] = event  # and moves to the end

    return [
        {
            "command": command,
            "status": get_status(event, test_commands, current_version),
            "output": event["output"],
        }
        for command, event in newest_runs.items()
    ]
