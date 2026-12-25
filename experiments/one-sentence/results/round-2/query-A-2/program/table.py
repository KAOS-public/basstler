"""Tables of cells; see values for what a cell may be."""

from dataclasses import dataclass

from errors import DuplicateColumn, UnknownColumn
from values import cell_key, shown


def name_key(name):
    """Names that differ only in capital and small letters have the same key."""
    return name.lower()


def without(cells, index):
    """Returns the cells except the one at the index."""
    return [*cells[:index], *cells[index + 1 :]]


@dataclass
class Table:
    columns: list
    rows: list

    def column_index(self, name):
        """Finds a column by name; an error shows the name as it was asked."""
        keys = [name_key(column) for column in self.columns]
        if name_key(name) not in keys:
            raise UnknownColumn(name)
        return keys.index(name_key(name))

    def combination_reader(self, names):
        """Returns a function giving the keys of a row's values in the columns.

        Without columns, all rows have the same, empty combination.
        """
        indexes = [self.column_index(name) for name in names]
        return lambda row: tuple(cell_key(row[i]) for i in indexes)

    def with_rows(self, rows):
        """Returns a table with these rows under the same columns."""
        return Table(self.columns, rows)

    def select(self, names):
        return self.pick([self.column_index(name) for name in names])

    def pick(self, indexes):
        """Returns the table of the columns at these indexes, in this order."""
        rows = [[row[i] for i in indexes] for row in self.rows]
        return Table([self.columns[i] for i in indexes], rows)

    def add_column(self, name, cell):
        """Returns the table with cell(row) at the right end of each row."""
        rows = [[*row, cell(row)] for row in self.rows]
        return Table([*self.columns, name], rows)

    def rename(self, renamings):
        """Applies all (old, new) pairs at once: old names mean this table's."""
        columns = list(self.columns)
        for old, new in renamings:
            columns[self.column_index(old)] = new
        return Table(columns, self.rows)

    def join(self, other, left, right):
        """Combines each row with its partners: the rows of the other table
        whose `right` value equals the row's `left` value.

        The column `right` is left out, as it would only repeat `left`.
        """
        index = self.column_index(left)
        other_index = other.column_index(right)
        columns = [*self.columns, *without(other.columns, other_index)]
        partners = other._rows_by_key(other_index)
        rows = [
            [*row, *without(partner, other_index)]
            for row in self.rows
            for partner in partners.get(cell_key(row[index]), [])
        ]
        return Table(columns, rows)

    def append(self, other):
        """Puts the other table's rows below, matching columns by name.

        Columns only the other table has follow on the right. A name it has
        twice matches only once, so that check_unique_names reports it.
        """
        # Built from the right, so that the first column of a name wins.
        unmatched = {
            name_key(name): index
            for index, name in reversed(list(enumerate(other.columns)))
        }
        sources = [unmatched.pop(name_key(name), None) for name in self.columns]
        added = [i for i in range(len(other.columns)) if i not in sources]
        columns = [*self.columns, *(other.columns[i] for i in added)]
        rows = [[*row, *[""] * len(added)] for row in self.rows]
        rows += other._rows_from([*sources, *added])
        return Table(columns, rows)

    def _rows_from(self, indexes):
        """Returns the rows made of the cells at these indexes; an index that
        is None gives a missing cell.
        """
        return [["" if i is None else row[i] for i in indexes] for row in self.rows]

    def _rows_by_key(self, index):
        """Maps each value in a column to its rows, in their order.

        Rows with a missing value are left out: it equals nothing.
        """
        found = {}
        for row in self.rows:
            key = cell_key(row[index])
            if key is not None:
                found.setdefault(key, []).append(row)
        return found

    def check_unique_names(self):
        """Raises for the first column whose name already stands further left."""
        seen = set()
        for column in self.columns:
            if name_key(column) in seen:
                raise DuplicateColumn(shown(column))
            seen.add(name_key(column))

    def filter(self, keeps):
        """Returns the table of the rows for which keeps(row) is true."""
        return self.with_rows([row for row in self.rows if keeps(row)])

    def sort(self, key, descending):
        """Returns the table with its rows ordered by key(row).

        Rows with equal keys keep their order. Rows whose key is None, for a
        missing value, come last in both directions.
        """
        present = [row for row in self.rows if key(row) is not None]
        missing = [row for row in self.rows if key(row) is None]
        present.sort(key=key, reverse=descending)
        return self.with_rows(present + missing)
