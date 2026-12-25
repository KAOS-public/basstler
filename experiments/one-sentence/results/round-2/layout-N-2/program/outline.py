"""The overview of the headings of a text."""

from fill import shorten
from render import DEFAULT_WIDTH, join_parts, read_text


def outline(text, width=DEFAULT_WIDTH):
    """Return one line for each heading of `text`, with its line number.

    It is empty or ends in a line end. A TextError is raised for the same texts
    as by `render` at this width.
    """
    nesting, _ = read_text(text, width)
    lines = [
        shorten(f"{heading.line_number}: {heading.entry}", width)
        for heading in nesting.headings
    ]
    return join_parts([lines])
