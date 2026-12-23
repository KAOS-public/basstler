from collections import Counter
from dataclasses import dataclass

from errors import QueryError
from tokens import name_key
from values import MISSING


def sort_rows(rows, index, descending):
    """Sort stably by one column; rows missing its value go last either way."""

    def key(row):
        return row[index]

    present = [row for row in rows if key(row) is not MISSING]
    missing = [row for row in rows if key(row) is MISSING]
    return sorted(present, key=key, reverse=descending) + missing


def combination_of(row, indexes):
    return tuple(row[i] for i in indexes)


def split_into_groups(rows, indexes):
    """Map each combination to its rows, in the order of first appearance."""
    groups = {}
    for row in rows:
        groups.setdefault(combination_of(row, indexes), []).append(row)
    return groups


def first_of_each(rows, indexes, count):
    """The first `count` rows of each combination, in the order they came in."""
    taken = Counter()
    kept = []
    for row in rows:
        combination = combination_of(row, indexes)
        if taken[combination] < count:
            taken[combination] += 1
            kept.append(row)
    return kept


@dataclass
class Table:
    columns: list
    rows: list

    def column_index(self, name):
        keys = [name_key(column) for column in self.columns]
        if name_key(name) not in keys:
            raise QueryError(f"unknown column {name}")
        return keys.index(name_key(name))

    def check_distinct_names(self):
        """Complain about the first column named like one further left."""
        seen = set()
        for column in self.columns:
            if name_key(column) in seen:
                raise QueryError(f"duplicate column {column}")
            seen.add(name_key(column))

    def rename(self, renamings):
        """Apply all (old, new) pairs at once; every column keeps its place."""
        new_names = {self.column_index(old): new for old, new in renamings}
        columns = [new_names.get(i, name) for i, name in enumerate(self.columns)]
        return Table(columns, self.rows)

    def add_column(self, name, value_of):
        """One more column at the right end, worked out row by row."""
        rows = [[*row, value_of(row)] for row in self.rows]
        return Table([*self.columns, name], rows)

    def join(self, other, left, right):
        """Each row with every row of other whose `right` equals its `left`.

        The column `right` is left out; a missing value equals nothing.
        """
        left_index = self.column_index(left)
        right_index = other.column_index(right)
        others = other.other_indexes([right_index])
        partners = split_into_groups(other.rows, [right_index])
        partners.pop((MISSING,), None)
        columns = [*self.columns, *(other.columns[i] for i in others)]
        rows = [
            [*row, *(partner[i] for i in others)]
            for row in self.rows
            for partner in partners.get((row[left_index],), [])
        ]
        return Table(columns, rows)

    def append(self, other):
        """The rows of other below these; columns of one name are one column.

        Columns only other has follow on the right; cells without one are missing.
        """
        # Columns are matched by name, so other must not use one twice.
        other.check_distinct_names()
        own = {name_key(column) for column in self.columns}
        added = [name for name in other.columns if name_key(name) not in own]
        columns = [*self.columns, *added]
        rows = [[*row, *[MISSING] * len(added)] for row in self.rows]
        return Table(columns, rows + other.rows_under(columns))

    def rows_under(self, columns):
        """The rows laid out under these columns, missing where there is none."""
        places = {name_key(column): i for i, column in enumerate(self.columns)}
        indexes = [places.get(name_key(column)) for column in columns]
        return [
            [MISSING if i is None else row[i] for i in indexes]
            for row in self.rows
        ]

    def keep(self, is_kept):
        return Table(self.columns, [row for row in self.rows if is_kept(row)])

    def first(self, count, names):
        """The first `count` rows, counted apart for each combination in `names`.

        Without names all rows are counted together.
        """
        indexes = self.column_indexes(names)
        return Table(self.columns, first_of_each(self.rows, indexes, count))

    def last(self, count, names):
        """Like `first`, but counted from the bottom; the order stays."""
        indexes = self.column_indexes(names)
        backwards = first_of_each(reversed(self.rows), indexes, count)
        return Table(self.columns, backwards[::-1])

    def column_indexes(self, names):
        """The places of the named columns, each once, in the order named."""
        return list(dict.fromkeys(self.column_index(name) for name in names))

    def other_indexes(self, indexes):
        """The places of all columns that are not at these, from the left."""
        return [i for i in range(len(self.columns)) if i not in indexes]

    def select(self, names):
        """The named columns, each once, headed as this table writes them."""
        indexes = self.column_indexes(names)
        columns = [self.columns[i] for i in indexes]
        rows = [[row[i] for i in indexes] for row in self.rows]
        return Table(columns, rows)

    def sort(self, orders):
        """Order the rows by (name, descending) pairs, the first one leading."""
        directions = {}
        for name, descending in orders:
            directions.setdefault(self.column_index(name), descending)
        rows = self.rows
        # Each sort is stable, so the column sorted last has the final say.
        for index, descending in reversed(directions.items()):
            rows = sort_rows(rows, index, descending)
        return Table(self.columns, rows)
