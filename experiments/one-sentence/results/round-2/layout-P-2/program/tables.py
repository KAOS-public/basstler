"""Lay out the rows of a table.

A row is a list of cells. A table has as many columns as its longest row has
cells; shorter rows are followed by empty cells. The first row is the head.
"""

import re
from itertools import zip_longest

from shortening import shorten

# What stands between two columns.
GAP = " " * 2
NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def cells_of(line):
    """Return the cells of a row, each with one space between words."""
    return [" ".join(cell.split()) for cell in line.split("|")]


def columns_of(rows):
    """Return the cells of the rows column by column, from the top."""
    return list(zip_longest(*rows, fillvalue=""))


def column_widths(columns, room):
    """Return the width of each column, or None if the room is too small.

    Each column is as wide as its longest cell, at least 1. While they do not
    fit into the room, the widest one, of several the rightmost, gets narrower.
    """
    room_for_cells = room - len(GAP) * (len(columns) - 1)
    if len(columns) > room_for_cells:
        return None
    widths = [max(1, *map(len, column)) for column in columns]
    while sum(widths) > room_for_cells:
        widest = max(reversed(range(len(widths))), key=widths.__getitem__)
        widths[widest] -= 1
    return widths


def table_lines(columns, widths):
    """Return the printed lines: the head, a line of "-" and the other rows.

    A table without rows has no lines. No returned line ends in a space.
    """
    if not columns:
        return []
    fitted = [fit(column, width) for column, width in zip(columns, widths)]
    head, *body = [GAP.join(row).rstrip(" ") for row in zip(*fitted)]
    return [head, GAP.join("-" * width for width in widths), *body]


def fit(column, width):
    """Return the cells of a column, shortened and padded to its width."""
    align = str.rjust if holds_numbers(column[1:]) else str.ljust
    return [align(shorten(cell, width), width) for cell in column]


def holds_numbers(cells):
    """Tell whether there are numbers and otherwise only empty cells."""
    filled = [cell for cell in cells if cell]
    return bool(filled) and all(map(NUMBER.fullmatch, filled))
