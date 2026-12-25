"""List the headings of a text, as its table of contents or its outline."""

from typing import NamedTuple

from shortening import shorten

# What stands before a title for each level below the first.
INDENT = " " * 2


class Heading(NamedTuple):
    """A heading: its level, 1 to 3, its full title and its line's number."""

    level: int
    title: str
    line_number: int


def contents_lines(headings, depth, width):
    """Return one line for each heading up to the level given by depth.

    A line that is wider than the width is shortened like a title.
    """
    return [
        shorten(indented_title(heading), width)
        for heading in headings
        if heading.level <= depth
    ]


def outline_lines(headings, width):
    """Return one line for each heading, behind the number of its input line.

    A line that is wider than the width, number included, is shortened.
    """
    return [
        shorten(f"{heading.line_number}: {indented_title(heading)}", width)
        for heading in headings
    ]


def indented_title(heading):
    """Return the title, indented according to the level of the heading."""
    return INDENT * (heading.level - 1) + heading.title
