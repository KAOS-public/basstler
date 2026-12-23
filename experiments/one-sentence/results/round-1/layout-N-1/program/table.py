"""Lay out the rows of a table in columns."""
import re
from itertools import zip_longest

from errors import TextError
from fill import shorten

# What stands between two columns.
GAP = " " * 2
NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def lay_out_table(table, room):
    """Return the lines of the table, at most room characters wide.

    A table without rows has none. Raise TextError for the line of the table if
    it has too many columns for the room.
    """
    if not table.rows:
        return []
    columns = list(zip_longest(*table.rows, fillvalue=""))
    if total_width([1] * len(columns)) > room:
        raise TextError(table.line_number, "too narrow")
    widths = fit_widths(columns, room)
    aligns = [alignment_of(column[1:]) for column in columns]
    first, *others = [lay_out_row(row, widths, aligns)
                      for row in zip(*columns)]
    underline = GAP.join("-" * width for width in widths)
    return [first, underline, *others]


def total_width(widths):
    return sum(widths) + len(GAP) * (len(widths) - 1)


def fit_widths(columns, room):
    """Return the width of each column; together they must be able to fit.

    While the table is too wide, the widest column, of several the rightmost,
    loses one character.
    """
    widths = [max(1, *map(len, column)) for column in columns]
    while total_width(widths) > room:
        widest = max(range(len(widths)),
                     key=lambda index: (widths[index], index))
        widths[widest] -= 1
    return widths


def alignment_of(cells):
    """Return how a column with these cells below its first one stands."""
    filled = [cell for cell in cells if cell]
    numeric = filled and all(map(NUMBER.fullmatch, filled))
    return str.rjust if numeric else str.ljust


def lay_out_row(row, widths, aligns):
    cells = (align(shorten(cell, width), width)
             for cell, width, align in zip(row, widths, aligns))
    return GAP.join(cells).rstrip()
