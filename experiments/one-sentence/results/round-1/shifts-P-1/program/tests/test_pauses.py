"""Pauses for all workers."""

import pytest

from test_faults import assert_fault
from test_plan import assert_plan, run
from test_summary import assert_summary


def test_the_example_of_the_requirement():
    assert_plan(
        "build 30\npaint 20 build\n@pause 40 10\n",
        "0 30 build",
        "40 50 @pause",
        "50 70 paint",
    )


def test_a_job_may_end_as_a_pause_starts_and_start_as_it_ends():
    assert_plan(
        "a 10\nb 5\n@pause 10 5\n",
        "0 10 a",
        "10 15 @pause",
        "15 20 b",
    )


def test_a_pause_at_the_start():
    assert_plan("@pause 0 7\na 1\n", "0 7 @pause", "7 8 a")


def test_a_job_that_does_not_fit_is_passed_over_for_the_next():
    assert_plan(
        "long 20 prio=9\nshort 5\nshorter 4\ntiny 1\n@pause 10 1\n",
        "0 5 short",
        "5 9 shorter",
        "9 10 tiny",
        "10 11 @pause",
        "11 31 long",
    )


def test_a_passed_over_job_gets_its_turn_back():
    assert_plan(
        "a 8\nbig 9 prio=9\nc 9\n@pause 10 2\n@pause 30 2\n",
        "0 9 big",
        "10 12 @pause",
        "12 21 c",
        "21 29 a",
    )


def test_a_job_longer_than_the_gaps_waits_for_the_last_pause():
    assert_plan(
        "a 10\n@pause 5 1\n@pause 12 1\n",
        "5 6 @pause",
        "12 13 @pause",
        "13 23 a",
    )


def test_overlapping_pauses_keep_their_lines_and_the_order_of_starts():
    assert_plan(
        "a 5\nb 5\n@pause 8 2\n@pause 5 10\n@pause 5 1\n@pause 15 1\n",
        "0 5 a",
        "5 15 @pause",
        "5 6 @pause",
        "8 10 @pause",
        "15 16 @pause",
        "16 21 b",
    )


def test_only_pauses_that_start_before_the_last_end_are_printed():
    assert_plan("a 5\n@pause 5 1\n@pause 9 1\n", "0 5 a")
    assert_plan("@pause 0 1\n")


def test_pauses_stop_all_workers():
    assert_plan(
        "a 4\nb 9\nc 3\n@pause 6 2\n",
        "0 4 a 1",
        "0 3 c 2",
        "6 8 @pause",
        "8 17 b 1",
        options=("--workers", "2"),
    )


def test_passing_over_with_skills_and_named_workers():
    assert_plan(
        "@worker Ann x\n@worker Bob\nbig 20 needs=x prio=9\n"
        "small 5 needs=x\nplain 20\n@pause 10 5\n",
        "0 5 small Ann",
        "10 15 @pause",
        "15 35 big Ann",
        "15 35 plain Bob",
    )


def test_release_during_a_pause_and_dependencies():
    assert_plan(
        "a 2 after=12\nb 1 a due=10\n@pause 10 5\n",
        "10 15 @pause",
        "15 17 a",
        "17 18 b late 8",
    )


def test_the_clock_and_hours():
    assert_plan(
        "a 30\nb 30\n@pause 0h30m 1h\n",
        "23:00 23:30 a",
        "23:30 00:30+1 @pause",
        "00:30+1 01:00+1 b",
        options=("--clock", "23:00"),
    )


def test_the_limits_of_the_words():
    assert_plan("a 1\n@pause 0 99999\n", "0 99999 @pause", "99999 100000 a")
    assert_plan("a 1\n@pause 99999 1 # late\n", "0 1 a")


def test_pauses_are_idle_time_in_the_summary():
    assert_summary(
        "build 30\npaint 20 build\n@pause 40 10\n@pause 100 5\n",
        "jobs 2",
        "end 70",
        "work 50",
        "worker 1 busy 50 idle 20",
    )


def test_critical_does_not_depend_on_pauses():
    result = run("a 3\n@pause 0 9\n", "critical")
    assert result.stdout == "a 3\ntotal 3\n"


def test_many_jobs_and_many_pauses():
    jobs = "".join(f"a{i} {1 + i % 9}\n" for i in range(5000))
    pauses = "".join(f"@pause {i * 10 + 9} 1\n" for i in range(5000))
    result = run(jobs + pauses, "plan")
    assert result.returncode == 0
    assert sum("@pause" not in line for line in result.stdout.splitlines()) == 5000


@pytest.mark.parametrize(
    "words, fault",
    [
        ("", "no time"),
        ("# 1 2", "no time"),
        ("x", "bad time x"),
        ("-1 x", "bad time -1"),
        ("100000 1", "bad time 100000"),
        ("1h60m 1", "bad time 1h60m"),
        ("0", "no length"),
        ("0 0", "bad length 0"),
        ("0 100000", "bad length 100000"),
        ("0 x y", "bad length x"),
        ("0 1 y z", "unexpected word y"),
    ],
)
def test_faulty_pauses(words, fault):
    result = run(f"a 1\n@pause {words}\n", "plan")
    assert_fault(result, 1, f"line 2: {fault}")


def test_a_pause_is_no_job_to_depend_on():
    assert_fault(run("@pause 1 1\na 1 pause", "plan"), 1, "line 2: unknown job pause")
