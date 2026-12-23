"""The columns: a block whose parts are printed side by side."""

from itertools import zip_longest

from layout import block_lines

# The spaces between two neighbouring columns.
GAP = " " * 3
# The numbers of columns a block may have, as they are written.
COUNTS = ("2", "3", "4")


class Columns:
    name = ".columns"

    def __init__(self, count):
        self.count = count
        # The blocks of each column that has been reached so far.
        self.columns = [[]]

    @property
    def content(self):
        """Return the blocks of the column that was reached last."""
        return self.columns[-1]

    def next_column(self):
        """Go on to the next column; return False if there is none."""
        if len(self.columns) == self.count:
            return False
        self.columns.append([])
        return True

    def inner_width(self, width):
        """Return the width of each column."""
        return (width - len(GAP) * (self.count - 1)) // self.count

    def lines(self, width):
        inner = self.inner_width(width)
        printed = [block_lines(column, inner) for column in self.columns]
        # Columns never reached are empty and leave nothing at the right.
        rows = zip_longest(*printed, fillvalue="")
        return [join_row(row, inner) for row in rows]


def join_row(cells, width):
    """Return one line across the columns, without spaces at its end."""
    return GAP.join(cell.ljust(width) for cell in cells).rstrip(" ")
