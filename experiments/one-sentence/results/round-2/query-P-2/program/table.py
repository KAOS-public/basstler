"""The table that queries read and produce."""

from dataclasses import dataclass

from display import shown_name
from errors import DuplicateColumn, UnknownColumn, UnknownTable
from lexis import name_key


@dataclass(frozen=True)
class Table:
    columns: list  # the names, as written
    rows: list  # lists of the keys of values

    def column_index(self, name):
        keys = [name_key(column) for column in self.columns]
        if name_key(name) not in keys:
            raise UnknownColumn(name)
        return keys.index(name_key(name))

    def check_column_names(self):
        """Raises an error for the first column whose name stands further left."""
        keys = set()
        for column in self.columns:
            key = name_key(column)
            if key in keys:
                raise DuplicateColumn(shown_name(column))
            keys.add(key)


def values_at(row, indexes):
    """Returns the values of the row in these columns, as one combination."""
    return tuple(row[index] for index in indexes)


def put_table(tables, name, table):
    """Adds the table; it takes the place of one that has the same name."""
    tables[name_key(name)] = table


def find_table(tables, name):
    """Returns the table of this name; the keys of tables are name keys."""
    table = tables.get(name_key(name))
    if table is None:
        raise UnknownTable(name)
    return table
