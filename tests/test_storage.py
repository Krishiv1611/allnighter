import subprocess
import sys
from pathlib import Path

import pytest

from allnighter.secrets_filter import hide_secrets
from allnighter.storage import read_events, save_event


def make_event(**changes):
    event = {
        "agent": "claude",
        "session_id": "s1",
        "kind": "command",
        "text": "pytest",
        "output": "",
        "passed": None,
        "code_version": "",
    }
    event.update(changes)
    return event


def test_events_come_back_in_order(tmp_path):
    save_event(tmp_path, make_event(text="first"))
    save_event(tmp_path, make_event(text="second"))

    assert [event["text"] for event in read_events(tmp_path)] == ["first", "second"]


@pytest.mark.parametrize("passed", [True, False, None])
def test_passed_keeps_its_exact_value(tmp_path, passed):
    save_event(tmp_path, make_event(passed=passed))

    assert read_events(tmp_path)[0]["passed"] is passed


def test_reading_an_unused_project_gives_no_events(tmp_path):
    assert read_events(tmp_path) == []


def test_only_the_end_of_long_output_is_kept(tmp_path):
    save_event(tmp_path, make_event(output="start" + "x" * 5000 + "the real error"))

    output = read_events(tmp_path)[0]["output"]
    assert len(output) == 2000
    assert output.endswith("the real error")


def test_secrets_are_hidden_before_saving(tmp_path):
    save_event(tmp_path, make_event(text="API_KEY=abc123secret npm test", output="password: hunter2"))

    event = read_events(tmp_path)[0]
    assert "abc123secret" not in event["text"]
    assert "npm test" in event["text"]
    assert "hunter2" not in event["output"]


@pytest.mark.parametrize(
    "secret",
    [
        "sk-proj-abcdefghijklmnop1234567890",
        "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
        "AKIAIOSFODNN7EXAMPLE",
        "Bearer abcdefghijklmnopqrstuvwxyz",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.dBjftJeZ4CVPmB92K27u",  # JWT
        "AIza" + "SyA1234567890abcdefghijklmnopqrstuv",  # Google
        "xoxb-" + "123456789012-abcdefghijkl",  # Slack
        "sk_" + "live_abcdefghijklmnop1234",  # Stripe
        "github_" + "pat_A1b2C3d4E5f6G7h8I9j0K1",
        "gsk_" + "a1B2c3D4e5F6g7H8i9J0k1L2",  # Groq
        "hf_" + "aBcDeFgHiJkLmNoPqRsTuVwXyZ",  # Hugging Face
        "sb_" + "secret_aBcDeFgHiJkLmNoPqRsTuVwXyZ",  # Supabase, which `allnighter new` uses
        "AQ." + "Ab8RN6aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789",  # Google, since 2025
        "xai-" + "aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789aBcDeF",
        "glpat-" + "aBcDeFgHiJkLmNoPqRsT",  # GitLab
    ],
)
def test_known_key_formats_are_hidden(secret):
    assert hide_secrets(f"using {secret} now") == "using [hidden] now"


@pytest.mark.parametrize("text, secret", [
    ("postgres://aman:hunter2@db.example.com/shop", "hunter2"),
    ("DATABASE_URL=mysql://db/shop?key=hunter2", "hunter2"),
    ("export GITHUB_TOKEN=hunter2", "hunter2"),
    ("TOKEN=hunter2 npm test", "hunter2"),
    ("DB_PASS=hunter2", "hunter2"),
    ("SUPABASE_SERVICE_ROLE_KEY=hunter2", "hunter2"),
    ("NEXT_PUBLIC_FIREBASE_KEY='hunter2'", "hunter2"),
    ("-----BEGIN RSA PRIVATE KEY-----\nhunter2\nhunter2\n-----END RSA PRIVATE KEY-----", "hunter2"),
])
def test_secrets_in_addresses_and_settings_are_hidden(text, secret):
    assert secret not in hide_secrets(text)


@pytest.mark.parametrize("name", ["task-management-dashboard", "risk-assessment-dashboard", "task-list-item-checkbox"])
def test_ordinary_names_are_not_keys(name):
    assert hide_secrets(name) == name


def test_records_created_at_the_same_moment_all_get_their_own_number(tmp_path):
    code = "import sys; sys.path.insert(0, sys.argv[2]); from tests.helpers import record; record(sys.argv[1], 'prompt', 'x')"
    here = str(Path(__file__).parent.parent)
    programs = [subprocess.Popen([sys.executable, "-c", code, str(tmp_path), here]) for _ in range(6)]
    assert [program.wait() for program in programs] == [0] * 6
    ids = [event["id"] for event in read_events(tmp_path)]
    assert len(ids) == 6 and ids[0] > 1000 and ids == list(range(ids[0], ids[0] + 6))


def test_code_about_tokens_is_not_changed():
    for code in ["token = token.upper()", "for key in keys:", "monkey=banana", "assert KEYS == 3"]:
        assert hide_secrets(code) == code


def test_normal_text_is_not_changed():
    text = "The token expires after 15 minutes. Run pytest tests/test_token.py"
    assert hide_secrets(text) == text
