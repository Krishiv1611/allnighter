"""Decide what was really proven by a test, and what wasn't."""
import re


def is_test_command(command, test_commands):
    """True if one part of the command starts with a known test command."""
    for part in re.split(r"&&|\|\||[|;\n]", command):
        for test_command in test_commands:
            if part.strip() == test_command or part.strip().startswith(test_command + " "):
                return True
    return False


def result_is_clear(command):
    """False if the command could hide a failed test.

    Example: "pytest | tail" reports whether tail worked, not whether pytest did.
    """
    without_quotes = re.sub(r"'[^']*'|\"[^\"]*\"", "", command.strip())
    without_redirects = re.sub(r"\d?>&\d", "", without_quotes)
    without_and = without_redirects.replace("&&", "")  # "a && b" stops if a fails
    return not re.search(r"[|;&\n]", without_and)


def get_status(event, current_version):
    if event["passed"] is None or not result_is_clear(event["text"]):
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
            newest_runs[event["text"]] = event  # a later run replaces an earlier one

    return [
        {
            "command": command,
            "status": get_status(event, current_version),
            "output": event["output"],
        }
        for command, event in newest_runs.items()
    ]
