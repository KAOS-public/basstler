import pytest

from running import assert_fault, assert_output, run_command
from times import parse_time


@pytest.mark.parametrize(
    "word, minutes",
    [
        ("450", 450), ("450m", 450), ("7h", 420), ("7h30m", 450),
        ("0", 0), ("0m", 0), ("0h", 0), ("0h0m", 0),
        ("90m", 90), ("1h59m", 119), ("1h05m", 65), ("0h00059m", 59),
        ("00450", 450), ("99999h", 5999940),
    ],
)
def test_allowed_forms(word, minutes):
    assert parse_time(word) == minutes


@pytest.mark.parametrize(
    "word",
    [
        "", "h", "m", "7h30", "1.5h", "30m7h", "1h60m", "0h90m", "7H", "450M",
        "7h30M", "000450", "000001h", "1h000001m", "000001m", "-1h", "+1m",
        "1h 30m", "1h\n", "7hm", "h30m", "7h30m1", "7m30m", "1h1h", "7s",
        "\u0661h",
    ],
)
def test_other_words_are_refused(word):
    assert parse_time(word) is None


def test_lengths_in_all_forms_are_planned_in_minutes():
    result = run_command("build 1h30m\npaint 45m build", ["plan"])
    assert_output(result, ["0 90 build", "90 135 paint"])


@pytest.mark.parametrize("word", ["99999", "99999m", "1666h39m"])
def test_longest_length(word):
    assert_output(run_command(f"a {word}", ["plan"]), ["0 99999 a"])


@pytest.mark.parametrize(
    "word",
    ["1667h", "1666h40m", "100000m", "0h0m", "0m", "0h", "7h30", "1.5h",
     "30m7h", "1h60m", "7H"],
)
def test_bad_length(word):
    result = run_command(f"a {word}", ["plan"])
    assert_fault(result, 1, f"line 1: bad length {word}".encode())
