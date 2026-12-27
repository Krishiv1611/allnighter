import subprocess

import pytest

from allnighter.code_version import get_code_version
from allnighter.proof import check_tests, is_test_command, result_is_clear

TEST_COMMANDS = ["pytest", "npm test"]


@pytest.fixture
def project(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "app.py").write_text("print('one')")
    return tmp_path


def test_run(passed, version, command="pytest"):
    return {"kind": "command", "text": command, "output": "result", "passed": passed, "code_version": version}


test_run.__test__ = False  # this is a helper, not a test


def test_same_code_has_the_same_version(project):
    assert get_code_version(project) == get_code_version(project)


def test_editing_a_file_changes_the_version(project):
    before = get_code_version(project)
    (project / "app.py").write_text("print('two')")
    assert get_code_version(project) != before


def test_windows_and_mac_line_endings_give_the_same_version(project):
    # Git can store the same code with different line endings on each computer.
    (project / "app.py").write_bytes(b"one\ntwo\n")
    mac = get_code_version(project)
    (project / "app.py").write_bytes(b"one\r\ntwo\r\n")
    assert get_code_version(project) == mac


def test_adding_and_deleting_files_changes_the_version(project):
    before = get_code_version(project)
    (project / "new.py").write_text("")
    after_adding = get_code_version(project)
    (project / "app.py").unlink()

    assert len({before, after_adding, get_code_version(project)}) == 3


def test_cache_and_allnighter_files_do_not_change_the_version(project):
    before = get_code_version(project)
    for folder in ["__pycache__", ".allnighter", ".claude"]:
        (project / folder).mkdir()
        (project / folder / "file.txt").write_text("changed")
    assert get_code_version(project) == before


def test_version_works_without_git(tmp_path):
    (tmp_path / "app.py").write_text("one")
    before = get_code_version(tmp_path)
    (tmp_path / "app.py").write_text("two")
    assert get_code_version(tmp_path) != before


@pytest.mark.parametrize(
    "command, expected",
    [
        ("pytest", True),
        ("pytest tests/test_app.py -v", True),
        ("cd app && pytest", True),
        ("npm test -- login", True),
        ("echo pytest", False),
        ("pytester", False),
        ("git commit -m 'run pytest'", False),
    ],
)
def test_recognises_test_commands(command, expected):
    assert is_test_command(command, TEST_COMMANDS) is expected


@pytest.mark.parametrize(
    "command, expected",
    [
        ("pytest", True),
        ("cd app && pytest", True),
        ("pytest | tail -5", False),
        ("pytest || true", False),
        ("pytest; echo finished", False),
        ("pytest; npm test", False),       # the first test's result is lost
        ("cat app.py; pytest", True),      # the test comes last, so the result is its own
        ("cat app.py | head; pytest", True),
        ("cat app.py; pytest | tail", False),
        ("cat app.py\npytest", True),
        ("pytest;", True),
        ("pytest &", False),
        ("pytest\necho finished", False),
        ("pytest 2>&1", True),
        ('pytest -k "login; logout"', True),
    ],
)
def test_knows_when_the_result_could_be_hidden(command, expected):
    assert result_is_clear(command, TEST_COMMANDS) is expected


@pytest.mark.parametrize(
    "passed, version, status",
    [
        (True, "now", "Proven"),
        (True, "older", "Outdated"),
        (True, "", "Unknown"),
        (False, "now", "Failed"),
        (False, "older", "Failed"),
        (None, "now", "Unknown"),
    ],
)
def test_status_of_a_test(passed, version, status):
    results = check_tests([test_run(passed, version)], TEST_COMMANDS, "now")
    assert results[0]["status"] == status


def test_a_piped_test_is_never_proven():
    events = [test_run(True, "now", command="pytest | tail")]
    assert check_tests(events, TEST_COMMANDS, "now")[0]["status"] == "Unknown"


@pytest.mark.parametrize("command", [
    "uv run pytest", "poetry run pytest -q", "pipenv run pytest", "CI=1 DEBUG=0 uv run pytest",
    ".venv/Scripts/pytest", ".venv\\Scripts\\pytest.exe -v", '"C:/my env/bin/pytest" tests',
    ".venv/Scripts/python -m pytest", "python3 -m pytest", "py -m pytest", "python3.12 -m pytest",
    "python -B -m pytest", "python -X dev -m pytest", "cd app && pytest", "pytest --cov=app", "npm run test", "npm run test -- login", "pytest 2>&1",
])
def test_common_ways_to_run_tests_are_proof(command):
    known = ["pytest", "python -m pytest", "npm test"]
    assert check_tests([test_run(True, "now", command=command)], known, "now")[0]["status"] == "Proven"


@pytest.mark.parametrize("option", ["--version", "-V", "--help", "-h", "--collect-only", "--co", "--fixtures", "--markers"])
def test_showing_information_is_not_a_test(option):
    assert check_tests([test_run(True, "now", command=f"pytest {option}")], TEST_COMMANDS, "now") == []


@pytest.mark.parametrize("command", [
    "pytest --collectonly", "pytest --coll", "pytest --setup-plan", "cargo test --no-run", "go test -list .", "npm test -- --listTests",
])
def test_commands_that_only_prepare_or_list_tests_are_not_proof(command):
    known = ["pytest", "cargo test", "go test", "npm test"]
    assert check_tests([test_run(True, "now", command=command)], known, "now") == []


@pytest.mark.parametrize("command", [
    "pytest && echo x", "pytest && python change_code.py", "pytest | tail", "pytest || true",
    "pytest &", "pytest; pytest --version", "true || pytest", "cat x | pytest",
])
def test_a_test_that_is_not_last_is_never_proven(command):
    assert check_tests([test_run(True, "now", command=command)], TEST_COMMANDS, "now")[0]["status"] == "Unknown"


@pytest.mark.parametrize("output", ["Ran 0 tests in 0.000s\n\nOK", "collected 0 items", "no tests ran in 0.01s"])
def test_running_zero_tests_proves_nothing(output):
    event = {**test_run(True, "now"), "output": output}
    assert check_tests([event], TEST_COMMANDS, "now")[0]["status"] == "Unknown"


def test_only_the_newest_run_of_a_command_counts():
    events = [test_run(True, "now"), test_run(False, "now")]
    results = check_tests(events, TEST_COMMANDS, "now")
    assert [result["status"] for result in results] == ["Failed"]


def test_the_newest_test_run_comes_last():
    events = [
        test_run(False, "now", command="pytest"),
        test_run(True, "now", command="npm test"),
        test_run(True, "now", command="pytest"),
    ]
    results = check_tests(events, TEST_COMMANDS, "now")
    assert [result["command"] for result in results] == ["npm test", "pytest"]


def test_other_commands_are_not_proof():
    assert check_tests([test_run(True, "now", command="ls")], TEST_COMMANDS, "now") == []
