import pytest

from running import assert_fault, assert_output, run_command

EXAMPLE = "build 50 due=50\npaint 20 build due=1h"


def assert_run(text, arguments, *lines):
    assert_output(run_command(text, arguments), lines)


def test_example_of_the_requirement():
    assert_run(
        EXAMPLE, ["plan", "--workers", "1"],
        "0 50 build 1", "50 70 paint 1 late 10",
    )


def test_late_without_the_worker():
    assert_run("a 5 due=0", ["plan"], "0 5 a late 5")


@pytest.mark.parametrize("due", ["5", "6", "99999", "1666h39m"])
def test_ending_by_the_due_time_is_not_late(due):
    assert_run(f"a 5 due={due}", ["plan"], "0 5 a")


def test_due_has_no_influence_on_the_plan():
    assert_run("a 5\nb 5 due=0", ["plan"], "0 5 a", "5 10 b late 10")


def test_minutes_late_stay_minutes_with_a_clock():
    assert_run(
        "a 2h due=30m", ["plan", "--clock", "23:00"],
        "23:00 01:00+1 a late 90",
    )


def test_summary_counts_the_late_jobs_in_its_last_line():
    assert_run(
        "a 5 due=4\nb 5 due=10\nc 5 due=1\nd 5", ["summary"],
        "jobs 4", "end 20", "work 20", "worker 1 busy 20 idle 0", "late 2",
    )


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a 1 due=", "line 1: bad setting due="),
        ("a 1 due=100000", "line 1: bad setting due=100000"),
        ("a 1 due=1667h", "line 1: bad setting due=1667h"),
        ("a 1 due=12:00", "line 1: bad setting due=12:00"),
        ("a 1 DUE=1", "line 1: unknown setting DUE=1"),
        ("a 1 due=1 due=1", "line 1: repeated setting due=1"),
    ],
)
def test_faults(text, fault):
    assert_fault(run_command(text, ["plan"]), 1, fault.encode())
