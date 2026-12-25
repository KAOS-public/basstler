import pytest

from test_faults import assert_argument_fault, assert_fault
from test_plan import assert_output


def test_example():
    assert_output(
        "paint 20 build\nbuild 30\nwire 20 build\ntest 5 wire\n",
        "build 30\nwire 20\ntest 5\ntotal 55\n",
        "critical")


@pytest.mark.parametrize(
    "text, expected",
    [
        ("", "total 0\n"),
        ("# nothing\n\n@worker ann\n", "total 0\n"),
        ("a 1h30m\n", "a 90\ntotal 90\n"),
        # The greatest sum counts, not the number of jobs.
        ("a 1\nb 1 a\nc 1 b\nd 4\n", "d 4\ntotal 4\n"),
        # Equal sums: the earlier first job, though its chain ends later.
        ("b 2\na 2\nd 3 a\nc 3 b\n", "b 2\nc 3\ntotal 5\n"),
        # The same first job: the earlier second job.
        ("a 1\nc 2 a\nb 2 a\n", "a 1\nc 2\ntotal 3\n"),
        # The same first two jobs: the earlier third job.
        ("a 1\nb 1 a\nd 2 b\nc 2 b\n", "a 1\nb 1\nd 2\ntotal 4\n"),
        # The second job decides before the third does.
        ("a 1\nd 1 c\ne 1 b\nb 1 a\nc 1 a\n", "a 1\nb 1\ne 1\ntotal 3\n"),
        # A chain with fewer jobs can win the tie.
        ("b 5\na 2\nc 3 a\n", "b 5\ntotal 5\n"),
        # The order of the dependencies on a line does not matter.
        ("a 1\nb 1\nc 1 b a\n", "a 1\nc 1\ntotal 2\n"),
        # Names are printed as their own lines spell them.
        ("Two 2 ONE\nOne 1\n", "One 1\nTwo 2\ntotal 3\n"),
    ],
)
def test_critical(text, expected):
    assert_output(text, expected, "critical")


def test_settings_have_no_influence():
    assert_output(
        "a 2 prio=0 after=500 due=1\nb 3 a needs=x\nc 4 prio=9\n"
        "@worker ann x\n",
        "a 2\nb 3\ntotal 5\n",
        "critical")


@pytest.mark.parametrize(
    "options", [("--workers", "1"), ("--clock", "08:00")])
def test_options_have_no_influence(options):
    assert_output(
        "a 2\nb 3\nc 4 a\n", "a 2\nc 4\ntotal 6\n", "critical", *options)


def test_long_chain():
    count = 3000
    text = "j0 1\n" + "".join(f"j{n} 1 j{n - 1}\n" for n in range(1, count))
    expected = "".join(f"j{n} 1\n" for n in range(count))
    assert_output(text, f"{expected}total {count}\n", "critical")


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a\n", "line 1: no length"),
        ("a 1 a\n", "cycle a a"),
        ("a 1 needs=x\n", "no worker can do a"),
    ],
)
def test_critical_text_fault(text, fault):
    assert_fault(text, fault, "critical")


def test_critical_argument_fault():
    assert_argument_fault(
        "a 1\n", ("critical", "--workers", "0"), "bad value for --workers")
