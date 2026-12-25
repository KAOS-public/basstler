import pytest

from test_faults import assert_fault
from test_plan import assert_plan


@pytest.mark.parametrize(
    "text, expected_plan",
    [
        ("sweep 10\nbuild 30 prio=8\n", "0 30 build\n30 40 sweep\n"),
        # Without the setting a job has 5.
        ("a 1 prio=4\nb 1\n", "0 1 b\n1 2 a\n"),
        ("a 1\nb 1 prio=6\n", "0 1 b\n1 2 a\n"),
        # Equal priorities: the order of the text.
        ("a 1\nb 1 prio=5\nc 1\n", "0 1 a\n1 2 b\n2 3 c\n"),
        ("a 1 prio=0\nb 1 prio=9\n", "0 1 b\n1 2 a\n"),
        # A high priority does not let a job start before its dependencies.
        ("a 1 b prio=9\nb 1 prio=0\nc 1\n", "0 1 c\n1 2 b\n2 3 a\n"),
        # A job that becomes ready goes before those already waiting.
        ("a 1\nb 1\nc 1 a prio=9\n", "0 1 a\n1 2 c\n2 3 b\n"),
        # Before, between and after the dependencies.
        ("x 1\ny 1\na 1 prio=9 x y\n", "0 1 x\n1 2 y\n2 3 a\n"),
        ("x 1\ny 1\na 1 x prio=9 y\nz 1\n", "0 1 x\n1 2 y\n2 3 a\n3 4 z\n"),
        ("x 1\na 1 x prio=9\nz 1\n", "0 1 x\n1 2 a\n2 3 z\n"),
        ("a 1\nb 1 prio=9#prio=1\n", "0 1 b\n1 2 a\n"),
    ],
)
def test_plan_by_priority(text, expected_plan):
    assert_plan(text, expected_plan)


def test_highest_priority_goes_to_the_lowest_numbered_worker():
    assert_plan("a 1\nb 1 prio=7\nc 1 prio=8\n",
                "0 1 c 1\n0 1 b 2\n1 2 a 1\n", "--workers", "2")


@pytest.mark.parametrize(
    "words, fault",
    [
        ("size=1", "unknown setting size=1"),
        ("Prio=1", "unknown setting Prio=1"),
        ("PRIO=1", "unknown setting PRIO=1"),
        ("=1", "unknown setting =1"),
        ("=", "unknown setting ="),
        ("b=c=d", "unknown setting b=c=d"),
        ("prio=", "bad setting prio="),
        ("prio=10", "bad setting prio=10"),
        ("prio=05", "bad setting prio=05"),
        ("prio=-1", "bad setting prio=-1"),
        ("prio=x", "bad setting prio=x"),
        ("prio=٣", "bad setting prio=٣"),
        ("prio==5", "bad setting prio==5"),
        ("prio=1=2", "bad setting prio=1=2"),
        ("prio=1 prio=2", "repeated setting prio=2"),
        ("prio=1 prio=1", "repeated setting prio=1"),
        ("prio=0 prio=x", "repeated setting prio=x"),
        ("prio=x prio=1", "bad setting prio=x"),
        ("prio=1 Prio=2", "unknown setting Prio=2"),
        # The leftmost fault.
        ("nope prio=x", "unknown job nope"),
        ("prio=x nope", "bad setting prio=x"),
        ("b! size=1", "bad name b!"),
        ("size=1 b!", "unknown setting size=1"),
    ],
)
def test_setting_fault(words, fault):
    assert_fault(f"a 1 {words}", f"line 1: {fault}")


@pytest.mark.parametrize(
    "faulty_text, fault",
    [
        ("a prio=1", "line 1: bad length prio=1"),
        ("a=1 1", "line 1: bad name a=1"),
        ("a 1\na 1 size=1", "line 2: duplicate job a"),
        # Settings are faults of their line, found before any cycle.
        ("a 1 a\nb 1 prio=x", "line 2: bad setting prio=x"),
    ],
)
def test_fault_beside_settings(faulty_text, fault):
    assert_fault(faulty_text, fault)


def test_each_line_may_hold_the_setting_once():
    assert_plan("a 1 prio=1\nb 1 prio=2\n", "0 1 b\n1 2 a\n")
