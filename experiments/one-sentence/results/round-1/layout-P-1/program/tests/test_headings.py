import pytest

from headings import Heading, heading_lines, read_heading


@pytest.mark.parametrize("line, heading", [
    ("# One", Heading(1, "One")),
    ("## One two", Heading(2, "One two")),
    ("###\t One \t two  ", Heading(3, "One two")),
    ("# #", Heading(1, "#")),
    ("# One #", Heading(1, "One #")),
])
def test_heading_lines_are_read(line, heading):
    assert read_heading(line) == heading


@pytest.mark.parametrize("line", [
    "", "  ", "one", "#", "# ", "###  \t", "#One", "#### One", " # One",
    "\t# One", "#-# One", "#a One", "one # two",
])
def test_other_lines_are_ordinary_text(line):
    assert read_heading(line) is None


@pytest.mark.parametrize("level, lines", [
    (1, ["Title", "====="]),
    (2, ["Title", "-----"]),
    (3, ["Title"]),
])
def test_each_level_has_its_look(level, lines):
    assert heading_lines(Heading(level, "Title"), 20) == lines


def test_line_is_as_long_as_the_shortened_title():
    assert heading_lines(Heading(1, "a" * 21), 20) == [
        "a" * 17 + "...",
        "=" * 20,
    ]
