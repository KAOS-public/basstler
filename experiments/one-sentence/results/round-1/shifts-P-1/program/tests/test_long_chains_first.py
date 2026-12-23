"""Among jobs of equal priority, the greatest remaining chain goes first."""

import pytest

from test_plan import assert_plan
from test_summary import assert_summary


def test_the_example_of_the_requirement():
    assert_plan(
        "sweep 25\nbuild 10\npaint 20 build\n",
        "0 10 build",
        "10 35 sweep",
        "35 55 paint",
    )


def test_only_the_longest_of_the_following_chains_counts():
    # a: 1 + 5, not 1 + 5 + 5; so b with 7 goes first.
    assert_plan(
        "a 1\nb 7\nc 5 a\nd 5 a\n",
        "0 7 b",
        "7 8 a",
        "8 13 c",
        "13 18 d",
    )


def test_the_chain_counts_all_jobs_that_follow_indirectly():
    assert_plan(
        "a 5\nb 1\nc 1 b\nd 9 c\n",
        "0 1 b",
        "1 2 c",
        "2 11 d",
        "11 16 a",
    )


def test_equal_chains_go_in_text_order():
    assert_plan("a 3\nb 1\nc 2 b\n", "0 3 a", "3 4 b", "4 6 c")
    assert_plan("b 1\na 3\nc 2 b\n", "0 1 b", "1 4 a", "4 6 c")


def test_a_higher_priority_goes_before_a_longer_chain():
    assert_plan("a 100\nb 1 prio=6\n", "0 1 b", "1 101 a")


@pytest.mark.parametrize(
    "setting, start, late",
    [("prio=0", 6, ""), ("after=500", 500, ""), ("due=1", 6, " late 10")],
)
def test_settings_of_followers_have_no_influence_on_the_chain(setting, start, late):
    # The chain of b is 6, so b goes before a whatever is set on c.
    assert_plan(
        f"a 5\nb 1\nc 5 b {setting}\n",
        "0 1 b",
        "1 6 a",
        f"{start} {start + 5} c{late}",
    )


def test_every_free_worker_takes_the_longest_chain_left():
    assert_plan(
        "a 1\nb 2\nc 3\n",
        "0 3 c 1",
        "0 2 b 2",
        "2 3 a 2",
        options=("--workers", "2"),
    )


def test_chains_are_compared_across_sets_of_skills():
    assert_plan(
        "@worker x weld saw\na 1 needs=weld\nb 2 needs=saw\nc 3\n",
        "0 3 c x",
        "3 5 b x",
        "5 6 a x",
    )


def test_a_released_job_takes_its_turn_by_its_chain():
    assert_plan(
        "first 5\nshort 1 after=5\nlong 9 after=5\n",
        "0 5 first",
        "5 14 long",
        "14 15 short",
    )


def test_summary_follows_the_new_order():
    # In text order the worker y would be idle while b and c are done.
    assert_summary(
        "a 1\nb 1\nc 5\nd 5 c\n",
        "jobs 4",
        "end 10",
        "work 12",
        "worker 1 busy 10 idle 0",
        "worker 2 busy 2 idle 8",
        options=("--workers", "2"),
    )
