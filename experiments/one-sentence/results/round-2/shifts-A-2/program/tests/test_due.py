import pytest

from test_faults import assert_fault
from test_plan import assert_output, assert_plan
from test_summary import summary


def test_example():
    assert_output(
        "build 50 due=50\npaint 20 build due=1h\n",
        "0 50 build 1\n50 70 paint 1 late 10\n",
        "plan", "--workers", "1")


@pytest.mark.parametrize(
    "text, expected_plan",
    [
        # Ending exactly at the due time is not late, one minute after is.
        ("a 5 due=5\n", "0 5 a\n"),
        ("a 5 due=4\n", "0 5 a late 1\n"),
        ("a 5 due=6\n", "0 5 a\n"),
        ("a 5 due=0\n", "0 5 a late 5\n"),
        ("a 5 due=99999\n", "0 5 a\n"),
        ("a 99999 after=99999 due=0\n", "99999 199998 a late 199998\n"),
        ("a 2h due=1h30m\n", "0 120 a late 30\n"),
        # No influence on the plan.
        ("a 2 due=9\nb 2 due=1\n", "0 2 a\n2 4 b late 3\n"),
    ],
)
def test_plan_with_due_times(text, expected_plan):
    assert_plan(text, expected_plan)


def test_minutes_late_are_no_time_of_day():
    assert_output(
        "a 2h due=30\n", "23:00 01:00+1 a 1 late 90\n",
        "plan", "--clock", "23:00", "--workers", "1")


@pytest.mark.parametrize(
    "text, expected",
    [
        ("a 5 due=5\n", summary(1, 5, 5, 5)),
        ("a 5 due=1\nb 1 due=6\nc 1 due=6\n",
         summary(3, 7, 7, 7, late=2)),
    ],
)
def test_summary_counts_late_jobs(text, expected):
    assert_output(text, expected, "summary")


@pytest.mark.parametrize(
    "words, fault",
    [
        ("due=", "bad setting due="),
        ("due=-1", "bad setting due=-1"),
        ("due=100000", "bad setting due=100000"),
        ("due=1h60m", "bad setting due=1h60m"),
        ("due=1 due=2", "repeated setting due=2"),
        ("Due=1", "unknown setting Due=1"),
    ],
)
def test_due_fault(words, fault):
    assert_fault(f"a 1 {words}", f"line 1: {fault}")
