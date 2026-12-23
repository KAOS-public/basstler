"""The stages that may follow `from`.

A stage is read from the tokens after its first word by its `parse` method,
and turns one table into another with `apply`, which is also given all tables
by their names. `apply` first binds every name, from left to right, and only
then reads values, row by row. `save` ends a query: it keeps the table among
all tables and turns it into None, so that there is nothing to print.
"""

from collections import Counter
from dataclasses import dataclass

from aggregations import Aggregation, take_aggregation
from calculations import Calculation, take_calculation
from conditions import Condition, take_condition
from table import Name, QueryError, Table, check_distinct_columns, find_table
from values import Column, show_cell

@dataclass(frozen=True)
class Select:
    columns: list[Name]

    @classmethod
    def parse(cls, tokens):
        return cls(list(dict.fromkeys(tokens.take_list(tokens.take_name))))

    def apply(self, table, tables):
        indexes = [table.column_index(name) for name in self.columns]
        rows = [[row[index] for index in indexes] for row in table.rows]
        # The headings are spelled as in the input, not as in the query.
        return Table([table.columns[index] for index in indexes], rows)


@dataclass(frozen=True)
class Where:
    condition: Condition

    @classmethod
    def parse(cls, tokens):
        return cls(take_condition(tokens))

    def apply(self, table, tables):
        # Bound before any row is read, also in an empty table.
        holds = self.condition.bind(table)
        return Table(table.columns, [row for row in table.rows if holds(row)])


def _take_renaming(tokens):
    """Consume `<old> as <new>` and return both names."""
    old = tokens.take_name()
    tokens.expect("as")
    return old, tokens.take_name()


@dataclass(frozen=True)
class Rename:
    # The new name for each old one.
    new_names: dict[Name, Name]

    @classmethod
    def parse(cls, tokens):
        renamings = tokens.take_list(lambda: _take_renaming(tokens))
        new_names = dict(renamings)
        if len(new_names) != len(renamings):
            raise QueryError("bad query")
        return cls(new_names)

    def apply(self, table, tables):
        # Bound from left to right, so the leftmost unknown column is reported.
        indexes = [table.column_index(old) for old in self.new_names]
        columns = list(table.columns)
        # All at once: every place was found before any name changed.
        for index, new in zip(indexes, self.new_names.values()):
            columns[index] = new
        return Table(columns, table.rows)


def _take_sort_column(tokens):
    """Consume a column name and tell whether `desc` follows it."""
    return tokens.take_name(), tokens.accept("desc")


def _read_values(rows, values):
    """Pair each row with its keys, read row by row and then left to right."""
    return [([value(row) for value in values], row) for row in rows]


def _sorted_by(rows, key, descending):
    """Order rows by one key, missing values last; equal rows keep their order."""
    present = [row for row in rows if key(row) is not None]
    missing = [row for row in rows if key(row) is None]
    # `reverse` keeps equal rows in the order in which they came in.
    return sorted(present, key=key, reverse=descending) + missing


@dataclass(frozen=True)
class Sort:
    # Each column with its direction, the most important one first.
    order: list[tuple[Column, bool]]

    @classmethod
    def parse(cls, tokens):
        directions = {}
        for name, descending in tokens.take_list(lambda: _take_sort_column(tokens)):
            # Only the first mention of a column counts.
            directions.setdefault(name, descending)
        return cls([(Column(name), desc) for name, desc in directions.items()])

    def apply(self, table, tables):
        # Bound from left to right, so the leftmost unknown column is reported.
        values = [column.bind(table) for column, _ in self.order]
        keyed = _read_values(table.rows, values)
        # Sorting is stable, so the most important column has to go last.
        for position, (_, descending) in reversed(list(enumerate(self.order))):
            keyed = _sorted_by(keyed, lambda pair: pair[0][position], descending)
        return Table(table.columns, [row for _, row in keyed])


@dataclass(frozen=True)
class Let:
    name: Name
    calculation: Calculation

    @classmethod
    def parse(cls, tokens):
        name = tokens.take_name()
        tokens.expect("=")
        return cls(name, take_calculation(tokens))

    def apply(self, table, tables):
        value = self.calculation.bind(table)
        columns = [*table.columns, self.name]
        # Before any row is read, so that this error goes before those in values.
        check_distinct_columns(columns)
        return Table(columns, [[*row, value(row)] for row in table.rows])


def _take_named_aggregation(tokens):
    """Consume `<aggregation> as <name>` and return both."""
    aggregation = take_aggregation(tokens)
    tokens.expect("as")
    return aggregation, tokens.take_name()


@dataclass(frozen=True)
class Group:
    columns: list[Name]
    # Each aggregation with the name of its column.
    aggregations: list[tuple[Aggregation, Name]]

    @classmethod
    def parse(cls, tokens):
        columns = list(dict.fromkeys(tokens.take_list(tokens.take_name)))
        tokens.expect(":")
        return cls(columns, tokens.take_list(lambda: _take_named_aggregation(tokens)))

    def apply(self, table, tables):
        # Bound from left to right, so the leftmost unknown column is reported.
        group_values = [Column(name).bind(table) for name in self.columns]
        values = [aggregation.bind(table) for aggregation, _ in self.aggregations]
        # The headings of the group columns are spelled as in the input.
        columns = [table.columns[table.column_index(name)] for name in self.columns]
        columns += [name for _, name in self.aggregations]
        # Before any row is read, so that this error goes before those in values.
        check_distinct_columns(columns)
        keyed = _read_values(table.rows, group_values + values)
        groups = _split_into_groups([keys for keys, _ in keyed], len(group_values))
        return Table(columns, [self._summarise(*group) for group in groups.items()])

    def _summarise(self, group_keys, members):
        """Return the row for one group, given the keys read in its rows."""
        outcomes = [
            aggregation.work_out(keys)
            for (aggregation, _), keys in zip(self.aggregations, zip(*members))
        ]
        return [*group_keys, *outcomes]


def _split_into_groups(rows, width):
    """Collect the rows that agree in their first `width` keys, without those.

    The groups stand in the order in which they first appear.
    """
    groups = {}
    for keys in rows:
        groups.setdefault(tuple(keys[:width]), []).append(keys[width:])
    return groups


@dataclass(frozen=True)
class Pivot:
    # The column whose values become columns.
    column: Name
    # What the cells of those columns hold.
    aggregation: Aggregation

    @classmethod
    def parse(cls, tokens):
        column = tokens.take_name()
        tokens.expect(":")
        return cls(column, take_aggregation(tokens))

    def apply(self, table, tables):
        # Bound from left to right, so the leftmost unknown column is reported.
        heading = Column(self.column).bind(table)
        value = self.aggregation.bind(table)
        rows = [row for row in table.rows if heading(row) is not None]
        headings = sorted({heading(row) for row in rows})
        named = [self.column, *self.aggregation.column_names()]
        kept = [name for name in table.columns if name not in named]
        columns = kept + [Name(show_cell(key)) for key in headings]
        # The headings never fail to be read, so this error can go before
        # those in the values of the calculation.
        check_distinct_columns(columns)
        kept_values = [Column(name).bind(table) for name in kept]
        keyed = _read_values(rows, [*kept_values, heading, value])
        groups = _split_into_groups([keys for keys, _ in keyed], len(kept))
        return Table(
            columns, [self._spread(*group, headings) for group in groups.items()]
        )

    def _spread(self, group_keys, members, headings):
        """Return the row for one combination of values in the kept columns.

        Each member holds the keys of the heading and of the value of one row.
        """
        found = _split_into_groups(members, 1)
        # Without rows there is nothing to work out, so the cell is missing.
        outcomes = [
            self.aggregation.work_out([key for (key,) in found.get((heading,), [])])
            for heading in headings
        ]
        return [*group_keys, *outcomes]


@dataclass(frozen=True)
class Join:
    table_name: Name
    # A column of the rows so far and one of the named table.
    left: Name
    right: Name

    @classmethod
    def parse(cls, tokens):
        table_name = tokens.take_name()
        tokens.expect("on")
        left = tokens.take_name()
        tokens.expect("=")
        return cls(table_name, left, tokens.take_name())

    def apply(self, table, tables):
        # Looked up in the order written: the table, `left`, `right`.
        other = find_table(tables, self.table_name)
        left = Column(self.left).bind(table)
        right = Column(self.right).bind(other)
        dropped = other.column_index(self.right)
        columns = [*table.columns, *_without(other.columns, dropped)]
        # Before any row is read, as in every stage that makes columns.
        check_distinct_columns(columns)
        partners = _rows_by_key(other.rows, right)
        rows = [
            [*row, *_without(partner, dropped)]
            for row in table.rows
            for partner in partners.get(left(row), ())
        ]
        return Table(columns, rows)


def _without(items, index):
    """Return a copy of the list without the item at this index."""
    return items[:index] + items[index + 1 :]


def _rows_by_key(rows, value):
    """Collect the rows by their value, in order, leaving out missing ones.

    Keys are equal exactly when `=` is true, and a missing key finds no rows.
    """
    found = {}
    for row in rows:
        key = value(row)
        if key is not None:
            found.setdefault(key, []).append(row)
    return found


@dataclass(frozen=True)
class Append:
    table_name: Name

    @classmethod
    def parse(cls, tokens):
        return cls(tokens.take_name())

    def apply(self, table, tables):
        other = find_table(tables, self.table_name)
        added = [name for name in other.columns if name not in table.columns]
        columns = [*table.columns, *added]
        rows = _laid_out(table, columns) + _laid_out(other, columns)
        return Table(columns, rows)


def _laid_out(table, columns):
    """Return the rows of the table with their cells under these columns.

    Under a column that the table does not have, a cell is missing.
    """
    places = [
        table.column_index(name) if name in table.columns else None
        for name in columns
    ]
    return [
        [None if place is None else row[place] for place in places]
        for row in table.rows
    ]


@dataclass(frozen=True)
class First:
    """Keep the first `count` rows of each combination of values in `columns`."""

    count: int
    # Without columns, all rows share the one, empty combination.
    columns: list[Name]

    @classmethod
    def parse(cls, tokens):
        count = tokens.take_count()
        columns = tokens.take_list(tokens.take_name) if tokens.accept("by") else []
        return cls(count, columns)

    def apply(self, table, tables):
        # Bound from left to right, so the leftmost unknown column is reported.
        values = [Column(name).bind(table) for name in self.columns]
        keyed = _read_values(table.rows, values)
        return Table(table.columns, self._keep(keyed))

    def _keep(self, keyed):
        """Return the rows to keep, given each row with its keys."""
        return _first_of_each(keyed, self.count)


class Last(First):
    """Keep the last `count` rows of each combination, in their old order."""

    def _keep(self, keyed):
        # The last rows are the first ones counted from the end.
        return _first_of_each(keyed[::-1], self.count)[::-1]


def _first_of_each(keyed, count):
    """Return the rows among the first `count` with their keys, in order."""
    seen = Counter()
    rows = []
    for keys, row in keyed:
        combination = tuple(keys)
        if seen[combination] < count:
            seen[combination] += 1
            rows.append(row)
    return rows


@dataclass(frozen=True)
class Save:
    table_name: Name

    @classmethod
    def parse(cls, tokens):
        table_name = tokens.take_name()
        # No stage may follow, as there is no table left for it.
        if not tokens.at_end():
            raise QueryError("bad query")
        return cls(table_name)

    def apply(self, table, tables):
        # No stage changes a table, so this one stays as it is from now on.
        tables[self.table_name] = table


# Every stage by its first word.
STAGES = {
    "select": Select,
    "where": Where,
    "sort": Sort,
    "rename": Rename,
    "let": Let,
    "group": Group,
    "pivot": Pivot,
    "join": Join,
    "append": Append,
    "first": First,
    "last": Last,
    "save": Save,
}
