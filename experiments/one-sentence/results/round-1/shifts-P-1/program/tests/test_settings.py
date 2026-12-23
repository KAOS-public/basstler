"""Settings of a job, and its priority."""

import pytest

from test_faults import assert_fault
from test_plan import assert_plan, run


def test_the_example_of_the_requirement():
    assert_plan("sweep 10\nbuild 30 prio=8\n", "0 30 build", "30 40 sweep")


def test_a_job_without_a_priority_has_5():
    assert_plan(
        "low 1 prio=4\nplain 1\nfive 1 prio=5\nhigh 1 prio=6\n",
        "0 1 high",
        "1 2 plain",
        "2 3 five",
        "3 4 low",
    )


def test_the_lowest_and_the_highest_priority():
    assert_plan("a 1 prio=0\nb 1 prio=9\n", "0 1 b", "1 2 a")


def test_priority_counts_only_among_jobs_that_can_start():
    assert_plan(
        "urgent 1 slow prio=9\nslow 2 prio=0\nother 1 prio=1\n",
        "0 1 other",
        "1 3 slow",
        "3 4 urgent",
    )


def test_a_job_that_gets_ready_goes_before_waiting_ones_of_lower_priority():
    assert_plan(
        "a 1\nb 1\nc 1 a prio=7\n",
        "0 1 a",
        "1 2 c",
        "2 3 b",
    )


def test_the_highest_priority_goes_to_the_lowest_worker():
    assert_plan(
        "a 2\nb 1 prio=9\nc 1 prio=7\n",
        "0 1 b 1",
        "0 1 c 2",
        "1 3 a 1",
        options=("--workers", "2"),
    )


@pytest.mark.parametrize(
    "line",
    ["c 1 prio=9 a b", "c 1 a prio=9 b", "c 1 a b prio=9", "c 1 a b prio=9#x=1"],
)
def test_a_setting_stands_anywhere_after_the_length(line):
    assert_plan(f"a 1\nb 1\n{line}\nd 1\n", "0 1 a", "1 2 b", "2 3 c", "3 4 d")


@pytest.mark.parametrize(
    "words, fault",
    [
        ("size=1", "unknown setting size=1"),
        ("Prio=1", "unknown setting Prio=1"),
        ("PRIO=1", "unknown setting PRIO=1"),
        ("=1", "unknown setting =1"),
        ("=", "unknown setting ="),
        ("a=b=c", "unknown setting a=b=c"),
        ("prio=", "bad setting prio="),
        ("prio=10", "bad setting prio=10"),
        ("prio=05", "bad setting prio=05"),
        ("prio=-1", "bad setting prio=-1"),
        ("prio=+1", "bad setting prio=+1"),
        ("prio=x", "bad setting prio=x"),
        ("prio=١", "bad setting prio=١"),
        ("prio==1", "bad setting prio==1"),
        ("prio=1=2", "bad setting prio=1=2"),
        ("prio=1 prio=1", "repeated setting prio=1"),
        ("prio=1 prio=2", "repeated setting prio=2"),
        ("prio=1 prio=x", "repeated setting prio=x"),
        ("prio=x prio=1", "bad setting prio=x"),
        ("size=1 size=2", "unknown setting size=1"),
        ("prio=1 Prio=2", "unknown setting Prio=2"),
        # Words are checked from left to right.
        ("x prio=x", "unknown job x"),
        ("prio=x x", "bad setting prio=x"),
        ("b! size=1", "bad name b!"),
        ("size=1 b!", "unknown setting size=1"),
    ],
)
def test_faulty_settings(words, fault):
    assert_fault(run(f"a 1 {words}", "plan"), 1, f"line 1: {fault}")


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a prio=1", "line 1: bad length prio=1"),
        ("a=1 1", "line 1: bad name a=1"),
        ("prio=1", "line 1: bad name prio=1"),
        ("a 1\na 1 size=1", "line 2: duplicate job a"),
        ("a 1 prio=1\nb 1 prio=1 prio=1", "line 2: repeated setting prio=1"),
        ("a 1 prio=9 a", "cycle a a"),
    ],
)
def test_settings_and_other_faults(text, fault):
    assert_fault(run(text, "plan"), 1, fault)
