import subprocess
import sys
from pathlib import Path

import pytest

from render import render

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(arguments, text=""):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text.encode(),
        capture_output=True,
        check=False,
    )


def test_render_command_reads_stdin():
    result = run(["render"], "hello\nworld\n")
    assert (result.returncode, result.stdout) == (0, b"hello world\n")


def test_windows_line_ends():
    result = run(["render"], "a\r\nb\r\n\r\nc\r\n")
    assert result.stdout == b"a b\n\nc\n"


@pytest.mark.parametrize("arguments", [[], ["print"], [""], ["RENDER"]])
def test_usage_error(arguments):
    result = run(arguments, "text")
    assert (result.returncode, result.stdout) == (2, b"error: usage\n")


@pytest.mark.parametrize("text", ["", "\n", " \t \n\n\t"])
def test_input_without_words_prints_nothing(text):
    assert render(text) == ""


def test_blanks_become_one_space():
    assert render("  a \t  b\t\n\tc  ") == "a b c\n"


def test_paragraphs_are_separated_by_one_empty_line():
    assert render("\n\na\n \t\n\n\nb\n\n") == "a\n\nb\n"


def test_line_of_exactly_60_characters():
    first, second = "a" * 30, "b" * 29
    assert render(f"{first} {second}") == f"{first} {second}\n"


def test_word_that_would_make_61_characters_wraps():
    first, second = "a" * 30, "b" * 30
    assert render(f"{first} {second}") == f"{first}\n{second}\n"


@pytest.mark.parametrize("length, pieces", [
    (60, [60]),
    (61, [59, 2]),
    (119, [59, 60]),
    (120, [59, 59, 2]),
    (150, [59, 59, 32]),
])
def test_long_word_is_cut(length, pieces):
    expected = "-\n".join("x" * piece for piece in pieces) + "\n"
    assert render("x" * length) == expected


def test_long_word_starts_new_line_and_next_words_follow_the_rest():
    text = "hi " + "x" * 70 + " yo"
    expected = "hi\n" + "x" * 59 + "-\n" + "x" * 11 + " yo\n"
    assert render(text) == expected


def test_next_word_does_not_follow_a_full_rest():
    expected = "x" * 59 + "-\n" + "x" * 60 + "\nyo\n"
    assert render("x" * 119 + " yo") == expected


def test_example_of_cut_word():
    text = "see abcdefghijklmnopqrstuvwxyz now"
    expected = "see\nabcdefghijklmnopqrs-\ntuvwxyz now\n"
    assert render(text, 20) == expected


def test_hyphen_of_the_word_is_kept_before_the_added_one():
    text = "x" * 18 + "-yz"
    assert render(text, 20) == "x" * 18 + "--\nyz\n"


@pytest.mark.parametrize("align, rest", [
    ("right", " " * 18 + "xx"),
    ("center", " " * 9 + "xx"),
    ("justify", "xx"),
])
def test_cut_word_is_aligned(align, rest):
    text = f".align {align}\n" + "x" * 21
    assert render(text, 20) == "x" * 19 + "-\n" + rest + "\n"


def test_word_is_cut_to_the_width_of_a_column():
    # Two columns at width 20 are 8 characters wide.
    text = ".columns 2\n" + "a" * 10 + "\n.next\nb\n.end"
    assert render(text, 20) == "a" * 7 + "-   b\naaa\n"
