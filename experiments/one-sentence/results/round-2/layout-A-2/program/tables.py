"""The block ".table": rows of cells, printed as columns."""

import re
from functools import partial
from itertools import zip_longest

from shortening import shorten

# What stands between two columns of a table.
GAP = " " * 2
NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def table(argument, width):
    """Return the room and frame of a table; it takes no argument.

    Its lines are the rows, and blank lines, which are dropped.
    """
    return None if argument else (width, partial(draw_table, width), 1)


def draw_table(room, lines):
    """Return the printed table, or None if it cannot be made to fit."""
    rows = [cells(line) for line in lines if line.strip()]
    if not rows:
        return []
    # Short rows get empty cells here.
    columns = list(zip_longest(*rows, fillvalue=""))
    widths = fitted([max(1, *map(len, column)) for column in columns], room)
    if widths is None:
        return None
    sides = [side(column[1:]) for column in columns]
    head, *body = zip(*columns)
    dashes = ["-" * width for width in widths]
    return [printed_row(row, widths, sides) for row in (head, dashes, *body)]


def cells(line):
    return [" ".join(cell.split()) for cell in line.split("|")]


def fitted(widths, room):
    """Return the column widths, narrowed until the table fits into the room.

    Each step takes one character from the widest column, the rightmost of
    several. Returns None if the table is too wide even with all 1 wide.
    """
    gaps = len(GAP) * (len(widths) - 1)
    if len(widths) + gaps > room:
        return None
    narrowed = list(widths)
    while sum(narrowed) + gaps > room:
        widest = max(reversed(range(len(narrowed))), key=narrowed.__getitem__)
        narrowed[widest] -= 1
    return narrowed


def side(below):
    """Return how to pad a column, judged by the cells below its first one."""
    filled = [cell for cell in below if cell]
    numeric = filled and all(map(NUMBER.fullmatch, filled))
    return str.rjust if numeric else str.ljust


def printed_row(row, widths, sides):
    padded = (pad(shorten(cell, width), width)
              for cell, width, pad in zip(row, widths, sides))
    return GAP.join(padded).rstrip()
