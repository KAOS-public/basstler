"""Cutting the lines of the output into numbered pages for printing."""

from itertools import count

from align import align_center

# The lines below the text of a page: an empty one and the page number.
FOOT_LINES = 2


def first_filled(lines, start):
    """Return where the first line with text is, from `start` on, or None."""
    return next((at for at in range(start, len(lines)) if lines[at]), None)


def cut_into_texts(lines, room):
    """Yield the lines of text of each page, `room` of them for each.

    No page starts with an empty line; the last one is filled up with them.
    """
    start = first_filled(lines, 0)
    while start is not None:
        text = lines[start:start + room]
        yield text + [""] * (room - len(text))
        start = first_filled(lines, start + room)


def paginate(lines, length, width):
    """Return `lines` as pages of `length` lines, numbered at their foot.

    The page number is centred in `width`.
    """
    texts = cut_into_texts(lines, length - FOOT_LINES)
    return [
        line
        for number, text in zip(count(1), texts)
        for line in [*text, "", *align_center([f"- {number} -"], width)]
    ]
