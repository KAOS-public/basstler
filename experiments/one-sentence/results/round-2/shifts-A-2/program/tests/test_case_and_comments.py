import subprocess
import sys

import pytest

from test_faults import assert_argument_fault, assert_fault
from test_plan import MAIN, assert_plan, run


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Build 30   # the shell\npaint 20 BUILD#walls\n",
         "0 30 Build\n30 50 paint\n"),
        # The spelling of the job's own line, even if it comes later.
        ("paint 20 BUILD\nbuiLd 30", "0 30 buiLd\n30 50 paint\n"),
        # Spellings of one dependency count once.
        ("b 2 a A\nA 1", "0 1 A\n1 3 b\n"),
        ("# only a comment", ""),
        ("#\n  # indented\n", ""),
        ("a 1# x y\n", "0 1 a\n"),
        ("a 1 #b!\n", "0 1 a\n"),
        ("a 1 ## # more\n", "0 1 a\n"),
    ],
)
def test_plan(text, expected):
    assert_plan(text, expected)


@pytest.mark.parametrize(
    "text, fault",
    [
        ("Build 1\nbuild 1", "line 2: duplicate job build"),
        ("build 1\nBUILD", "line 2: duplicate job BUILD"),
        ("a 1 Nope\n", "line 1: unknown job Nope"),
        ("A! 1", "line 1: bad name A!"),
        # Comment lines are counted.
        ("# one\n\n# three\na # no length here", "line 4: no length"),
        ("a#1", "line 1: no length"),
        # A name in a comment is not a job.
        ("a 1 b\n# b 1", "line 1: unknown job b"),
        # The Kelvin sign is not an upper case k.
        ("a 1 k\n\u212a 1", "line 1: unknown job k"),
        ("a 1 A", "cycle a a"),
        ("Aa 1 BB\nbB 1 aA", "cycle Aa bB Aa"),
        ("x 1 B\nb 1 C\nc 1 b", "cycle b c b"),
    ],
)
def test_fault(text, fault):
    assert_fault(text, fault)


def test_comment_may_hold_bytes_that_are_not_text():
    result = subprocess.run(
        [sys.executable, str(MAIN), "plan"],
        input=b"a 1 # \xff\n", capture_output=True, timeout=30)

    assert (result.returncode, result.stdout, result.stderr) == (
        0, b"0 1 a\n", b"")


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (("PLAN",), "unknown command PLAN"),
        (("plan", "--WORKERS", "2"), "unknown option --WORKERS"),
    ],
)
def test_commands_and_options_keep_their_case(arguments, fault):
    assert_argument_fault("a 1\n", arguments, fault)
