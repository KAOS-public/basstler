import subprocess
import sys
from pathlib import Path

import pytest

from layout import render

MAIN = Path(__file__).resolve().parent.parent / "main.py"
TEXT = "word " * 100


def run(*arguments, text=TEXT):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text, capture_output=True, text=True,
    )


def assert_error(arguments, message):
    result = run(*arguments)
    assert (result.returncode, result.stdout, result.stderr) == (
        2, message + "\n", "")


def test_render_fills_and_cuts_to_the_given_width():
    assert render("aaaa bbbb " + "c" * 12, 9) == [
        "aaaa bbbb", "c" * 8 + "-", "cccc"]


@pytest.mark.parametrize("width", [20, 60, 61, 200])
def test_width_option_sets_the_width(width):
    result = run("render", "--width", str(width), text="x" * 450)
    assert result.returncode == 0
    assert result.stdout.splitlines() == render("x" * 450, width)
    assert len(result.stdout.splitlines()[0]) == width


def test_width_stays_sixty_without_the_option():
    result = run("render", text="x" * 61)
    assert result.stdout == "x" * 59 + "-\nxx\n"


@pytest.mark.parametrize("value", [
    "19", "201", "0", "020", "+30", "-30", "30.0", " 30", "30 ", "3_0",
    "abc", "--width", "--foo", "\u0663\u0660", "9" * 5000,
])
def test_bad_value(value):
    assert_error(["render", "--width", value],
                 f"error: bad value: --width: {value}")


def test_empty_value():
    assert_error(["render", "--width", ""], "error: bad value: --width:")


def test_missing_value():
    assert_error(["render", "--width"], "error: missing value: --width")


@pytest.mark.parametrize("name", ["--foo", "foo", "--width=30", "30", ""])
def test_unknown_option(name):
    assert_error(["render", name], f"error: unknown option: {name}")


@pytest.mark.parametrize("rest", [["30"], ["bad"], []])
def test_option_given_twice_comes_before_its_value(rest):
    assert_error(["render", "--width", "30", "--width", *rest],
                 "error: option given twice: --width")


@pytest.mark.parametrize("arguments, message", [
    (["--foo", "--width"], "unknown option: --foo"),
    (["--width", "1", "--foo"], "bad value: --width: 1"),
    (["--width", "30", "foo", "--width"], "unknown option: foo"),
])
def test_only_the_first_error_from_the_left(arguments, message):
    assert_error(["render", *arguments], f"error: {message}")


@pytest.mark.parametrize("arguments", [
    ["--width", "30"], ["print", "--foo"], ["--width", "30", "render"],
])
def test_command_is_checked_before_options(arguments):
    assert_error(arguments, "error: usage")


@pytest.mark.parametrize("value, shown", [
    ("3\n0", "3\\n0"), ("\udcff", "\\udcff"),
])
def test_error_stays_one_printable_line(value, shown):
    assert_error(["render", "--width", value],
                 f"error: bad value: --width: {shown}")
