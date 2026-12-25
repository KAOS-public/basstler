import pytest

from render import render, shorten
from test_render import run


@pytest.mark.parametrize("text, printed", [
    ("# One two", "One two\n=======\n"),
    ("## One two", "One two\n-------\n"),
    ("### One two", "One two\n"),
])
def test_levels(text, printed):
    assert render(text) == printed


def test_title_has_one_space_between_words():
    assert render("#\t  a \t b  ") == "a b\n===\n"


def test_later_hashes_belong_to_the_title():
    assert render("### # a ##") == "# a ##\n"


@pytest.mark.parametrize("line", [
    "#", "##", "### ", "# \t", "#a", "##a b", "#### a", " # a", "\t# a",
    "#-# a", "a # b",
])
def test_other_lines_with_hash_are_text(line):
    assert render(f"x\n{line}\ny") == " ".join(["x", *line.split(), "y"]) + "\n"


def test_heading_ends_paragraph_and_next_line_starts_anew():
    assert render("a\n## T\nb") == "a\n\nT\n-\n\nb\n"


def test_neighbouring_headings_stay_apart():
    assert render("### a\n### a\n# b") == "a\n\na\n\nb\n=\n"


def test_blank_lines_around_heading_give_one_empty_line():
    assert render("\n\na\n\n\n### T\n\n\nb\n\n") == "a\n\nT\n\nb\n"


def test_heading_with_windows_line_ends():
    assert run(["render"], "# T\r\nb\r\n").stdout == b"T\n=\n\nb\n"


@pytest.mark.parametrize("level, below", [("#", "="), ("##", "-"), ("###", "")])
def test_long_title_is_shortened_to_the_width(level, below):
    underline = below * 20 + "\n" if below else ""
    assert render(f"{level} " + "x" * 21, 20) == "x" * 17 + "...\n" + underline


def test_title_that_just_fits_is_kept():
    assert render("### " + "x" * 20, 20) == "x" * 20 + "\n"


def test_long_title_follows_width_option():
    result = run(["render", "--width", "20"], "# " + "word " * 10)
    assert result.stdout == b"word word word wo...\n" + b"=" * 20 + b"\n"


@pytest.mark.parametrize("room, printed", [
    (0, ""), (1, "."), (2, ".."), (3, "..."), (4, "a..."), (5, "ab..."),
    (6, "abcdef"),
])
def test_shorten(room, printed):
    assert shorten("abcdef", room) == printed


@pytest.mark.parametrize("text", ["a", "ab", "abc"])
def test_text_that_fits_a_tiny_room_is_kept(text):
    assert shorten(text, 3) == text
