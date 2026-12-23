"""Prints the overview of the headings of a text."""

from blocks import read_document
from render import DEFAULT_WIDTH, as_text
from shorten import shorten
from toc import indented_title


def outline(text, width=DEFAULT_WIDTH):
    """Return one line for each heading of the text, each ended by a newline.

    The width is that of the printed form of the text: a text that cannot be
    rendered in it raises the same TextError here.
    """
    headings = read_document(text, width).headings
    return as_text(outline_line(number, heading, width)
                   for number, heading in headings)


def outline_line(line_number, heading, width):
    """Return the printed line of the heading, at most as long as the width."""
    return shorten(f"{line_number}: {indented_title(heading)}", width)
