"""The outline: an overview of the headings of a text."""

from fill import WIDTH, split_blocks
from layout import indent, shorten


def outline(text, width=WIDTH):
    """Return one line for each heading of the text, or raise TextError."""
    _, headings = split_blocks(text, width)
    return "".join(outline_line(heading, width) + "\n" for heading in headings)


def outline_line(heading, width):
    """Return the line number and the indented title, fit for the width."""
    start = f"{heading.line_number}: {indent(heading.level)}"
    return shorten(start + heading.title, width)
