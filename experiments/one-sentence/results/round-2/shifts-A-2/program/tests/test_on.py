import pytest

from test_faults import assert_fault
from test_plan import assert_output, assert_plan


@pytest.mark.parametrize(
    "text, expected",
    [
        ("@worker Anna\n@worker Bob\nsweep 10 on=bob\nbuild 5\n",
         "0 5 build Anna\n0 10 sweep Bob\n"),
        # It waits for its worker, though another is free.
        ("@worker A\n@worker B\na 2 on=A\nb 1 on=a\n",
         "0 2 a A\n2 3 b A\n"),
        # A waiting job is passed over, whatever its turn.
        ("@worker A\n@worker B\na 2 on=A prio=9\nb 2 on=A prio=8\n"
         "c 1 prio=0\n",
         "0 2 a A\n0 1 c B\n2 4 b A\n"),
        # With the skills.
        ("@worker A x\n@worker B x\na 1 on=B needs=x\n", "0 1 a B\n"),
        # The only worker without --workers.
        ("a 1 on=1\n", "0 1 a\n"),
        # A pause holds the job back.
        ("a 5 on=1\n@pause 2 8\n", "2 10 @pause\n10 15 a\n"),
    ],
)
def test_plan(text, expected):
    assert_plan(text, expected)


def test_numbered_workers():
    assert_plan("a 2 on=2\nb 1\n", "0 1 b 1\n0 2 a 2\n", "--workers", "3")


def test_summary():
    assert_output(
        "a 3 on=2\nb 3 on=2\n",
        "jobs 2\nend 6\nwork 6\nworker 1 busy 0 idle 6\n"
        "worker 2 busy 6 idle 0\nlate 0\n",
        "summary", "--workers", "2")


def test_why():
    assert_output(
        "a 3 on=2\nb 3 on=2\n", "start 3\nready 0\ndelay 3\n",
        "why", "b", "--workers", "2")


def test_critical():
    assert_output("a 3 on=2\n", "a 3\ntotal 3\n",
                  "critical", "--workers", "2")


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a 1 on=", "line 1: bad setting on="),
        ("a 1 on=b!", "line 1: bad setting on=b!"),
        ("a 1 on=x,y", "line 1: bad setting on=x,y"),
        ("a 1 on=abcdefghijklmnopqrstu",
         "line 1: bad setting on=abcdefghijklmnopqrstu"),
        ("a 1 on=1 on=1", "line 1: repeated setting on=1"),
        ("a 1 on=2", "unknown worker 2"),
        ("a 1 on=01", "unknown worker 01"),
        ("@worker A\na 1 on=1", "unknown worker 1"),
        # The first such job in the text, the word as written.
        ("a 1\nb 1 on=Zed prio=0\nc 1 on=Amy", "unknown worker Zed"),
        # Before a job no worker can do, and before a cycle.
        ("a 1 needs=x\nb 1 on=Zed", "unknown worker Zed"),
        ("a 1 a on=Zed", "unknown worker Zed"),
        # After the faults of lines.
        ("a 1 on=Zed\nb", "line 2: no length"),
        ("@worker A\n@worker B x\na 1 on=A needs=x", "no worker can do a"),
        ("a 1 on=1 needs=x", "no worker can do a"),
    ],
)
def test_fault(text, fault):
    assert_fault(text, fault)


@pytest.mark.parametrize("command", ["plan", "summary", "critical"])
def test_number_above_the_count(command):
    assert_fault("a 1 on=3", "unknown worker 3", command, "--workers", "2")


def test_on_a_worker_who_is_there():
    assert_plan("@worker A\n@worker B\na 1 on=a\n", "0 1 a A\n",
                "--workers", "1")
