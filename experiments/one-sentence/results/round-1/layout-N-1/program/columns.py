"""Print the columns of a block side by side."""
from itertools import zip_longest

# What stands between two columns.
GAP = " " * 3


def column_width(width, count):
    """Return the width each of count columns gets of the given width."""
    return (width - len(GAP) * (count - 1)) // count


def draw_columns(*columns, width):
    """Return the columns side by side, all starting on the first line.

    Each column is a list of lines at most width long.
    """
    rows = zip_longest(*columns, fillvalue="")
    return [GAP.join(cell.ljust(width) for cell in row).rstrip()
            for row in rows]
