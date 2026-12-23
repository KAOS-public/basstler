import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(*arguments, text=""):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text, capture_output=True, text=True, check=False,
    )


def test_render_reads_standard_input():
    result = run("render", text="hello\nworld\n")
    assert (result.returncode, result.stdout) == (0, "hello world\n")


@pytest.mark.parametrize("arguments", [(), ("unknown",), ("",)])
def test_wrong_usage(arguments):
    result = run(*arguments)
    assert (result.returncode, result.stdout) == (2, "error: usage\n")


def test_width_option_sets_the_width():
    words = "a" * 10 + " " + "b" * 10
    result = run("render", "--width", "20", text=words)
    assert result.returncode == 0
    assert result.stdout == "a" * 10 + "\n" + "b" * 10 + "\n"


def test_width_is_60_without_the_option():
    result = run("render", text="x" * 61)
    assert result.stdout == "x" * 59 + "-\nxx\n"


def test_wrong_option_prints_one_line():
    result = run("render", "--width", "12", text="some text")
    assert result.returncode == 2
    assert result.stdout == "error: bad value: --width: 12\n"


def test_wrong_option_is_reported_without_reading_the_text():
    command = [sys.executable, str(MAIN), "render", "--foo"]
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as process:
        # The input stays open, so reading it would never end.
        assert process.wait(timeout=10) == 2
        assert process.stdout.read() == b"error: unknown option: --foo\n"


def test_wrong_command_comes_before_wrong_options():
    result = run("unknown", "--foo")
    assert (result.returncode, result.stdout) == (2, "error: usage\n")


def test_repeats_an_argument_that_is_not_valid_text():
    result = subprocess.run(
        [sys.executable, str(MAIN), "render", b"\xff"],
        capture_output=True, check=False,
    )
    assert (result.returncode, result.stdout) == (
        2, b"error: unknown option: \xff\n")


def test_error_in_the_text_prints_only_its_line():
    result = run("render", text="# Title\n\nsome text\n.foo\nmore\n")
    assert (result.returncode, result.stdout) == (
        1, "line 4: unknown directive: .foo\n")
