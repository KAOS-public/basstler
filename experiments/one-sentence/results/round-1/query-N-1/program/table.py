"""The data that queries work on, and the errors they can report."""

from dataclasses import dataclass


class QueryError(Exception):
    """A query that cannot be answered; the text is the message to print."""


class Name(str):
    """A name the user chose. It is shown as written, but case does not count.

    Every name is read into this type, so that comparing names, looking them up
    in a dict and searching a list of them all ignore case.
    """

    def __eq__(self, other):
        if not isinstance(other, str):
            return NotImplemented
        return self.lower() == other.lower()

    # str has its own `!=`, which would still see the difference.
    def __ne__(self, other):
        equal = self.__eq__(other)
        return equal if equal is NotImplemented else not equal

    def __hash__(self):
        return hash(self.lower())


def check_distinct_columns(columns: list[Name]):
    """Report the first column whose name already stands further left."""
    seen = set()
    for column in columns:
        if column in seen:
            raise QueryError(f"duplicate column {column}")
        seen.add(column)


def find_table(tables, name: Name):
    """Return the table of this name, or report it as unknown."""
    if name not in tables:
        raise QueryError(f"unknown table {name}")
    return tables[name]


@dataclass(frozen=True)
class Table:
    columns: list[Name]
    # Each cell is a `values.Cell`.
    rows: list[list]

    def __post_init__(self):
        # Here, so that no stage of any kind can produce such a table.
        check_distinct_columns(self.columns)

    def column_index(self, name: Name):
        if name not in self.columns:
            raise QueryError(f"unknown column {name}")
        return self.columns.index(name)
