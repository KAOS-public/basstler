"""Due times, and the jobs that end after them."""

import pytest

from test_faults import assert_fault
from test_plan import assert_plan, run
from test_summary import assert_summary

EXAMPLE = "build 50 due=50\npaint 20 build due=1h\n"


def test_the_example_of_the_requirement():
    assert_plan(
        EXAMPLE,
        "0 50 build 1",
        "50 70 paint 1 late 10",
        options=("--workers", "1"),
    )


def test_late_without_workers():
    assert_plan(EXAMPLE, "0 50 build", "50 70 paint late 10")


def test_late_jobs_are_counted():
    assert_summary(
        "a 5 due=4\nb 5 due=9\nc 5 due=15\nd 5\n",
        "jobs 4",
        "end 20",
        "work 20",
        "worker 1 busy 20 idle 0",
        late=2,
    )


@pytest.mark.parametrize(
    "word, late",
    [("0", 90), ("0m", 90), ("89", 1), ("1h29m", 1), ("90", 0), ("99999", 0)],
)
def test_forms_and_limits_of_the_due_time(word, late):
    suffix = f" late {late}" if late else ""
    assert_plan(f"a 90 due={word}\n", "0 90 a" + suffix)


def test_a_job_may_end_after_the_latest_due_time():
    assert_plan("a 99999 after=1 due=99999\n", "1 100000 a late 1")


def test_the_due_time_has_no_influence_on_the_plan():
    assert_plan(
        "a 10\nb 1 due=1\nc 1 due=0 prio=4\n",
        "0 10 a",
        "10 11 b late 10",
        "11 12 c late 12",
    )


def test_minutes_late_stay_minutes_with_a_clock():
    assert_plan(
        "a 2h due=1h\n",
        "23:00 01:00+1 a 1 late 60",
        options=("--clock", "23:00", "--workers", "1"),
    )


@pytest.mark.parametrize(
    "words, fault",
    [
        *(
            (f"due={word}", f"bad setting due={word}")
            for word in ["", "100000", "1666h40m", "1h60m", "-1", "x", "10:00"]
        ),
        ("due=1 due=1", "repeated setting due=1"),
        ("due=1 due=x", "repeated setting due=x"),
        ("Due=1", "unknown setting Due=1"),
    ],
)
def test_faulty_due_times(words, fault):
    assert_fault(run(f"a 1 {words}\n", "plan"), 1, f"line 1: {fault}")
