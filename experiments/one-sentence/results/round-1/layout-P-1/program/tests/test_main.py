import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(*arguments, text=""):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text,
        capture_output=True,
        text=True,
    )


def test_render_prints_filled_paragraphs():
    text = "word " * 13 + "\n\n\n  last\tone  \n"
    result = run("render", text=text)
    assert result.returncode == 0
    assert result.stdout == " ".join(["word"] * 12) + "\nword\n\nlast one\n"


def test_lines_hold_at_most_sixty_characters():
    result = run("render", text="a" * 29 + " " + "b" * 30 + " " + "c" * 61)
    assert result.stdout == (
        "a" * 29 + " " + "b" * 30 + "\n" + "c" * 59 + "-\ncc\n"
    )


@pytest.mark.parametrize("text", ["", "  \n\t\n"])
def test_input_without_words_prints_nothing(text):
    result = run("render", text=text)
    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize("arguments", [(), ("print",), ("",), ("Render",)])
def test_missing_or_unknown_command_is_a_usage_error(arguments):
    result = run(*arguments, text="ignored")
    assert (result.returncode, result.stdout) == (2, "error: usage\n")


@pytest.mark.parametrize("width", [20, 60, 200])
def test_width_sets_the_width_of_the_output(width):
    text = "a" * (width - 2) + " b " + "c" * (width + 1)
    result = run("render", "--width", str(width), text=text)
    assert result.returncode == 0
    assert result.stdout == (
        "a" * (width - 2) + " b\n" + "c" * (width - 1) + "-\ncc\n"
    )


@pytest.mark.parametrize("arguments, message", [
    (("--width", "12"), "error: bad value: --width: 12"),
    (("--width", ""), "error: bad value: --width:"),
    (("--width",), "error: missing value: --width"),
    (("foo",), "error: unknown option: foo"),
    (("--width", "20", "--width"), "error: option given twice: --width"),
])
def test_wrong_option_is_reported_in_one_line(arguments, message):
    result = run("render", *arguments, text="ignored")
    assert (result.returncode, result.stdout) == (2, message + "\n")
    assert result.stderr == ""


@pytest.mark.parametrize("arguments", [
    ("print", "--foo"), ("--width", "30", "render"), ("--width",),
])
def test_command_is_checked_before_the_options(arguments):
    result = run(*arguments)
    assert (result.returncode, result.stdout) == (2, "error: usage\n")


def test_arguments_are_checked_before_the_text_is_read():
    result = subprocess.run(
        [sys.executable, str(MAIN), "render", "--foo"],
        input=b"\xff\xfe",
        capture_output=True,
    )
    assert (result.returncode, result.stdout) == (
        2, b"error: unknown option: --foo\n"
    )


def test_argument_that_is_not_valid_text_is_printed_as_given():
    result = subprocess.run(
        [sys.executable, str(MAIN), "render", "--width", b"\xff"],
        capture_output=True,
    )
    assert (result.returncode, result.stdout) == (
        2, b"error: bad value: --width: \xff\n"
    )


def test_headings_are_printed_with_one_empty_line_around_them():
    text = "intro\n# First  part\n\n\n## Second\n### Third\ntext\n#### no\n"
    result = run("render", text=text)
    assert result.stdout == (
        "intro\n\nFirst part\n==========\n\nSecond\n------\n\n"
        "Third\n\ntext #### no\n"
    )


@pytest.mark.parametrize("length, title", [
    (20, "a" * 20),
    (21, "a" * 17 + "..."),
])
def test_long_title_is_shortened_to_the_width(length, title):
    result = run("render", "--width", "20", text="# " + "a" * length)
    assert result.stdout == title + "\n" + "=" * 20 + "\n"


@pytest.mark.parametrize("arguments, width", [((), 60), (("--width", "20"), 20)])
def test_rule_is_a_part_as_wide_as_the_output(arguments, width):
    result = run("render", *arguments, text="one\n.rule\ntwo\n")
    assert (result.returncode, result.stdout) == (
        0, "one\n\n" + "-" * width + "\n\ntwo\n"
    )


def test_neighbouring_rules_at_the_ends_have_one_empty_line_between():
    result = run("render", "--width", "20", text="\n.rule\n\n.rule\n\n")
    assert result.stdout == "-" * 20 + "\n\n" + "-" * 20 + "\n"


@pytest.mark.parametrize("text, message", [
    ("# Title\ntext\n.foo\n", "line 3: unknown directive: .foo"),
    ("\n\n.rule  now\n.foo\n", "line 3: bad argument: .rule"),
])
def test_wrong_text_prints_only_its_error(text, message):
    result = run("render", text=text)
    assert (result.returncode, result.stdout, result.stderr) == (
        1, message + "\n", ""
    )


def test_list_is_printed_as_in_the_requirement():
    result = run("render", text="- one\ngoes on\n  - two\n")
    assert (result.returncode, result.stdout) == (
        0, "- one goes on\n  - two\n"
    )


def test_list_is_one_part_of_the_output():
    text = "intro\n- one two three four five\n    - six\n\n- seven\n# End"
    result = run("render", "--width", "20", text=text)
    assert result.stdout == (
        "intro\n\n- one two three four\n  five\n    - six\n\n- seven\n\n"
        "End\n===\n"
    )
