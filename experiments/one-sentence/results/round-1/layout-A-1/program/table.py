"""The table: a block of rows whose cells stand in columns."""

import re
from dataclasses import dataclass, field
from itertools import zip_longest

from layout import BLANKS, shorten

SEPARATOR = "|"
# The spaces between two neighbouring columns.
GAP = " " * 2
BLANK_RUN = re.compile(f"[{BLANKS}]+")
NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def split_cells(line):
    """Return the cells of a row, with single spaces between their words."""
    return [
        BLANK_RUN.sub(" ", cell.strip(BLANKS))
        for cell in line.split(SEPARATOR)
    ]


@dataclass
class Table:
    # The cells of each row.
    content: list = field(default_factory=list)
    name = ".table"

    def inner_width(self, width):
        """Return the room of the table."""
        return width

    def add_line(self, line):
        """Keep the line as a row, unless it is blank."""
        if line.strip(BLANKS):
            self.content.append(split_cells(line))

    def columns(self):
        """Return the cells by column; short rows are filled with empty ones."""
        return list(zip_longest(*self.content, fillvalue=""))

    def fits(self, width):
        return column_widths(self.columns(), width) is not None

    def lines(self, width):
        if not self.content:
            return []
        columns = self.columns()
        widths = column_widths(columns, width)
        set_columns = map(set_column, columns, widths)
        first, *others = [join_row(row) for row in zip(*set_columns)]
        rule = join_row("-" * column_width for column_width in widths)
        return [first, rule, *others]


def column_widths(columns, room):
    """Return the widths that make the table fit the room, or None."""
    widths = [max(1, *map(len, column)) for column in columns]
    while table_width(widths) > room:
        widest = max(widths)
        if widest == 1:
            return None
        widths[rightmost_position(widths, widest)] -= 1
    return widths


def table_width(widths):
    return sum(widths) + len(GAP) * (len(widths) - 1)


def rightmost_position(values, wanted):
    return len(values) - 1 - values[::-1].index(wanted)


def holds_numbers(cells):
    """Tell whether there are numbers and, apart from them, only empty cells."""
    filled = [cell for cell in cells if cell]
    return bool(filled) and all(map(NUMBER.fullmatch, filled))


def set_column(cells, width):
    """Return the cells of one column, each as wide as the column.

    The first cell does not count for whether the column stands right.
    """
    justify = str.rjust if holds_numbers(cells[1:]) else str.ljust
    return [justify(shorten(cell, width), width) for cell in cells]


def join_row(cells):
    """Return one line of the table, without spaces at its end."""
    return GAP.join(cells).rstrip(" ")
