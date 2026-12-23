"""Prints boxes."""

from directives import Box
from shorten import shorten


def box_lines(title, content, width):
    """Return the printed lines of a box of the width around the content.

    A line of the content that is longer than the width less Box.margin, as
    only verbatim text can be, stays whole and pushes its right side outwards.
    """
    bottom = "+" + "-" * (width - 2) + "+"
    top = titled_line(title, width) if title else bottom
    sides = (f"| {line.ljust(width - Box.margin)} |" for line in content)
    return [top, *sides, bottom]


def titled_line(title, width):
    """Return the top line of a box that has a title."""
    start = f"+- {shorten(title, width - 5)} "
    return start.ljust(width - 1, "-") + "+"
