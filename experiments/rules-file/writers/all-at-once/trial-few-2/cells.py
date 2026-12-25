"""Cells of the board; they sort by row, then by column."""
from typing import NamedTuple

COLUMNS = "abcdefghi"
ROWS = "123456789"


class Cell(NamedTuple):
    row: int
    col: int

    @property
    def name(self):
        return COLUMNS[self.col] + ROWS[self.row]

    def step(self, direction, distance=1):
        rows, cols = direction
        return Cell(self.row + rows * distance, self.col + cols * distance)


DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def parse_cell(word):
    """The cell written as `word`, or None if it is not written as one."""
    if len(word) != 2 or word[0] not in COLUMNS or word[1] not in ROWS:
        return None
    return Cell(ROWS.index(word[1]), COLUMNS.index(word[0]))
