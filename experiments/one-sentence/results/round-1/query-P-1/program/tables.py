"""Tables: named columns and rows of cells, each cell held as its key."""

import re
from collections import Counter
from dataclasses import dataclass

from errors import DuplicateColumn, UnknownColumn
from quoting import QUOTED_PATTERN, unquoted
from values import (
    MISSING,
    ShownName,
    cell_key,
    shown_key,
    shown_name,
    text_key,
)

# A cell of a row: in quotes, which only a comma or the end may follow, or
# else everything up to the next comma.
ROW_CELL = re.compile(rf"\s*({QUOTED_PATTERN})\s*(?=,|\Z)|[^,]*")


def split_cells(line):
    """Returns the cells of a header line, where quotes mean nothing."""
    return [cell.strip() for cell in line.split(",")]


def row_key(found):
    """The key of a matched cell; in quotes it is always a text."""
    quoted = found[1]
    if quoted:
        return text_key(unquoted(quoted))
    return cell_key(found[0].strip())


def read_row(line):
    """Returns the keys of the cells of one row."""
    found = ROW_CELL.match(line)
    keys = [row_key(found)]
    while found.end() < len(line):
        # A cell ends at a comma, which the next one starts behind.
        found = ROW_CELL.match(line, found.end() + 1)
        keys.append(row_key(found))
    return keys


def name_key(name):
    """What names are compared by: capital and small letters do not differ."""
    return name.lower()


def ordered_rows(rows, key_of, descending):
    """Returns the rows ordered by one key; equal rows keep their order.

    `<` does not order missing values, so their rows come last either way.
    """
    present = [row for row in rows if key_of(row) is not MISSING]
    # Sorting stays stable with `reverse`: equal rows are not turned around.
    present.sort(key=key_of, reverse=descending)
    return present + [row for row in rows if key_of(row) is MISSING]


def combination_of(row, indexes):
    """Returns the cells of a row in the given places, to group rows by."""
    return tuple(row[index] for index in indexes)


def combined(aggregates, members):
    """Returns the cells of the aggregates for the keys read from one group."""
    columns = zip(*members)
    return [a.combine(keys) for a, keys in zip(aggregates, columns)]


def numbered_names(columns):
    """Returns for each column its name and how often it stood further left.

    This tells columns apart even in a table that repeats a name, so none of
    them gets lost before the repetition is reported.
    """
    seen = Counter()
    numbered = []
    for key in map(name_key, columns):
        numbered.append((key, seen[key]))
        seen[key] += 1
    return numbered


def laid_out(rows, own_names, wanted_names):
    """Returns the rows with their cells under the wanted names.

    A cell is missing where the rows have no column of that name.
    """
    places = {name: place for place, name in enumerate(own_names)}
    picks = [places.get(name) for name in wanted_names]
    return [
        [MISSING if place is None else row[place] for place in picks]
        for row in rows
    ]


@dataclass(frozen=True)
class Table:
    columns: list
    rows: list

    def column_index(self, name):
        keys = [name_key(column) for column in self.columns]
        if name_key(name) not in keys:
            raise UnknownColumn(name)
        return keys.index(name_key(name))

    def column_indexes(self, names):
        """Returns the places of the named columns, in the given order.

        Repetitions are ignored: each column stays where it was first named.
        """
        return list(dict.fromkeys(self.column_index(name) for name in names))

    def check_distinct_names(self):
        """Reports the first column whose name already stands further left."""
        seen = set()
        for column in self.columns:
            if name_key(column) in seen:
                raise DuplicateColumn(shown_name(column))
            seen.add(name_key(column))

    def rename(self, renamings):
        """Returns a table with new names for some columns, all at once.

        `renamings` holds pairs (old name, new name).
        """
        # Old names are looked up in this table, so that names can be swapped.
        new_names = {self.column_index(old): new for old, new in renamings}
        columns = [
            new_names.get(index, column)
            for index, column in enumerate(self.columns)
        ]
        return Table(columns, self.rows)

    def select(self, names):
        """Returns a table with only the named columns, in the given order.

        Repetitions are ignored: each column stays where it was first named.
        The columns keep the way they are written in this table.
        """
        indexes = self.column_indexes(names)
        columns = [self.columns[index] for index in indexes]
        rows = [[row[index] for index in indexes] for row in self.rows]
        return Table(columns, rows)

    def add_column(self, name, value_of):
        """Returns a table with one more column at the right end.

        `value_of` gives the cell of a row; rows are asked from the top.
        """
        rows = [[*row, value_of(row)] for row in self.rows]
        return Table([*self.columns, name], rows)

    def group(self, names, aggregates):
        """Returns a table with one row for each combination in `names`.

        The rows stand in the order in which the combinations first appear.
        Each aggregate adds one column to the right of the named ones.
        """
        indexes = self.column_indexes(names)
        readers = [aggregate.reader(self) for aggregate in aggregates]
        groups = {}
        # All keys are read before any combining: row by row from the top, and
        # within a row in the order of `aggregates`.
        for row in self.rows:
            combination = combination_of(row, indexes)
            keys = [read(row) for read in readers]
            groups.setdefault(combination, []).append(keys)
        rows = [
            [*combination, *combined(aggregates, members)]
            for combination, members in groups.items()
        ]
        columns = [self.columns[index] for index in indexes]
        return Table(columns + [a.name for a in aggregates], rows)

    def pivot(self, name, measure):
        """Returns a table with one column for each value of the column `name`.

        Rows without such a value are dropped. The columns that are neither
        `name` nor read by `measure` stay, with one row for each combination
        in them. The new columns stand to their right, smallest value first.
        """
        index = self.column_index(name)
        read = measure.reader(self)
        named = {index, *self.column_indexes(measure.column_names())}
        staying = [i for i in range(len(self.columns)) if i not in named]
        present = [row for row in self.rows if row[index] is not MISSING]
        groups = {}  # combination -> value -> keys read from those rows
        for row in present:
            by_value = groups.setdefault(combination_of(row, staying), {})
            by_value.setdefault(row[index], []).append(read(row))
        values = sorted({row[index] for row in present})
        # Without any keys, `combine` gives a missing value, even for `count`.
        rows = [
            [
                *combination,
                *(measure.combine(by_value.get(v, [])) for v in values),
            ]
            for combination, by_value in groups.items()
        ]
        columns = [self.columns[i] for i in staying]
        return Table(columns + [ShownName(shown_key(v)) for v in values], rows)

    def limit(self, count, names, from_end):
        """Returns a table with at most `count` rows of each combination.

        The combinations are those of the values in `names`; without names,
        all rows are of one combination. The first rows of each are kept, or
        the last ones with `from_end`. Kept rows stay in their order.
        """
        indexes = self.column_indexes(names)
        seen = Counter()
        kept = []
        for row in reversed(self.rows) if from_end else self.rows:
            combination = combination_of(row, indexes)
            if seen[combination] < count:
                kept.append(row)
                seen[combination] += 1
        if from_end:
            kept.reverse()
        return Table(self.columns, kept)

    def join(self, other, left, right):
        """Returns each row combined with its partners in the table `other`.

        A partner has in its column `right` a value equal to the one in the
        column `left` of the row. The column `right` itself is left out.
        """
        left_index = self.column_index(left)
        right_index = other.column_index(right)

        def rest(cells):
            return cells[:right_index] + cells[right_index + 1 :]

        partners = {}
        for row in other.rows:
            # A missing value equals nothing, not even another missing value.
            if row[right_index] is not MISSING:
                partners.setdefault(row[right_index], []).append(rest(row))
        rows = [
            [*row, *partner]
            for row in self.rows
            for partner in partners.get(row[left_index], [])
        ]
        return Table(self.columns + rest(other.columns), rows)

    def append(self, other):
        """Returns the rows of this table followed by those of `other`.

        Columns of the same name become one. Those of this table come first,
        then the ones that only `other` has, each written as in its table.
        """
        own_names = numbered_names(self.columns)
        other_names = numbered_names(other.columns)
        known = set(own_names)
        added = [i for i, n in enumerate(other_names) if n not in known]
        columns = self.columns + [other.columns[i] for i in added]
        names = own_names + [other_names[i] for i in added]
        rows = laid_out(self.rows, own_names, names)
        return Table(columns, rows + laid_out(other.rows, other_names, names))

    def filter(self, keeps):
        """Returns a table with only the rows for which `keeps` is true."""
        return Table(self.columns, [row for row in self.rows if keeps(row)])

    def sort(self, orders):
        """Returns a table with the rows put in order.

        `orders` holds pairs (function giving the key of a row, descending?),
        the most important pair first.
        """
        # All keys are read before any ordering: row by row from the top, and
        # within a row in the order of `orders`.
        keyed = [
            ([key_of(row) for key_of, _ in orders], row) for row in self.rows
        ]
        # Each sort is stable, so the most important one has to come last.
        for position, (_, descending) in reversed(list(enumerate(orders))):
            keyed = ordered_rows(
                keyed, lambda pair: pair[0][position], descending
            )
        return Table(self.columns, [row for _, row in keyed])
