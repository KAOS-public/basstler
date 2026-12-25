"""Tables and how they are read from the input."""
import re
from dataclasses import dataclass

from errors import QueryError
from tokens import QUOTED_TEXT
from values import cell_value

# A cell, at the start of the line or behind a comma. One in double quotes may
# hold commas; in any other a double quote is an ordinary character.
CELL = re.compile(
    rf"(?:^|,)\s*({QUOTED_TEXT.pattern}(?=\s*(?:,|$))|[^,]*)")


def name_key(name):
    """Return what is the same for all ways of writing one name.

    Look names up and compare them by this; show them as they were written.
    """
    return name.lower()


def check_distinct(columns):
    """Raise for the first column whose name already stands further left."""
    seen = set()
    for column in columns:
        if name_key(column) in seen:
            raise QueryError(f"duplicate column {column}")
        seen.add(name_key(column))


@dataclass
class Table:
    columns: list[str]
    rows: list[list]  # of values, see values.py

    def __post_init__(self):
        check_distinct(self.columns)

    def column_index(self, name):
        keys = [name_key(column) for column in self.columns]
        if name_key(name) not in keys:
            raise QueryError(f"unknown column {name}")
        return keys.index(name_key(name))


def find_table(tables, name):
    """Return the table of this name from tables kept by `name_key`."""
    table = tables.get(name_key(name))
    if table is None:
        raise QueryError(f"unknown table {name}")
    return table


def split_cells(line):
    """Return the cells of a line as written, without the spaces around them."""
    return [cell.strip() for cell in CELL.findall(line)]


def read_table(lines):
    """Read the header and rows of a table, consuming its closing `end`."""
    columns = split_cells(next(lines))
    rows = []
    for line in lines:
        if line == "end":
            break
        rows.append([cell_value(cell) for cell in split_cells(line)])
    return Table(columns, rows)
