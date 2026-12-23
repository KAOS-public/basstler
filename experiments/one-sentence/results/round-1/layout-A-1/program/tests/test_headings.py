import sys
from pathlib import Path

import pytest

from test_render import render

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fill import shorten  # noqa: E402


@pytest.mark.parametrize(
    "line, printed",
    [
        ("# A title", "A title\n=======\n"),
        ("## A title", "A title\n-------\n"),
        ("### A title", "A title\n"),
        ("#\t A \t  title \t", "A title\n=======\n"),
        ("# #", "#\n=\n"),
        ("## Title ##", "Title ##\n--------\n"),
    ],
)
def test_heading(line, printed):
    assert render(line) == printed


@pytest.mark.parametrize(
    "line",
    ["#title", "#### title", "#", "##", "### \t ", " # title", "\t# title",
     "a # title", "#-title"],
)
def test_other_lines_with_hash_are_ordinary_text(line):
    expected = " ".join(["before", *line.split(), "after"]) + "\n"
    assert render(f"before\n{line}\nafter") == expected


def test_heading_ends_paragraph_and_next_line_starts_anew():
    assert render("one\n# Two\nthree") == "one\n\nTwo\n===\n\nthree\n"


def test_neighbouring_headings():
    assert render("# a\n## b\n### c") == "a\n=\n\nb\n-\n\nc\n"


def test_empty_lines_around_a_heading_give_one_empty_line():
    text = "\n\none\n\n\n### two\n \t\n\nthree\n\n"
    assert render(text) == "one\n\ntwo\n\nthree\n"


def test_title_of_exactly_the_width():
    title = "a" * 9 + " " + "b" * 10
    assert render(f"# {title}", "--width", "20") == f"{title}\n{'=' * 20}\n"


@pytest.mark.parametrize(
    "marks, underline", [("#", "=" * 20), ("##", "-" * 20), ("###", None)]
)
def test_long_title_is_shortened(marks, underline):
    expected = ["a" * 17 + "..."] + ([underline] if underline else [])
    printed = render(f"{marks} {'a' * 21}", "--width", "20")
    assert printed.splitlines() == expected


def test_long_title_uses_default_width():
    assert render("### " + "a" * 61) == "a" * 57 + "...\n"


@pytest.mark.parametrize(
    "room, expected",
    [(6, "abcdef"), (5, "ab..."), (4, "a..."), (3, "..."), (2, ".."),
     (1, "."), (0, "")],
)
def test_shorten(room, expected):
    assert shorten("abcdef", room) == expected


@pytest.mark.parametrize("room", [1, 2, 3])
def test_text_that_fits_a_small_room_is_kept(room):
    assert shorten("abc"[:room], room) == "abc"[:room]
