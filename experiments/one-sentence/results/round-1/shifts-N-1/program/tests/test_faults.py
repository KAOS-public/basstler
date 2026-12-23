import subprocess
import sys
from pathlib import Path

import pytest

from faults import Fault
from jobs import parse_jobs

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(text, *arguments):
    """Exit code, stdout and stderr, all as bytes."""
    result = subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text,
        capture_output=True,
        timeout=10,
    )
    return result.returncode, result.stdout, result.stderr


@pytest.mark.parametrize(
    "arguments, line",
    [
        ([], b"error: no command\n"),
        (["nonsense"], b"error: unknown command nonsense\n"),
        (["--help"], b"error: unknown command --help\n"),
        ([""], b"error: unknown command \n"),
        (["nonsense", "more"], b"error: unknown command nonsense\n"),
        (["plan", "a", "b"], b"error: unexpected argument a\n"),
        (["plan", "-h"], b"error: unexpected argument -h\n"),
        (["a\nb"], b"error: unknown command a\\nb\n"),
        ([b"\xff"], b"error: unknown command \xff\n"),
    ],
)
def test_argument_faults_go_before_text_faults(arguments, line):
    assert run(b"?\n", *arguments) == (2, b"", line)


@pytest.mark.parametrize(
    "text, line",
    [
        (b"a 1\n\n  \nb\n", b"error: line 4: no length\n"),
        (b"a 1\r\nb x\r\n", b"error: line 2: bad length x\n"),
        (b"a\xff 1", b"error: line 1: bad name a\xff\n"),
        (b"a 1\nb 0", b"error: line 2: bad length 0\n"),
    ],
)
def test_text_fault_prints_one_line_only(text, line):
    assert run(text, "plan") == (1, b"", line)


@pytest.mark.parametrize(
    "text, message",
    [
        ("_a 1", "line 1: bad name _a"),
        ("-a 1", "line 1: bad name -a"),
        ("a" * 21 + " 1", "line 1: bad name " + "a" * 21),
        ("é 1", "line 1: bad name é"),
        ("a\t1", "line 1: bad name a\t1"),
        ("a\f1", "line 1: bad name a\f1"),
        ("a 1\t", "line 1: bad length 1\t"),
        ("a 000001", "line 1: bad length 000001"),
        ("a 100000", "line 1: bad length 100000"),
        ("a 00000", "line 1: bad length 00000"),
        ("a +1", "line 1: bad length +1"),
        ("a 1_0", "line 1: bad length 1_0"),
        ("a ١", "line 1: bad length ١"),
        ("a 1 b c! d?\nb 1", "line 1: bad name c!"),
        ("a 1 b c!", "line 1: unknown job b"),
        ("a 1 a x y", "line 1: unknown job x"),
        ("a 1 Zz", "line 1: unknown job Zz"),
        ("Build 1\nbuild 2", "line 2: duplicate job build"),
        ("build 1\nBUILD", "line 2: duplicate job BUILD"),
        ("A! 1", "line 1: bad name A!"),
        # The Kelvin sign is not an upper case `k`.
        ("a 1 k\n\u212a 1", "line 1: unknown job k"),
        ("a# 1", "line 1: no length"),
        ("a 1#\nb x#y", "line 2: bad length x"),
        ("# one\n  # two\n\t# three\na", "line 4: no length"),
        ("a 1\t# tab stays", "line 1: bad length 1\t"),
        ("a 1 x\nb", "line 1: unknown job x"),
        ("a 1\na 1 x", "line 2: duplicate job a"),
        ("a x y", "line 1: bad length x"),
        ("a 1 b\nb\t1", "line 1: unknown job b"),
        ("a! x b!", "line 1: bad name a!"),
        ("a x b!", "line 1: bad length x"),
        ("a!", "line 1: bad name a!"),
        ("a 1\na 2", "line 2: duplicate job a"),
        ("a 1\na x b!", "line 2: duplicate job a"),
        ("a 1\na", "line 2: duplicate job a"),
        ("a! 1\na! 1", "line 1: bad name a!"),
        ("a 1\nb\na 1", "line 2: no length"),
    ],
)
def test_first_line_and_leftmost_word_are_reported(text, message):
    with pytest.raises(Fault) as caught:
        parse_jobs(text)
    assert str(caught.value) == message


@pytest.mark.parametrize(
    "text",
    ["a 1 b\nb", "a 1 b\nb x", "a 1 b\nc 1\nb 1\nb 2"],
)
def test_job_on_a_faulty_line_is_not_unknown(text):
    with pytest.raises(Fault) as caught:
        parse_jobs(text)
    assert "unknown" not in str(caught.value)
    assert not str(caught.value).startswith("line 1:")


def test_unknown_job_is_quoted_as_written():
    assert run(b"a 1 zz\n", "plan") == (1, b"", b"error: line 1: unknown job zz\n")


def test_cycle_prints_one_line_only():
    text = b"free 1\na 5 b\nb 5 c a\nc 5 a\n"
    assert run(text, "plan") == (1, b"", b"error: cycle a b a\n")


def test_faulty_line_goes_before_a_cycle():
    assert run(b"a 1 a\nb\n", "plan") == (1, b"", b"error: line 2: no length\n")
