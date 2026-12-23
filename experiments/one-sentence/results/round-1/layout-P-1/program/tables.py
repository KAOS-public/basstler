"""Reads and prints tables.

A row is the list of its cells. A row may have fewer cells than others; the
cells that it lacks at its end are empty.
"""

import re
from itertools import zip_longest

from directives import Table
from raw_lines import lines_to_end
from shorten import shorten

SEPARATOR = "|"
# The spaces between two columns.
GAP = " " * 2
NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def read_table_rows(numbered_lines, opening_number, put_in):
    """Return the rows of the lines up to the closing .end.

    Every line is handed with its number to put_in, which puts the values of
    names into it, before it is looked at. Blank lines are no rows.
    """
    lines = lines_to_end(numbered_lines, opening_number, Table.name, put_in)
    return [split_cells(line) for line in lines if line]


def split_cells(line):
    """Return the cells of the row, with single spaces between their words."""
    return [" ".join(cell.split()) for cell in line.split(SEPARATOR)]


def table_columns(rows):
    """Return the cells of each column from the top, all equally many."""
    return list(zip_longest(*rows, fillvalue=""))


def table_width(widths):
    return sum(widths) + len(GAP) * (len(widths) - 1)


def column_widths(rows, room):
    """Return the width of each column, or None if the room is too small.

    While the table is wider than the room, the widest column gets narrower by
    one character; of several widest ones, the rightmost does.
    """
    widths = [max(1, *map(len, column)) for column in table_columns(rows)]
    if table_width([1] * len(widths)) > room:
        return None
    while table_width(widths) > room:
        widest = max(reversed(range(len(widths))), key=widths.__getitem__)
        widths[widest] -= 1
    return widths


def stands_right(cells):
    """Tell whether a column with these cells below its first stands right."""
    filled = [cell for cell in cells if cell]
    return bool(filled) and all(map(NUMBER.fullmatch, filled))


def row_line(cells, widths, rights):
    """Return the printed line of a row that has a cell for every column."""
    placed = []
    for cell, width, right in zip(cells, widths, rights):
        place = str.rjust if right else str.ljust
        placed.append(place(shorten(cell, width), width))
    return GAP.join(placed).rstrip()


def table_lines(rows, room):
    """Return the printed lines of the table, which has to fit in the room."""
    if not rows:
        return []
    widths = column_widths(rows, room)
    columns = table_columns(rows)
    rights = [stands_right(column[1:]) for column in columns]
    first, *others = [row_line(cells, widths, rights)
                      for cells in zip(*columns)]
    dashes = GAP.join("-" * width for width in widths)
    return [first, dashes, *others]
