import pytest

from test_faults import assert_fault
from test_plan import assert_output, assert_plan


def test_example():
    assert_plan(
        "paint 20 after=1h prio=9\nbuild 50\nsweep 30\nclean 5 paint\n",
        "0 50 build\n50 80 sweep\n80 100 paint\n100 105 clean\n")


@pytest.mark.parametrize(
    "text, expected_plan",
    [
        # Without other work the worker waits.
        ("paint 20 after=1h prio=9\nbuild 50\n",
         "0 50 build\n60 80 paint\n"),
        ("a 1 after=7\n", "7 8 a\n"),
        # It may start exactly at its time.
        ("a 5\nb 1\nc 1 after=5 prio=9\n", "0 5 a\n5 6 c\n6 7 b\n"),
        ("a 1 after=0\nb 1\n", "0 1 a\n1 2 b\n"),
        # Both the time and the dependencies must allow the start.
        ("a 10\nb 1 a after=3\n", "0 10 a\n10 11 b\n"),
        ("a 2\nb 1 a after=9\n", "0 2 a\n9 10 b\n"),
        # The earliest time comes first, whatever the priority.
        ("a 1 after=9 prio=9\nb 1 after=4 prio=0\n", "4 5 b\n9 10 a\n"),
        # Jobs released together go by priority, then by the text.
        ("a 1 after=3\nb 1 after=3 prio=6\nc 1 after=3\n",
         "3 4 b\n4 5 a\n5 6 c\n"),
        ("a 1 after=1h30m\n", "90 91 a\n"),
        ("a 1 after=99999m\n", "99999 100000 a\n"),
    ],
)
def test_plan_with_earliest_start(text, expected_plan):
    assert_plan(text, expected_plan)


def test_free_worker_waits_for_release_while_another_is_busy():
    assert_output(
        "a 10\nb 2 after=4\n", "0 10 a 1\n4 6 b 2\n",
        "plan", "--workers", "2")


def test_waiting_is_idle_in_summary():
    assert_output(
        "a 2 after=5\n", "jobs 1\nend 7\nwork 2\nworker 1 busy 2 idle 5\nlate 0\n",
        "summary")


@pytest.mark.parametrize(
    "words, fault",
    [
        ("after=", "bad setting after="),
        ("after=-1", "bad setting after=-1"),
        ("after=100000", "bad setting after=100000"),
        ("after=1667h", "bad setting after=1667h"),
        ("after=7h60m", "bad setting after=7h60m"),
        ("after=x", "bad setting after=x"),
        ("After=1", "unknown setting After=1"),
        ("after=1 after=2", "repeated setting after=2"),
        ("after=1 prio=1 after=x", "repeated setting after=x"),
    ],
)
def test_after_fault(words, fault):
    assert_fault(f"a 1 {words}", f"line 1: {fault}")
