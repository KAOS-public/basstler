"""Lengths written in minutes, or in hours and minutes."""

import pytest

from test_faults import assert_fault
from test_plan import assert_plan, run


def test_the_example_of_the_requirement():
    assert_plan("build 1h30m\npaint 45m build\n", "0 90 build", "90 135 paint")


@pytest.mark.parametrize(
    "word, minutes",
    [
        ("450", 450),
        ("450m", 450),
        ("7h", 420),
        ("7h30m", 450),
        ("0h1m", 1),
        ("1h0m", 60),
        ("1h59m", 119),
        ("00001h00059m", 119),
        ("00001m", 1),
        # The limits apply to the total.
        ("99999m", 99999),
        ("1666h", 99960),
        ("1666h39m", 99999),
    ],
)
def test_forms_of_a_length(word, minutes):
    assert_plan(f"a {word}\n", f"0 {minutes} a")


@pytest.mark.parametrize(
    "word",
    [
        # Totals outside the limits.
        "0m",
        "0h",
        "0h0m",
        "100000m",
        "1666h40m",
        "1667h",
        "99999h59m",
        # Too many digits, even if the total would do.
        "000001m",
        "000001h",
        "1h000001m",
        # Too many minutes beside hours.
        "1h60m",
        "0h90m",
        # Anything else in the word.
        "h",
        "m",
        "h30m",
        "7h30",
        "7hm",
        "1.5h",
        "30m7h",
        "1h2h",
        "1m2m",
        "1h30m5",
        "7H",
        "7M",
        "7h30M",
        "7s",
        "1d",
        "-1h",
        "+1m",
        "1h-1m",
        "1_0m",
        "١h",
        "1h١m",
    ],
)
def test_bad_lengths(word):
    assert_fault(run(f"a {word}\n", "plan"), 1, f"line 1: bad length {word}")


def test_a_length_in_two_words_is_not_joined():
    assert_fault(run("a 7h 30m\n", "plan"), 1, "line 1: unknown job 30m")


def test_a_job_may_be_named_like_a_length():
    assert_plan("a 1 7h\n7h 2h\n", "0 120 7h", "120 121 a")
