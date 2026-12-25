"""Tables: a block of rows, printed in columns that are as wide as needed."""

import re
from dataclasses import dataclass
from itertools import zip_longest
from typing import ClassVar

from blocks import Unframed
from fill import shorten

CELL_SEPARATOR = "|"
# The spaces between two columns of a table.
CELL_GAP = 2
# Digits, optionally `-` before and `.` with digits after.
NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def split_cells(line):
    """Return the cells of a row, one space between the words of each."""
    return [" ".join(cell.split()) for cell in line.split(CELL_SEPARATOR)]


def table_width(column_widths):
    return sum(column_widths) + CELL_GAP * (len(column_widths) - 1)


def fit_widths(widths, room):
    """Narrow the widest column, the rightmost of several, until all fit.

    They have to fit when each is 1 wide.
    """
    widths = list(widths)
    while table_width(widths) > room:
        widest = max(range(len(widths)), key=lambda at: (widths[at], at))
        widths[widest] -= 1
    return widths


def is_number_column(cells):
    """Tell whether there are only numbers and empty cells, one number at least.
    """
    filled = [cell for cell in cells if cell]
    return bool(filled) and all(map(NUMBER.fullmatch, filled))


def lay_out_column(cells, width):
    """Return the lines of one column: its first cell, a line, the others."""
    align = str.rjust if is_number_column(cells[1:]) else str.ljust
    first, *others = [align(shorten(cell, width), width) for cell in cells]
    return [first, "-" * width, *others]


@dataclass
class TableRows:
    """The rows of a table, kept by column; short rows have empty cells."""

    columns: list

    def fits(self, room):
        return table_width([1] * len(self.columns)) <= room

    def printed(self, width):
        widest = [max(1, *map(len, cells)) for cells in self.columns]
        columns = map(lay_out_column, self.columns, fit_widths(widest, width))
        gap = " " * CELL_GAP
        return [gap.join(row).rstrip(" ") for row in zip(*columns)]


@dataclass
class Table(Unframed):
    """Its only part, if it has lines, is their TableRows."""

    directive: ClassVar[str] = ".table"

    def fits(self, width):
        return all(rows.fits(width) for rows in self.parts)


def read_rows(lines):
    """Return the rows in the lines of a table; blank lines are no rows."""
    rows = [split_cells(line) for line in lines if line.strip(" \t")]
    return TableRows(list(zip_longest(*rows, fillvalue="")))
