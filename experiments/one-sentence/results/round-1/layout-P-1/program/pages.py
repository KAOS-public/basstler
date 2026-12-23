"""Cuts the printed lines into pages for printing."""

from itertools import islice

from align import align_center

# The lines at the end of a page: an empty one and the one with its number.
FOOT_LENGTH = 2


def paged_lines(lines, page_length, width):
    """Return the lines cut into pages of page_length lines each.

    Every page ends with its number, centred in the width.
    """
    room = page_length - FOOT_LENGTH
    paged = []
    for number, content in enumerate(page_contents(lines, room), start=1):
        # Only the last page can have too few lines.
        paged.extend(content + [""] * (room - len(content)))
        paged.extend(["", *align_center([f"- {number} -"], width)])
    return paged


def page_contents(lines, room):
    """Yield the next room lines for each page, the last page maybe fewer.

    No page starts with an empty line: such lines are left out.
    """
    remaining = iter(lines)
    for line in remaining:
        if line:
            yield [line, *islice(remaining, room - 1)]
