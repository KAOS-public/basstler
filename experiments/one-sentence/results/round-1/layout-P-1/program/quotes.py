"""Prints quotes."""

from directives import Quote
from shorten import shorten

# What every line of a quote starts with; an empty line gets only the sign.
SIGN = ">"
# What stands before the name of the author.
DASHES = "-- "


def quote_lines(author, content, width):
    """Return the printed lines of a quote in a room of the width.

    The content is given by its lines. A line of it that is longer than the
    width less Quote.margin, as only verbatim text can be, stays whole.
    """
    if author:
        content = [*content, author_line(author, width - Quote.margin)]
    return [f"{SIGN} {line}" if line else SIGN for line in content]


def author_line(author, room):
    """Return the line that names the author at the right edge of the room."""
    return (DASHES + shorten(author, room - len(DASHES))).rjust(room)
