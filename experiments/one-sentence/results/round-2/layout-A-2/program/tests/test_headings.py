import subprocess
import sys
from pathlib import Path

import pytest

from layout import render, shorten

MAIN = Path(__file__).resolve().parent.parent / "main.py"


@pytest.mark.parametrize("line, printed", [
    ("# One title", ["One title", "========="]),
    ("## One title", ["One title", "---------"]),
    ("### One title", ["One title"]),
])
def test_levels(line, printed):
    assert render(line) == printed


def test_title_words_are_separated_by_one_space():
    assert render("#\t  a \t b  ") == ["a b", "==="]


def test_hash_may_be_a_word_of_the_title():
    assert render("### # x #") == ["# x #"]


@pytest.mark.parametrize("line", [
    "#", "# ", "##  \t", "#word", "##word", "#### four", " # indented",
    "\t# indented", "a # b", "#-# x",
])
def test_other_lines_with_hash_are_text(line):
    assert render(f"before\n{line}\nafter") == [
        " ".join(["before", *line.split(), "after"])]


def test_heading_ends_and_starts_paragraphs():
    assert render("a\nb\n### T\nc\nd") == ["a b", "", "T", "", "c d"]


def test_one_empty_line_between_headings_and_around_blank_lines():
    assert render("\n\n# A\n## B\n\n\n### C\n\ntext\n\n") == [
        "A", "=", "", "B", "-", "", "C", "", "text"]


def test_title_of_full_width_is_kept():
    assert render("# " + "x" * 20, 20) == ["x" * 20, "=" * 20]


def test_long_title_is_shortened_and_underlined_as_printed():
    assert render("## " + "x" * 21, 20) == ["x" * 17 + "...", "-" * 20]


def test_long_title_is_not_wrapped():
    assert render("### aaaa bbbb cccc", 10) == ["aaaa bb..."]


@pytest.mark.parametrize("room, shortened", [
    (0, ""), (1, "."), (2, ".."), (3, "..."), (4, "a..."), (5, "ab..."),
    (6, "abcdef"),
])
def test_shorten(room, shortened):
    assert shorten("abcdef", room) == shortened


def test_text_that_fits_a_tiny_room_is_kept():
    assert shorten("ab", 3) == "ab"


def test_command_shortens_to_the_width_option():
    result = subprocess.run(
        [sys.executable, str(MAIN), "render", "--width", "20"],
        input="# " + "y" * 30 + "\r\ntext", capture_output=True, text=True,
    )
    assert (result.returncode, result.stdout) == (
        0, "y" * 17 + "...\n" + "=" * 20 + "\n\ntext\n")
