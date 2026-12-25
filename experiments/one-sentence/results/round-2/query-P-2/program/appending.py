"""The stage `append`: the rows of another table, added below the rows."""

from dataclasses import dataclass

from lexis import name_key
from table import Table, find_table
from values import MISSING


def _combined_columns(columns, others):
    """Returns the columns of both tables and the place of each of the others.

    A column takes at most one other of its name. So a name that stands twice in
    one of the tables stands twice in the result too, and is reported there.
    """
    combined = list(columns)
    unmatched = {name_key(column): place for place, column in enumerate(columns)}
    places = []
    for column in others:
        place = unmatched.pop(name_key(column), None)
        if place is None:
            place = len(combined)
            combined.append(column)
        places.append(place)
    return combined, places


def _placed(row, places, width):
    """Returns a row of this width with the cells of the row at these places."""
    cells = [MISSING] * width
    for place, cell in zip(places, row):
        cells[place] = cell
    return cells


@dataclass(frozen=True)
class Append:
    table_name: str

    def apply(self, table, tables):
        other = find_table(tables, self.table_name)
        columns, places = _combined_columns(table.columns, other.columns)
        added = len(columns) - len(table.columns)
        rows = [row + [MISSING] * added for row in table.rows]
        rows += [_placed(row, places, len(columns)) for row in other.rows]
        return Table(columns, rows)


def parse_append(tokens):
    return Append(tokens.name())
