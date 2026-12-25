import subprocess
import sys
from pathlib import Path

import pytest

from alignment import stretch
from layout import render

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_justify_example():
    assert render(".align justify\naa bb cc dd ee ffffffff", 20) == [
        "aa   bb   cc  dd  ee", "ffffffff"]


@pytest.mark.parametrize("line, stretched", [
    ("a b", "a        b"),
    ("a b c", "a    b   c"),
    ("a b c d", "a  b  c  d"),
    ("a b c d e", "a  b c d e"),
    ("abcdefghij", "abcdefghij"),
    ("abcd efghi", "abcd efghi"),
    ("word", "word"),
])
def test_stretch(line, stretched):
    assert stretch(line, 10) == stretched


def test_justify_keeps_the_last_line_and_a_single_word():
    assert render(".align justify\n" + "a" * 15 + " bbbbbbbbbb c d", 20) == [
        "a" * 15, "bbbbbbbbbb c d"]


def test_justify_takes_all_lines_of_the_input_as_one_paragraph():
    assert render(".align justify\naaaa\nbbbb\ncccccccc", 10) == [
        "aaaa  bbbb", "cccccccc"]


def test_right_ends_every_line_at_the_edge():
    assert render(".align right\naaaaaaa bb", 8) == [" aaaaaaa", "      bb"]


@pytest.mark.parametrize("word, indent", [
    ("abcd", 3), ("abc", 3), ("abcde", 2), ("abcdefghi", 0),
    ("abcdefghij", 0),
])
def test_center_puts_the_smaller_half_left(word, indent):
    assert render(f".align center\n{word}", 10) == [" " * indent + word]


def test_alignment_holds_until_the_next_one():
    text = "a\n.align right\nb\n\nc\n.align left\nd"
    assert render(text, 5) == [
        "a", "", "    b", "", "    c", "", "d"]


def test_only_paragraphs_are_aligned():
    text = ".align right\n# T\n- i\n.rule\np"
    assert render(text, 10) == [
        "T", "=", "", "- i", "", "-" * 10, "", " " * 9 + "p"]


def test_paragraph_before_a_list_is_aligned_but_not_the_list():
    assert render(".align right\np\n- i", 10) == [" " * 9 + "p", "", "- i"]


def test_align_prints_nothing():
    assert render(".align center\n.align justify") == []


@pytest.mark.parametrize("line", [
    ".align", ".align middle", ".align Left", ".align left right",
])
def test_bad_argument(line):
    result = subprocess.run(
        [sys.executable, str(MAIN), "render"],
        input=f"text\n{line}", capture_output=True, text=True,
    )
    assert (result.returncode, result.stdout) == (
        1, "line 2: bad argument: .align\n")
