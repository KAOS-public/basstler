import sys

import pytest

from test_render import MAIN, rendered, run

sys.path.insert(0, str(MAIN.parent))

from fill import shorten  # noqa: E402


@pytest.mark.parametrize("line, printed", [
    ("# One", "One\n===\n"),
    ("## Two", "Two\n---\n"),
    ("### Three", "Three\n"),
    ("# \t a \t  b  ", "a b\n===\n"),
    ("#\ta", "a\n=\n"),
    ("# # a #", "# a #\n=====\n"),
])
def test_heading(line, printed):
    assert rendered(line) == printed


@pytest.mark.parametrize("line", [
    "#", "# ", "###\t ", "#a", "#### a", " # a", "\t# a", "a # b",
])
def test_other_lines_with_hash_are_text(line):
    text = " ".join(line.split())
    assert rendered(f"x\n{line}\ny") == " ".join(["x", text, "y"]) + "\n"


def test_heading_ends_and_starts_paragraphs():
    assert rendered("a\n## b\nc") == "a\n\nb\n-\n\nc\n"


def test_neighbouring_equal_headings_stay_apart():
    assert rendered("### a\n### a\n") == "a\n\na\n"


def test_blank_lines_around_heading_give_one_empty_line():
    assert rendered("\n\na\n\n\n# b\n\n\nc\n\n") == "a\n\nb\n=\n\nc\n"


@pytest.mark.parametrize("marks, underline", [
    ("#", "="), ("##", "-"), ("###", None),
])
@pytest.mark.parametrize("length", [20, 21, 50])
def test_long_title_is_shortened(marks, underline, length):
    result = run(f"{marks} {'x' * length}", "render", "--width", "20")
    title = "x" * 20 if length == 20 else "x" * 17 + "..."
    lines = [title] + ([underline * 20] if underline else [])
    assert result.stdout == "".join(line + "\n" for line in lines)


@pytest.mark.parametrize("room, expected", [
    (0, ""), (1, "."), (2, ".."), (3, "..."), (4, "a..."), (5, "ab..."),
    (6, "abcdef"),
])
def test_shorten(room, expected):
    assert shorten("abcdef", room) == expected


def test_text_that_fits_a_small_room_is_kept():
    assert shorten("ab", 2) == "ab"
