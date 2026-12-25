"""The stage `join`: the columns of another table, added to the rows."""

from dataclasses import dataclass

from table import Table, find_table
from values import MISSING


@dataclass(frozen=True)
class Join:
    table_name: str
    left: str  # a column of the rows so far
    right: str  # a column of the named table

    def apply(self, table, tables):
        # The names are looked up in the order in which they are written.
        other = find_table(tables, self.table_name)
        left = table.column_index(self.left)
        right = other.column_index(self.right)
        partners = _rows_by_value(other.rows, right)
        columns = table.columns + _without(other.columns, right)
        rows = [
            row + partner
            for row in table.rows
            for partner in partners.get(row[left], [])
        ]
        return Table(columns, rows)


def _rows_by_value(rows, index):
    """Returns for each value in the column the rows without it, in their order.

    A missing value equals nothing, so its rows are left out. Keys are equal
    exactly if `=` holds for their values.
    """
    partners = {}
    for row in rows:
        if row[index] is not MISSING:
            partners.setdefault(row[index], []).append(_without(row, index))
    return partners


def _without(cells, index):
    return cells[:index] + cells[index + 1 :]


def parse_join(tokens):
    table_name = tokens.name()
    tokens.expect("on")
    left = tokens.name()
    tokens.expect("=")
    return Join(table_name, left, tokens.name())
