import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(text, *arguments):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text, capture_output=True, text=True,
    )


def rendered(text):
    result = run(text, "render")
    assert result.returncode == 0
    return result.stdout


@pytest.mark.parametrize("arguments", [(), ("print",), ("",), ("Render",)])
def test_usage_error(arguments):
    result = run("text\n", *arguments)
    assert result.returncode == 2
    assert result.stdout == "error: usage\n"


@pytest.mark.parametrize("text", ["", "\n", "  \t \n\n\t\n"])
def test_input_without_words_prints_nothing(text):
    assert rendered(text) == ""


def test_joins_neighbouring_lines_with_single_spaces():
    assert rendered("  one \t two\nthree  \n") == "one two three\n"


def test_last_line_needs_no_line_end():
    assert rendered("one") == "one\n"


def test_one_empty_line_between_paragraphs():
    assert rendered("\n\none\n \t\n\n\ntwo\n\n") == "one\n\ntwo\n"


def test_windows_line_ends():
    assert rendered("one\r\ntwo\r\n\r\nthree\r\n") == "one two\n\nthree\n"


def test_line_of_exactly_sixty_characters():
    first, second = "a" * 30, "b" * 29
    assert rendered(f"{first} {second}") == f"{first} {second}\n"


def test_word_that_would_make_sixty_one_wraps():
    first, second = "a" * 30, "b" * 30
    assert rendered(f"{first} {second}") == f"{first}\n{second}\n"


def test_word_of_sixty_characters_is_not_cut():
    word = "x" * 60
    assert rendered(f"a {word} b") == f"a\n{word}\nb\n"


def test_long_word_starts_new_line_and_is_cut():
    word = "x" * 130
    expected = f"a\n{'x' * 59}-\n{'x' * 59}-\n{'x' * 12} b\n"
    assert rendered(f"a {word} b") == expected


def test_long_word_of_exact_multiple_width():
    full = "x" * 60
    assert rendered(f"{full}{full} b") == f"{'x' * 59}-\n{'x' * 59}-\nxx b\n"


def test_hyphenated_words_are_not_split():
    first, second = "a" * 55, "well-known"
    assert rendered(f"{first} {second}") == f"{first}\n{second}\n"


@pytest.mark.parametrize("width", [20, 60, 99, 100, 200])
def test_chosen_width_limits_lines_and_cuts_words(width):
    first, second = "a" * 10, "b" * (width - 11)
    text = f"{first} {second}\n\n{first} {second}b\n\n{'x' * (width + 1)}"
    result = run(text, "render", "--width", str(width))
    assert result.returncode == 0
    assert result.stdout == (
        f"{first} {second}\n\n{first}\n{second}b\n\n{'x' * (width - 1)}-\nxx\n"
    )


@pytest.mark.parametrize("value", [
    "", "0", "19", "201", "020", "+30", "-30", " 30", "30 ", "3_0", "30.0",
    "abc", "\u0663\u0660", "9" * 5000, "--width", "--foo",
])
def test_bad_width(value):
    expected = f"error: bad value: --width: {value}" if value else (
        "error: bad value: --width:"
    )
    assert_error(("render", "--width", value), expected)


@pytest.mark.parametrize("arguments, message", [
    (("--foo",), "unknown option: --foo"),
    (("foo",), "unknown option: foo"),
    (("",), "unknown option:"),
    (("--width=30",), "unknown option: --width=30"),
    (("--width", "30", "40"), "unknown option: 40"),
    (("--width",), "missing value: --width"),
    (("--width", "30", "--width", "40"), "option given twice: --width"),
    (("--width", "30", "--width"), "option given twice: --width"),
    (("--width", "30", "--width", "1"), "option given twice: --width"),
    (("--width", "1", "--foo"), "bad value: --width: 1"),
    (("--foo", "--width", "1"), "unknown option: --foo"),
])
def test_first_wrong_argument_is_reported(arguments, message):
    assert_error(("render", *arguments), f"error: {message}")


def test_unknown_command_is_reported_before_options():
    assert_error(("print", "--foo"), "error: usage")


def assert_error(arguments, line):
    # Input that is not UTF-8 would fail the program if it were read.
    result = subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=b"\xff", capture_output=True,
    )
    assert result.returncode == 2
    assert result.stdout.decode() == line + "\n"
    assert result.stderr == b""
