import pytest

from test_faults import assert_fault
from test_plan import assert_output, assert_plan


def test_example_with_a_pause():
    assert_plan(
        "build 30\npaint 20 build\n@pause 40 10\n",
        "0 30 build\n40 50 @pause\n50 70 paint\n")


@pytest.mark.parametrize(
    "text, expected",
    [
        # A job may end when a pause starts, and start when it ends.
        ("a 10\nb 5\n@pause 10 5\n", "0 10 a\n10 15 @pause\n15 20 b\n"),
        # The next in turn that fits is taken; the other waits.
        ("a 20 prio=9\nb 5\nc 5\n@pause 10 5\n",
         "0 5 b\n5 10 c\n10 15 @pause\n15 35 a\n"),
        # The one passed over has its turn again after the pause.
        ("a 8\nb 8\nc 2\n@pause 10 1\n",
         "0 8 a\n8 10 c\n10 11 @pause\n11 19 b\n"),
        # A pause from the start.
        ("a 1\n@pause 0 3\n", "0 3 @pause\n3 4 a\n"),
        # Too long for every gap until the last pause is over.
        ("a 6\n@pause 5 1\n@pause 11 1\n",
         "5 6 @pause\n11 12 @pause\n12 18 a\n"),
        # Overlapping and touching pauses; each is printed, by start.
        ("a 3\n@pause 4 4\n@pause 2 3\n@pause 8 1\n@pause 2 1\n",
         "2 5 @pause\n2 3 @pause\n4 8 @pause\n8 9 @pause\n9 12 a\n"),
        # A pause within another does not shorten it.
        ("a 3\n@pause 1 9\n@pause 2 1\n",
         "1 10 @pause\n2 3 @pause\n10 13 a\n"),
        # Only pauses starting before the last job ends are printed.
        ("a 5\n@pause 5 1\n@pause 9 1\n", "0 5 a\n"),
        ("@pause 0 5\n", ""),
        # Waiting for after, which falls in a pause.
        ("a 1 after=3\n@pause 2 4\n", "2 6 @pause\n6 7 a\n"),
        ("a 1h\n@pause 1h 1h30m\nb 1\n",
         "0 60 a\n60 150 @pause\n150 151 b\n"),
    ],
)
def test_plan_around_pauses(text, expected):
    assert_plan(text, expected)


def test_workers_clock_and_late():
    assert_plan(
        "@worker A x\n@worker B\n@pause 5 5\na 5 needs=x\n"
        "b 5 needs=x due=10\nc 3\n",
        "10:00 10:05 a A\n10:00 10:03 c B\n10:05 10:10 @pause\n"
        "10:10 10:15 b A late 5\n",
        "--clock", "10:00")


def test_summary_counts_pauses_as_idle():
    assert_output(
        "build 30\npaint 20 build\n@pause 40 10\n",
        "jobs 2\nend 70\nwork 50\nworker 1 busy 50 idle 20\nlate 0\n",
        "summary")


def test_critical_ignores_pauses():
    assert_output("a 3\n@pause 0 9\n", "a 3\ntotal 3\n", "critical")


@pytest.mark.parametrize(
    "line, fault",
    [
        ("@pause", "no time"),
        ("@pause # 1 2", "no time"),
        ("@pause x", "bad time x"),
        ("@pause 100000 1", "bad time 100000"),
        ("@pause -1 x", "bad time -1"),
        ("@pause 1", "no length"),
        ("@pause 1 0", "bad length 0"),
        ("@pause 1 100000 y", "bad length 100000"),
        ("@pause 1 2 y z", "unexpected word y"),
        ("@Pause 1 2", "unknown directive @Pause"),
    ],
)
def test_fault_of_pause_line(line, fault):
    assert_fault(f"a 1\n{line}\n", f"line 2: {fault}")


def test_pause_is_no_job():
    assert_fault("@pause 1 1\na 1 @pause\n", "line 2: bad name @pause")
