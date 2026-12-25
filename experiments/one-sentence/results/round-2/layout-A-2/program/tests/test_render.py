import subprocess
import sys
from pathlib import Path

import pytest

from layout import WIDTH, render

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(*arguments, text=""):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text, capture_output=True, text=True,
    )


def test_width_is_sixty():
    assert WIDTH == 60


def test_joins_lines_and_collapses_blanks():
    assert render("  one \t two\nthree  \n") == ["one two three"]


def test_word_that_exactly_fits_stays_on_the_line():
    first, second = "a" * 29, "b" * 30
    assert render(f"{first} {second}") == [f"{first} {second}"]


def test_word_one_too_long_moves_to_the_next_line():
    first, second = "a" * 30, "b" * 30
    assert render(f"{first} {second}") == [first, second]


def test_word_of_full_width_is_not_cut():
    assert render("x" * 60 + " y") == ["x" * 60, "y"]


def test_long_word_starts_a_new_line_and_is_cut():
    text = "hi " + "x" * 130 + " end"
    assert render(text) == [
        "hi", "x" * 59 + "-", "x" * 59 + "-", "x" * 12 + " end"]


def test_long_word_of_exact_multiple_width():
    assert render("x" * 120 + " y") == ["x" * 59 + "-", "x" * 59 + "-", "xx y"]


def test_blank_lines_separate_paragraphs_with_one_empty_line():
    assert render("\n\na\n \t\n\n\nb\n\n") == ["a", "", "b"]


@pytest.mark.parametrize("text", ["", "\n", "  \t \n\n"])
def test_input_without_words_prints_nothing(text):
    result = run("render", text=text)
    assert (result.returncode, result.stdout) == (0, "")


def test_render_command_reads_stdin():
    result = run("render", text="a\r\nb\n\nc")
    assert (result.returncode, result.stdout) == (0, "a b\n\nc\n")


@pytest.mark.parametrize("arguments", [(), ("print",), ("",)])
def test_missing_or_unknown_command(arguments):
    result = run(*arguments)
    assert (result.returncode, result.stdout) == (2, "error: usage\n")
