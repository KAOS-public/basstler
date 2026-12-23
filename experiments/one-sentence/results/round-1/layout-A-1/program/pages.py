"""Cut the printed lines into pages with a number at the foot of each."""

from align import align_center

# Taken from each page by the empty line and the line with the number.
FOOT_LINES = 2


def paginate(lines, page_length, width):
    """Return the lines of the pages, each of them page_length lines long.

    Empty lines never start a page; without other lines there is no page.
    """
    room = page_length - FOOT_LINES
    pages = []
    start = next_filled(lines, 0)
    while start < len(lines):
        body = lines[start:start + room]
        pages.append(page_lines(body, len(pages) + 1, room, width))
        start = next_filled(lines, start + room)
    return [line for page in pages for line in page]


def next_filled(lines, start):
    """Return where the next line that is not empty stands, or the end."""
    filled = (at for at in range(start, len(lines)) if lines[at])
    return next(filled, len(lines))


def page_lines(body, number, room, width):
    """Return one page: the body filled up to the room, then the foot."""
    filling = [""] * (room - len(body))
    return [*body, *filling, "", *align_center([f"- {number} -"], width)]
