"""Jobs that must not start before a point in time."""

import pytest

from test_faults import assert_fault
from test_plan import assert_plan, run
from test_summary import assert_summary

EXAMPLE = "paint 20 after=1h prio=9\nbuild 50\nsweep 30\nclean 5 paint\n"


def test_the_example_of_the_requirement():
    assert_plan(EXAMPLE, "0 50 build", "50 80 sweep", "80 100 paint", "100 105 clean")


def test_the_worker_waits_if_no_job_can_start():
    assert_plan(
        EXAMPLE.replace("sweep 30\n", ""),
        "0 50 build",
        "60 80 paint",
        "80 85 clean",
    )


@pytest.mark.parametrize(
    "word, minute",
    [
        ("0", 0),
        ("0m", 0),
        ("0h", 0),
        ("0h0m", 0),
        ("7", 7),
        ("7m", 7),
        ("1h30m", 90),
        ("99999", 99999),
        ("1666h39m", 99999),
    ],
)
def test_forms_of_the_time(word, minute):
    assert_plan(f"a 1 after={word}\n", f"{minute} {minute + 1} a")


@pytest.mark.parametrize(
    "words, fault",
    [
        *(
            (f"after={word}", f"bad setting after={word}")
            for word in ["", "100000", "1666h40m", "1h60m", "-1", "+1", "x", "1H", "=1"]
        ),
        ("after=1 after=1", "repeated setting after=1"),
        ("after=1 after=x", "repeated setting after=x"),
        ("After=1", "unknown setting After=1"),
    ],
)
def test_faulty_times(words, fault):
    assert_fault(run(f"a 1 {words}\n", "plan"), 1, f"line 1: {fault}")


def test_a_job_may_start_exactly_at_its_time():
    assert_plan("a 10\nb 1 after=10 prio=9\nc 1\n", "0 10 a", "10 11 b", "11 12 c")


def test_priority_and_text_order_decide_among_released_jobs():
    assert_plan(
        "a 10\nb 1 after=5\nc 1 after=3\nd 1 after=8 prio=6\n",
        "0 10 a",
        "10 11 d",
        "11 12 b",
        "12 13 c",
    )


def test_the_time_and_the_dependencies_must_both_be_met():
    assert_plan("a 10\nb 1 a after=5\n", "0 10 a", "10 11 b")
    assert_plan("a 10\nb 1 a after=20\n", "0 10 a", "20 21 b")


def test_dependents_of_a_late_job_wait_for_it():
    assert_plan("b 1 a\na 2 after=4\n", "4 6 a", "6 7 b")


def test_an_idle_worker_starts_while_another_is_busy():
    assert_plan(
        "long 100\nlate 5 after=10\nalso 5 after=10\n",
        "0 100 long 1",
        "10 15 late 2",
        "15 20 also 2",
        options=("--workers", "2"),
    )


def test_releases_and_ends_at_one_minute_count_together():
    # a ends on worker 1 when b is released; b goes to the lowest worker.
    assert_plan(
        "a 5\nb 1 after=5 prio=9\nc 1 a\n",
        "0 5 a 1",
        "5 6 b 1",
        "5 6 c 2",
        options=("--workers", "2"),
    )


def test_waiting_counts_as_idle():
    assert_summary(
        "a 5 after=10\n",
        "jobs 1",
        "end 15",
        "work 5",
        "worker 1 busy 5 idle 10",
    )
