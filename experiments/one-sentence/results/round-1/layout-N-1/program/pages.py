"""Cut the printed lines into numbered pages."""
from itertools import islice

from align import align_center

# The lines below the text of a page: an empty one and the page number.
FOOT_LENGTH = 2


def paginate(lines, page_length, width):
    """Return the lines as pages of page_length lines, each with its number.

    Lines without text to show give no page.
    """
    bodies = page_bodies(lines, page_length - FOOT_LENGTH)
    return [line for number, body in enumerate(bodies, start=1)
            for line in [*body, *page_foot(number, width)]]


def page_bodies(lines, size):
    """Yield the size lines of text of each page.

    No page starts with an empty line; a page that the lines do not fill ends
    in empty ones.
    """
    remaining = iter(lines)
    # The filter skips the empty lines in front of each page.
    for first in filter(None, remaining):
        body = [first, *islice(remaining, size - 1)]
        yield body + [""] * (size - len(body))


def page_foot(number, width):
    return ["", *align_center([f"- {number} -"], width)]
