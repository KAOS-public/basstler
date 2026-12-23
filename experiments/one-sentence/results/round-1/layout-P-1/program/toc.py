"""Prints tables of contents."""

from shorten import shorten

# What a line starts with for each level below the first.
INDENT = " " * 2


def toc_lines(toc, width):
    """Return the printed lines of the table of contents.

    There is one line for each listed heading, shortened if it is longer than
    the width of the place where the table of contents stands.
    """
    return [shorten(indented_title(heading), width)
            for heading in toc.headings
            if heading.level <= toc.deepest]


def indented_title(heading):
    """Return the title, indented according to the level of the heading."""
    return INDENT * (heading.level - 1) + heading.title
