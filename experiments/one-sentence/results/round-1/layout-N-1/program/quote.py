"""Mark the lines of quoted text and name its author."""
from fill import shorten

# What stands before every line of a quote, empty ones without its space.
MARK = "> "
# The characters a quote takes from each line of its content.
MARGIN = len(MARK)


def draw_quote(lines, author, width):
    """Return the quote of at most the given width; the lines are MARGIN less.

    An author is named directly below the lines, at the right edge. A quote
    without lines and author has no lines.
    """
    if author:
        lines = [*lines, author_line(author, width - MARGIN)]
    return [f"{MARK}{line}".rstrip() for line in lines]


def author_line(author, room):
    return shorten(f"-- {author}", room).rjust(room)
