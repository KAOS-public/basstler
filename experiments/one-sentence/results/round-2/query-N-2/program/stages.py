"""The stages that may follow `from`, each turning a table into a table.

`apply` gets the rows so far as a table, and all tables defined or saved above by
the `name_key` of their names. It first looks up every name, from left to right as the query writes them,
also for a table without rows. Only then does it work with values: row by row
from the top, and within a row from left to right. So the first error found is
the one to report (see requirement 6 in README.md).

No table may have two columns of one name; `Table` raises `duplicate column`
for that. This error comes before all errors in values, so a stage that works
with values and names new columns must call `check_distinct` first.

To add a stage: write a class with `parse(tokens)` and `apply(table, tables)`,
list it in STAGES and reserve its words in tokens.RESERVED_WORDS. Stages must not
change a table they get, as it may be a stored one. (`save` is not among them:
see query.py.)
"""
from dataclasses import dataclass

from aggregates import Aggregate, parse_aggregate
from calculations import Calculation, parse_calculation
from conditions import Condition, parse_condition
from errors import BadQuery
from table import Table, check_distinct, find_table, name_key
from values import MISSING, Column, shown_value


def _distinct_indexes(table, names):
    """Look up the columns, dropping repetitions however written."""
    # A dict keeps the order.
    return list(dict.fromkeys(map(table.column_index, names)))


def _picked(items, indexes):
    return [items[i] for i in indexes]


def _combination(row, indexes):
    """Return what tells rows apart by these columns; missing is a value too."""
    return tuple(_picked(row, indexes))


def _gathered(items, key_of):
    """Map each key to its items; keys and items stay in order of appearance."""
    found = {}
    for item in items:
        found.setdefault(key_of(item), []).append(item)
    return found


@dataclass
class Select:
    columns: list[str]

    @classmethod
    def parse(cls, tokens):
        return cls(tokens.names())

    def apply(self, table, tables):
        indexes = _distinct_indexes(table, self.columns)
        rows = [_picked(row, indexes) for row in table.rows]
        return Table(_picked(table.columns, indexes), rows)


@dataclass
class Where:
    condition: Condition

    @classmethod
    def parse(cls, tokens):
        return cls(parse_condition(tokens))

    def apply(self, table, tables):
        holds = self.condition.predicate(table)
        return Table(table.columns, [row for row in table.rows if holds(row)])


@dataclass
class SortKey:
    column: Column
    descending: bool

    @classmethod
    def parse(cls, tokens):
        return cls(Column(tokens.name()), tokens.accept("desc"))

    def order(self, rows, value_of):
        """Return the rows in order by the value that `value_of` gives each.

        Equal rows keep their order; rows with a missing value come last.
        """
        present = [row for row in rows if value_of(row) is not MISSING]
        missing = [row for row in rows if value_of(row) is MISSING]
        return sorted(present, key=value_of, reverse=self.descending) + missing


@dataclass
class Sort:
    keys: list[SortKey]

    @classmethod
    def parse(cls, tokens):
        return cls(tokens.comma_list(lambda: SortKey.parse(tokens)))

    def apply(self, table, tables):
        readers = [key.column.reader(table) for key in self.keys]
        # All values are read before any sorting, row by row.
        keyed = [([read(row) for read in readers], row) for row in table.rows]
        # Sorting is stable: the first key, applied last, weighs the most.
        for position, key in reversed(list(enumerate(self.keys))):
            keyed = key.order(keyed, lambda pair: pair[0][position])
        return Table(table.columns, [row for _, row in keyed])


@dataclass
class Renaming:
    old: str
    new: str

    @classmethod
    def parse(cls, tokens):
        old = tokens.name()
        tokens.expect("as")
        return cls(old, tokens.name())


@dataclass
class Rename:
    renamings: list[Renaming]

    @classmethod
    def parse(cls, tokens):
        renamings = tokens.comma_list(lambda: Renaming.parse(tokens))
        if len({name_key(r.old) for r in renamings}) < len(renamings):
            raise BadQuery()
        return cls(renamings)

    def apply(self, table, tables):
        columns = list(table.columns)
        # Old names are looked up in the incoming table: all happen at once.
        for renaming in self.renamings:
            columns[table.column_index(renaming.old)] = renaming.new
        return Table(columns, table.rows)


@dataclass
class Let:
    name: str
    calculation: Calculation

    @classmethod
    def parse(cls, tokens):
        name = tokens.name()
        tokens.expect("=")
        return cls(name, parse_calculation(tokens))

    def apply(self, table, tables):
        read = self.calculation.reader(table)
        columns = [*table.columns, self.name]
        check_distinct(columns)  # before any error in a value
        return Table(columns, [[*row, read(row)] for row in table.rows])


@dataclass
class Output:
    """A calculation of `group` together with the name of its column."""
    aggregate: Aggregate
    name: str

    @classmethod
    def parse(cls, tokens):
        aggregate = parse_aggregate(tokens)
        tokens.expect("as")
        return cls(aggregate, tokens.name())


@dataclass
class Group:
    columns: list[str]
    outputs: list[Output]

    @classmethod
    def parse(cls, tokens):
        columns = tokens.names()
        tokens.expect(":")
        return cls(columns, tokens.comma_list(lambda: Output.parse(tokens)))

    def apply(self, table, tables):
        indexes = _distinct_indexes(table, self.columns)
        readers = [output.aggregate.reader(table) for output in self.outputs]
        columns = [*_picked(table.columns, indexes),
                   *(output.name for output in self.outputs)]
        check_distinct(columns)  # before any error in a value
        # All values are read here, row by row from the top, so that the first
        # error is found before any group is worked out.
        read_rows = [(_combination(row, indexes), [read(row) for read in readers])
                     for row in table.rows]
        groups = _gathered(read_rows, lambda pair: pair[0])
        return Table(columns, [[*key, *self._outcomes(members)]
                               for key, members in groups.items()])

    def _outcomes(self, members):
        contributions = zip(*(values for _, values in members))
        return [output.aggregate.outcome(values)
                for output, values in zip(self.outputs, contributions)]


@dataclass
class Pivot:
    """Make a column out of every value of one column."""
    column: str
    aggregate: Aggregate

    @classmethod
    def parse(cls, tokens):
        column = tokens.name()
        tokens.expect(":")
        return cls(column, parse_aggregate(tokens))

    def apply(self, table, tables):
        pivot = table.column_index(self.column)
        read = self.aggregate.reader(table)
        named = {pivot, *map(table.column_index, self.aggregate.column_names())}
        kept = [i for i in range(len(table.columns)) if i not in named]
        rows = [row for row in table.rows if row[pivot] is not MISSING]
        headings = sorted({row[pivot] for row in rows})
        columns = [*_picked(table.columns, kept), *map(shown_value, headings)]
        check_distinct(columns)  # before any error in a value
        cells = self._cells(rows, kept, pivot, read)
        combinations = dict.fromkeys(_combination(row, kept) for row in rows)
        return Table(columns, [
            [*key, *(self.aggregate.outcome(cells.get((key, heading), []))
                     for heading in headings)]
            for key in combinations])

    def _cells(self, rows, kept, pivot, read):
        """Map each (combination, value of the pivot column) to what its rows
        contribute, reading row by row from the top.
        """
        read_rows = [((_combination(row, kept), row[pivot]), read(row))
                     for row in rows]
        gathered = _gathered(read_rows, lambda pair: pair[0])
        return {cell: [value for _, value in members]
                for cell, members in gathered.items()}


@dataclass
class Join:
    table_name: str
    left: str  # a column of the rows so far
    right: str  # a column of the named table

    @classmethod
    def parse(cls, tokens):
        table_name = tokens.name()
        tokens.expect("on")
        left = tokens.name()
        tokens.expect("=")
        return cls(table_name, left, tokens.name())

    def apply(self, table, tables):
        other = find_table(tables, self.table_name)
        left = table.column_index(self.left)
        right = other.column_index(self.right)
        kept = [i for i in range(len(other.columns)) if i != right]
        columns = [*table.columns, *_picked(other.columns, kept)]
        partners = _rows_by_value(other.rows, right)
        rows = [[*row, *_picked(partner, kept)]
                for row in table.rows
                for partner in partners.get(row[left], [])]
        return Table(columns, rows)


def _rows_by_value(rows, index):
    """Map each value in this column to its rows, in their order.

    A missing value equals nothing (see requirement 4), so it is left out.
    """
    found = {}
    for row in rows:
        if row[index] is not MISSING:
            found.setdefault(row[index], []).append(row)
    return found


@dataclass
class Append:
    """Put the rows of another table below the rows so far."""
    table_name: str

    @classmethod
    def parse(cls, tokens):
        return cls(tokens.name())

    def apply(self, table, tables):
        other = find_table(tables, self.table_name)
        present = {name_key(column) for column in table.columns}
        added = [column for column in other.columns
                 if name_key(column) not in present]
        columns = [*table.columns, *added]
        rows = [[*row, *[MISSING] * len(added)] for row in table.rows]
        return Table(columns, [*rows, *_rows_under(other, columns)])


def _rows_under(table, columns):
    """Return the rows of the table with their cells under these columns.

    Cells are matched by column name; where the table has none, it is missing.
    """
    own = {name_key(column): i for i, column in enumerate(table.columns)}
    sources = [own.get(name_key(column)) for column in columns]
    return [[MISSING if i is None else row[i] for i in sources]
            for row in table.rows]


@dataclass
class First:
    """Keep the first rows, counting separately for each combination."""
    count: int
    columns: list[str]  # none: all rows are counted together

    @classmethod
    def parse(cls, tokens):
        count = tokens.whole_number()
        return cls(count, tokens.names() if tokens.accept("by") else [])

    def apply(self, table, tables):
        indexes = _distinct_indexes(table, self.columns)
        # The positions of the rows of each combination, from the top.
        positions = _gathered(
            range(len(table.rows)),
            lambda position: _combination(table.rows[position], indexes))
        kept = {position for members in positions.values()
                for position in self._kept(members)}
        rows = [row for position, row in enumerate(table.rows)
                if position in kept]
        return Table(table.columns, rows)

    def _kept(self, members):
        return members[:self.count]


class Last(First):
    """Like First, but keeping the last rows."""

    def _kept(self, members):
        # Not members[-self.count:], which would keep all rows for 0.
        return members[max(len(members) - self.count, 0):]


STAGES = {"select": Select, "where": Where, "sort": Sort, "rename": Rename,
          "let": Let, "group": Group, "pivot": Pivot, "join": Join,
          "first": First, "last": Last, "append": Append}
