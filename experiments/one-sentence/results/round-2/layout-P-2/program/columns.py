"""Print columns of lines side by side."""

from itertools import zip_longest

# What stands between two columns.
GAP = " " * 3


def column_width(count, width):
    """Return the width of each of the count columns that share the width."""
    return (width - len(GAP) * (count - 1)) // count


def side_by_side(columns, width):
    """Return the lines of the columns next to each other, from the top.

    Each column is a list of lines and gets the width; shorter columns are
    followed by empty space. A line that is wider than its column, as only a
    verbatim line can be, is kept whole and moves what follows it to the right.
    No returned line ends in a space, so empty columns at the end may be left
    out.
    """
    return [
        GAP.join(line.ljust(width) for line in row).rstrip(" ")
        for row in zip_longest(*columns, fillvalue="")
    ]
