"""Cut printed lines into numbered pages of one length."""

from alignment import center

# The lines at the foot of a page: an empty line and the page number.
FOOT_LINES = 2


def paginate(lines, page_length, width):
    """Return the lines of all pages, one page directly after the other.

    No page starts with an empty line, and every page is page_length long.
    Lines that are all empty make no page.
    """
    body_length = page_length - FOOT_LINES
    paged = []
    start = first_filled(lines, 0)
    number = 1
    while start < len(lines):
        body = lines[start:start + body_length]
        paged.extend(page_of(body, number, body_length, width))
        start = first_filled(lines, start + body_length)
        number += 1
    return paged


def first_filled(lines, start):
    """Return the index of the first line from start on that is not empty.

    Without such a line, the result is at least the number of lines.
    """
    while start < len(lines) and not lines[start]:
        start += 1
    return start


def page_of(body, number, body_length, width):
    """Return one page: the body, filled up with empty lines, and the foot."""
    missing = [""] * (body_length - len(body))
    return [*body, *missing, "", *center([f"- {number} -"], width)]
