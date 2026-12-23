import pytest

from test_plan import outcome


@pytest.mark.parametrize("text, expected", [
    ("build 30\npaint 20 build\n@pause 40 10\n",
     "0 30 build\n40 50 @pause\n50 70 paint\n"),
    # A job may end as a pause starts and start as it ends.
    ("@pause 10 5\na 10\nb 1\n", "0 10 a\n10 15 @pause\n15 16 b\n"),
    # The next one in turn that fits goes first; the other keeps its turn.
    ("a 20 prio=9\nb 5\nc 5\n@pause 10 10\n",
     "0 5 b\n5 10 c\n10 20 @pause\n20 40 a\n"),
    # A job that fits no gap waits for the last pause.
    ("a 11\n@pause 10 1\n@pause 21 1\n",
     "10 11 @pause\n21 22 @pause\n22 33 a\n"),
    # Overlapping, nested and touching pauses; each is printed.
    ("a 2\nb 2\n@pause 5 2\n@pause 3 10\n@pause 1 1\n@pause 13 2\n",
     "1 2 @pause\n3 13 @pause\n5 7 @pause\n13 15 @pause\n15 17 a\n17 19 b\n"),
    # Equal starts keep the order of the text.
    ("@pause 0 9\n@pause 0 3\na 1\n", "0 9 @pause\n0 3 @pause\n9 10 a\n"),
    # Only pauses that start before the last job ends are printed.
    ("a 5\n@pause 5 1\n@pause 9 1\n", "0 5 a\n"),
    ("@pause 0 5\n", ""),
    # A pause starts while a job waits for its time or its dependencies.
    ("a 1 after=12\n@pause 10 5\n", "10 15 @pause\n15 16 a\n"),
    ("@pause 1h 30m\na 2h\n", "60 90 @pause\n90 210 a\n"),
    ("a 1\n@pause 99999 99999\n", "0 1 a\n"),
])
def test_plan_with_pauses(text, expected):
    assert outcome(text, "plan") == (0, expected, "")


def test_pause_holds_all_workers():
    text = "a 4\nb 8\nc 4\nd 1\n@pause 6 2\n"
    assert outcome(text, "plan", "--workers", "2") == (
        0, "0 4 a 1\n0 4 c 2\n4 5 d 1\n6 8 @pause\n8 16 b 1\n", "")


def test_pauses_with_skills():
    text = ("@worker x s\n@worker y\nlong 9 needs=s prio=9\nshort 2 needs=s\n"
            "other 3\n@pause 5 5\n")
    assert outcome(text, "plan") == (
        0, "0 3 other x\n3 5 short x\n5 10 @pause\n10 19 long x\n", "")


def test_summary_counts_pauses_as_idle():
    assert outcome("a 5\nb 5\n@pause 5 10\n@pause 50 1\n", "summary") == (
        0, "jobs 2\nend 20\nwork 10\nworker 1 busy 10 idle 10\nlate 0\n", "")


def test_clock_and_lateness_with_pauses():
    assert outcome("a 5 due=10\n@pause 0 10\n", "plan", "--clock", "23:50") == (
        0, "23:50 00:00+1 @pause\n00:00+1 00:05+1 a late 5\n", "")


def test_critical_ignores_pauses():
    assert outcome("a 5\n@pause 0 10\n", "critical") == (
        0, "a 5\ntotal 5\n", "")


@pytest.mark.parametrize("text, fault", [
    ("@pause\n", "line 1: no time"),
    ("@pause # 1 2\n", "line 1: no time"),
    ("@pause x\n", "line 1: bad time x"),
    ("@pause 100000 1\n", "line 1: bad time 100000"),
    ("@pause -1 x\n", "line 1: bad time -1"),
    ("@pause 0\n", "line 1: no length"),
    ("@pause 0 0\n", "line 1: bad length 0"),
    ("@pause 0 100000\n", "line 1: bad length 100000"),
    ("@pause 0 x y\n", "line 1: bad length x"),
    ("@pause 0 1 y z\n", "line 1: unexpected word y"),
    ("@Pause 0 1\n", "line 1: unknown directive @Pause"),
    ("a 1\n@pause\nb x\n", "line 2: no time"),
    ("@pause 0 1\na 1 @pause\n", "line 2: bad name @pause"),
])
def test_faulty_pause_lines(text, fault):
    assert outcome(text, "plan") == (1, "", f"error: {fault}\n")
