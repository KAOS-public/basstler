"""Cuts the laid out lines into numbered pages for printing."""

from itertools import count, dropwhile

from alignment import center

# The lines at the foot of each page: an empty one and the page number.
FOOT_LENGTH = 2


def paginate(lines, page_length, width):
    """Return the lines cut into pages of page_length lines each.

    No page starts with an empty line, so lines that are all empty give no page.
    """
    room = page_length - FOOT_LENGTH
    printed = []
    rest = without_leading_empty(lines)
    for page_number in count(1):
        if not rest:
            return printed
        printed += page(rest[:room], page_number, room, width)
        rest = without_leading_empty(rest[room:])


def without_leading_empty(lines):
    return list(dropwhile(lambda line: not line, lines))


def page(body, page_number, room, width):
    """Return the body, filled up with empty lines to the room, and the foot."""
    filling = [""] * (room - len(body))
    foot = ["", *center([f"- {page_number} -"], width)]
    return body + filling + foot
