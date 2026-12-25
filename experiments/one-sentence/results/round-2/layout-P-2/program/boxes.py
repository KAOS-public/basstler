"""Draw a box around printed lines."""

from shortening import shorten

# The characters of a box line that are not content: "| " and " |".
SIDES = 4
# The characters of a titled top line that are not title: "+- ", " " and "+".
AROUND_TITLE = 5


def box(title, width, content):
    """Return the content in a box of the width; the title may be empty.

    A line of the content that is wider than the box less its sides, as only a
    verbatim line can be, is kept whole and moves its right side outwards.
    """
    edge = "+" + "-" * (width - 2) + "+"
    middle = [f"| {line.ljust(width - SIDES)} |" for line in content]
    return [top_line(title, width) if title else edge, *middle, edge]


def top_line(title, width):
    """Return the upper edge of a box with the title in it."""
    start = f"+- {shorten(title, width - AROUND_TITLE)} "
    return start.ljust(width - 1, "-") + "+"
