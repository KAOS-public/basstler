"""The board of the game: its cells, walls, gems and towers."""

import re
from dataclasses import dataclass, field

MAXIMUM_HEIGHT = 3
"""The most stones one tower can hold."""

DIRECTIONS = ((0, -1), (-1, 0), (1, 0), (0, 1))
"""The column and row steps to the four neighbours of a cell."""


@dataclass(frozen=True)
class Cell:
    """A cell, which need not lie on the board."""

    column: int
    """Column, counted from 0."""

    row: int
    """Row, counted from 0."""

    @classmethod
    def parse(cls, text):
        """:return: The cell written as ``c2``, or None if the text is not one."""
        if not re.fullmatch("[a-i][1-9]", text):
            return None
        return cls("abcdefghi".index(text[0]), int(text[1]) - 1)

    def __str__(self):
        return "abcdefghi"[self.column] + str(self.row + 1)

    @property
    def reading_order(self):
        """Sort key: by row, then by column."""
        return self.row, self.column

    def shifted(self, direction, distance=1):
        """:return: The cell so many steps away in a direction."""
        return Cell(
            self.column + direction[0] * distance, self.row + direction[1] * distance
        )

    def straight_distance(self, other):
        """:return: Steps to a cell in the same row or column, 0 if there is no such line."""
        columns = abs(self.column - other.column)
        rows = abs(self.row - other.row)
        return 0 if columns and rows else columns + rows

    def cells_between(self, other):
        """:return: The cells strictly between this one and one in line with it."""
        distance = self.straight_distance(other)
        direction = (
            (other.column > self.column) - (other.column < self.column),
            (other.row > self.row) - (other.row < self.row),
        )
        return [self.shifted(direction, step) for step in range(1, distance)]


@dataclass(frozen=True)
class Tower:
    """One to three stones of one player."""

    owner: str
    """Letter of the player."""

    height: int = 1
    """Number of stones."""


@dataclass(frozen=True)
class Area:
    """A connected group of cells without tower or wall."""

    size: int
    """Number of cells."""

    neighbours: frozenset
    """The owners of the towers it touches."""


@dataclass
class Board:
    """The cells and what stands on them."""

    columns: int
    """Number of columns."""

    rows: int
    """Number of rows."""

    walls: set = field(default_factory=set)
    """Cells with a wall."""

    gems: dict = field(default_factory=dict)
    """Value of the gem on each cell that has one."""

    towers: dict = field(default_factory=dict)
    """The tower on each cell that has one."""

    def cells(self):
        """:return: All cells by row, then by column."""
        return [
            Cell(column, row)
            for row in range(self.rows)
            for column in range(self.columns)
        ]

    def contains(self, cell):
        """:return: Whether the cell lies on the board."""
        return 0 <= cell.column < self.columns and 0 <= cell.row < self.rows

    def is_free(self, cell):
        """:return: Whether neither a tower nor a wall stands on the cell."""
        return cell not in self.towers and cell not in self.walls

    def is_owned(self, cell, player):
        """:return: Whether a tower of the player stands on the cell."""
        return cell in self.towers and self.towers[cell].owner == player

    def sorted_towers(self):
        """:return: Pairs of cell and tower by row, then by column."""
        return sorted(self.towers.items(), key=lambda item: item[0].reading_order)

    def symbol(self, cell):
        """:return: The character that shows the cell."""
        if cell in self.towers:
            return self.towers[cell].owner
        if cell in self.walls:
            return "#"
        return "*" if cell in self.gems else "."

    def picture(self):
        """:return: The lines that show the board."""
        return [
            "".join(self.symbol(Cell(column, row)) for column in range(self.columns))
            for row in range(self.rows)
        ]

    def line_count(self, player):
        """:return: Number of longest runs of three or more towers of the player."""
        count = 0
        for direction in ((1, 0), (0, 1)):
            for cell in self.cells():
                if self.is_owned(cell.shifted(direction, -1), player):
                    continue
                length = 0
                while self.is_owned(cell.shifted(direction, length), player):
                    length += 1
                count += length >= 3
        return count

    def areas(self):
        """:return: All areas of the board."""
        areas = []
        seen = set()
        for start in self.cells():
            if start in seen or not self.is_free(start):
                continue
            seen.add(start)
            area_cells = [start]
            neighbours = set()
            for cell in area_cells:
                for direction in DIRECTIONS:
                    beside = cell.shifted(direction)
                    if beside in self.towers:
                        neighbours.add(self.towers[beside].owner)
                    elif (
                        self.contains(beside)
                        and self.is_free(beside)
                        and beside not in seen
                    ):
                        seen.add(beside)
                        area_cells.append(beside)
            areas.append(Area(len(area_cells), frozenset(neighbours)))
        return areas
