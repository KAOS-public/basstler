import subprocess
import sys

import pytest

from test_plan import MAIN, run


@pytest.mark.parametrize(
    "arguments, fault",
    [
        ((), "no command"),
        (("unknown",), "unknown command unknown"),
        (("Plan", "extra"), "unknown command Plan"),
        (("",), "unknown command "),
        (("plan", "extra"), "unexpected argument extra"),
        (("plan", "plan", "more"), "unexpected argument plan"),
        (("--workers", "2"), "unknown command --workers"),
        (("plan", "--other"), "unknown option --other"),
        (("plan", "--other", "1"), "unknown option --other"),
        (("plan", "--"), "unknown option --"),
        (("plan", "--workers=2"), "unknown option --workers=2"),
        (("plan", "--Workers", "2"), "unknown option --Workers"),
        (("plan", "-workers", "2"), "unexpected argument -workers"),
        (("plan", "--workers"), "missing value for --workers"),
        (("plan", "--workers", "2", "x"), "unexpected argument x"),
        (("plan", "--workers", "2", "--workers"), "repeated option --workers"),
        (("plan", "--workers", "2", "--workers", "0"),
         "repeated option --workers"),
        # The leftmost fault.
        (("plan", "--workers", "0", "--workers"), "bad value for --workers"),
        (("plan", "--workers", "0", "--other"), "bad value for --workers"),
        (("plan", "--other", "--workers", "0"), "unknown option --other"),
        (("plan", "x", "--workers"), "unexpected argument x"),
        # A value may look like anything.
        (("plan", "--workers", "--other"), "bad value for --workers"),
        (("plan", "--workers", "--workers"), "bad value for --workers"),
    ],
)
@pytest.mark.parametrize("text", ["a 1\n", "a\n"])
def test_argument_fault(text, arguments, fault):
    assert_argument_fault(text, arguments, fault)


def assert_argument_fault(text, arguments, fault):
    result = run(text, *arguments)

    assert (result.returncode, result.stdout, result.stderr) == (
        2, "", f"error: {fault}\n")


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a.b 1", "line 1: bad name a.b"),
        ("é 1", "line 1: bad name é"),
        ("abcdefghijklmnopqrstu 1", "line 1: bad name abcdefghijklmnopqrstu"),
        ("a 1 a c! d?", "line 1: bad name c!"),
        ("a 1\na 2", "line 2: duplicate job a"),
        ("a! 1\na! 1", "line 1: bad name a!"),
        ("a", "line 1: no length"),
        ("a!", "line 1: bad name a!"),
        ("a 1\na", "line 2: duplicate job a"),
        ("a 0", "line 1: bad length 0"),
        ("a 000", "line 1: bad length 000"),
        ("a 100000", "line 1: bad length 100000"),
        ("a -1", "line 1: bad length -1"),
        ("a +1", "line 1: bad length +1"),
        ("a 1_0", "line 1: bad length 1_0"),
        ("a 1.5", "line 1: bad length 1.5"),
        ("a ٣", "line 1: bad length ٣"),
        ("a x b!", "line 1: bad length x"),
        ("a! x", "line 1: bad name a!"),
        ("a 1\na x b!", "line 2: duplicate job a"),
        ("\n  \na 1\n\nb x\nc", "line 5: bad length x"),
        ("a 1\r\n\r\nb\r\n", "line 3: no length"),
        ("a 1\x0c\nb", "line 2: no length"),
        ("a 1 missing\nb", "line 1: unknown job missing"),
        ("a 1 a\nb", "line 2: no length"),
    ],
)
def test_text_fault(text, fault):
    assert_fault(text, fault)


def assert_fault(text, fault, command="plan", *options):
    result = run(text, command, *options)

    assert (result.returncode, result.stdout, result.stderr) == (
        1, "", f"error: {fault}\n")


@pytest.mark.parametrize("length", ["9" * 5000, "0" * 5000])
def test_very_long_bad_length(length):
    result = run(f"a {length}", "plan")

    assert result.stderr == f"error: line 1: bad length {length}\n"


def test_bytes_that_are_not_text_are_quoted_as_written():
    result = subprocess.run(
        [sys.executable, str(MAIN), "plan"],
        input=b"a\xff 1\n", capture_output=True, timeout=30)

    assert (result.returncode, result.stdout, result.stderr) == (
        1, b"", b"error: line 1: bad name a\xff\n")
