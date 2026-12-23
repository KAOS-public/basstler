"""Prints columns side by side."""

from itertools import zip_longest

from directives import Columns


def split_columns(parts):
    """Return the parts of each column; a None goes on to the next column."""
    columns = [[]]
    for part in parts:
        if part is None:
            columns.append([])
        else:
            columns[-1].append(part)
    return columns


def column_lines(columns, column_width):
    """Return the printed lines of columns that are given by their lines.

    Columns that are left out at the end are empty. A line that is longer than
    the column width, as only verbatim text can be, stays whole and pushes what
    is right of it outwards. No printed line ends in a space.
    """
    gap = " " * Columns.gap
    rows = zip_longest(*columns, fillvalue="")
    return [gap.join(cell.ljust(column_width) for cell in row).rstrip()
            for row in rows]
