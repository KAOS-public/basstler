"""Mark printed lines as a quote."""

from shortening import shorten

# What stands before each line of a quote.
MARK = "> "


def quote(author, room, content):
    """Return the content marked as a quote; the author may be empty.

    The room is the width of the content. An author is named on a line of its
    own at the right edge of the room, shortened if it is wider than that.
    """
    lines = [*content, author_line(author, room)] if author else content
    # An empty line gets the mark without the blank after it.
    return [MARK + line if line else MARK.rstrip() for line in lines]


def author_line(author, room):
    """Return the line that names the author, moved to the right."""
    return shorten(f"-- {author}", room).rjust(room)
