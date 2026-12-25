import pytest

from durations import parse_minutes
from test_faults import assert_fault
from test_plan import assert_plan


@pytest.mark.parametrize(
    "word, minutes",
    [
        ("450", 450), ("450m", 450), ("7h", 420), ("7h30m", 450),
        ("0", 0), ("0m", 0), ("0h", 0), ("0h0m", 0),
        ("00007", 7), ("00007m", 7), ("00001h", 60), ("00001h00059m", 119),
        ("90m", 90), ("0h59m", 59), ("99999h", 5999940),
    ],
)
def test_parse_minutes(word, minutes):
    assert parse_minutes(word) == minutes


@pytest.mark.parametrize(
    "word",
    [
        "", "h", "m", "7h30", "1.5h", "30m7h", "7h60m", "0h90m", "7H", "7M",
        "7h30M", "7s", "1d", "7hm", "h30m", "7mm", "7hh", "1h2h", "1m2m",
        "1h2m3", "-1h", "+1m", "1_0m", "٣h", "7h ", " 7h", "7h\n",
        "000007", "000007m", "000001h", "1h000001m", "100000h",
    ],
)
def test_parse_no_minutes(word):
    assert parse_minutes(word) is None


def test_plan_shows_whole_minutes():
    assert_plan("build 1h30m\npaint 45m build\n",
                "0 90 build\n90 135 paint\n")


@pytest.mark.parametrize("length", ["99999", "99999m", "1666h39m"])
def test_longest_length(length):
    assert_plan(f"a {length}", "0 99999 a\n")


@pytest.mark.parametrize(
    "length",
    ["0m", "0h", "0h0m", "1667h", "1666h40m", "7h30", "1.5h", "30m7h",
     "7h60m", "000007", "0" * 5000 + "7"],
)
def test_bad_length(length):
    assert_fault(f"a {length}", f"line 1: bad length {length}")
