import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(text, *arguments):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text.encode("ascii"),
        capture_output=True,
    )


def render(text, *options):
    result = run(text, "render", *options)
    assert result.returncode == 0
    return result.stdout.decode("ascii").replace("\r\n", "\n")


@pytest.mark.parametrize("arguments", [(), ("draw",), ("Render",), ("",)])
def test_usage_error(arguments):
    assert_error(arguments, "error: usage")


@pytest.mark.parametrize("text", ["", "\n\n", "  \t \n\t\n"])
def test_input_without_words_prints_nothing(text):
    assert render(text) == ""


def test_lines_and_blanks_are_joined_with_one_space():
    assert render("  one \t two  \nthree\t\n") == "one two three\n"


def test_missing_final_line_end():
    assert render("one") == "one\n"


def test_windows_line_ends():
    assert render("one\r\ntwo\r\n\r\nthree\r\n") == "one two\n\nthree\n"


def test_paragraphs_are_separated_by_one_empty_line():
    assert render("\n\none\n \t\n\n\ntwo\n\n") == "one\n\ntwo\n"


def test_line_of_exactly_the_width():
    first, second = "a" * 29, "b" * 30
    assert render(f"{first} {second}") == f"{first} {second}\n"


def test_line_one_over_the_width_wraps():
    first, second = "a" * 30, "b" * 30
    assert render(f"{first} {second}") == f"{first}\n{second}\n"


def test_word_of_exactly_the_width_is_not_cut():
    word = "a" * 60
    assert render(f"x {word} y") == f"x\n{word}\ny\n"


def test_long_word_starts_a_new_line_and_next_words_follow():
    word = "a" * 60 + "b" * 60 + "ccc"
    expected = ["x", "a" * 59 + "-", "a" + "b" * 58 + "-", "bbccc y"]
    assert render(f"x {word} y").splitlines() == expected


def test_long_word_of_twice_the_width():
    assert render("a" * 120 + " y").splitlines() == [
        "a" * 59 + "-", "a" * 59 + "-", "aa y"
    ]


def test_example_of_a_cut_word():
    printed = render("see abcdefghijklmnopqrstuvwxyz now", "--width", "20")
    assert printed == "see\nabcdefghijklmnopqrs-\ntuvwxyz now\n"


@pytest.mark.parametrize("length, pieces", [
    (21, ["a" * 19 + "-", "aa"]),
    # What is left fills the line exactly and is not cut again.
    (39, ["a" * 19 + "-", "a" * 20]),
    (40, ["a" * 19 + "-", "a" * 19 + "-", "aa"]),
])
def test_rest_of_a_cut_word(length, pieces):
    assert render("a" * length, "--width", "20").splitlines() == pieces


def test_hyphen_of_the_word_stays_before_the_added_one():
    word = "a" * 18 + "-" + "b" * 5
    printed = render(word, "--width", "20")
    assert printed == "a" * 18 + "--\nbbbbb\n"


def assert_error(arguments, line):
    result = run("text", *arguments)
    assert result.returncode == 2
    assert result.stdout.decode().splitlines() == [line]


@pytest.mark.parametrize("width", [20, 33, 60, 200])
def test_width_sets_where_lines_wrap(width):
    first, second = "a" * 9, "b" * (width - 10)
    options = ("--width", str(width))
    assert render(f"{first} {second}", *options) == f"{first} {second}\n"
    assert render(f"{first} {second}b", *options) == f"{first}\n{second}b\n"


def test_width_cuts_long_words():
    lines = render("a" * 45, "--width", "20").splitlines()
    assert lines == ["a" * 19 + "-", "a" * 19 + "-", "a" * 7]


@pytest.mark.parametrize(
    "value",
    ["19", "201", "0", "020", "+30", "-30", " 30", "30 ", "3_0",
     "30.0", "\u0663\u0660", "abc", "--width", "--foo", "9" * 5000],
)
def test_bad_width(value):
    result = run("text", "render", "--width", value)
    assert result.returncode == 2
    expected = f"error: bad value: --width: {value}\n"
    assert result.stdout == expected.encode()


@pytest.mark.parametrize(
    "value, shown", [("30\n", "30\\n"), ("3\r\n0", "3\\r\\n0")]
)
def test_line_breaks_do_not_split_the_error_line(value, shown):
    assert_error(("render", "--width", value), f"error: bad value: --width: {shown}")


def test_empty_width():
    assert_error(("render", "--width", ""), "error: bad value: --width:")


def test_argument_that_is_not_valid_text_is_echoed_as_given():
    result = run("text", "render", b"\xff")
    assert result.returncode == 2
    assert result.stdout == b"error: unknown option: \xff\n"


@pytest.mark.parametrize(
    "options, message",
    [
        (["--foo"], "unknown option: --foo"),
        (["foo"], "unknown option: foo"),
        (["--width=30"], "unknown option: --width=30"),
        (["--width"], "missing value: --width"),
        (["--width", "30", "--width"], "option given twice: --width"),
        (["--width", "30", "--width", "x"], "option given twice: --width"),
        (["--width", "30", "x"], "unknown option: x"),
        (["--width", "12", "--foo"], "bad value: --width: 12"),
        (["--foo", "--width", "12"], "unknown option: --foo"),
        (["--width", "x", "--width"], "bad value: --width: x"),
    ],
)
def test_first_wrong_argument_is_reported(options, message):
    assert_error(("render", *options), f"error: {message}")


@pytest.mark.parametrize("arguments", [("--width", "30", "render"), ("draw", "--foo")])
def test_command_is_checked_before_options(arguments):
    assert_error(arguments, "error: usage")


def test_errors_are_reported_without_reading_the_text():
    with subprocess.Popen(
        [sys.executable, str(MAIN), "render", "--foo"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as process:
        # The input stays open, so reading it would never end.
        assert process.wait(timeout=10) == 2
