"""The stage `group`: one row for all rows with the same values in some columns."""

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction

from table import Table, values_at
from values import MISSING, Column, Constant, number_key, number_of


def _row_count(inputs):
    return number_key(Fraction(len(inputs)))


def _sum(numbers):
    # As with `+`, a missing value makes the result missing.
    if MISSING in numbers:
        return MISSING
    return number_key(sum(numbers, Fraction(0)))


def _average(numbers):
    total = number_of(_sum(numbers))
    return MISSING if total is MISSING else number_key(total / len(numbers))


def _first_in_order(choose):
    """Returns a function that chooses among the values that `<` can order."""

    def combine(keys):
        # A missing value has no place in the order of `<`.
        return choose((key for key in keys if key is not MISSING), default=MISSING)

    return combine


@dataclass(frozen=True)
class Function:
    takes_column: bool
    take: Callable  # makes the input of one row from the key in its column
    combine: Callable  # makes the key of the result from the inputs of a group


_FUNCTIONS = {
    "count": Function(False, lambda key: key, _row_count),
    # number_of reports a text as soon as its row is read.
    "sum": Function(True, number_of, _sum),
    "average": Function(True, number_of, _average),
    "min": Function(True, lambda key: key, _first_in_order(min)),
    "max": Function(True, lambda key: key, _first_in_order(max)),
}


@dataclass(frozen=True)
class Aggregation:
    """A calculation on many rows: a function and what it reads of each row."""

    function: Function
    source: Column | Constant  # a constant if the function takes no column

    def column_names(self):
        """Returns the names of the columns that are written in it."""
        return [self.source.name] if self.function.takes_column else []

    def reader(self, table):
        """Returns a function from a row of the table to the input of the row."""
        read = self.source.reader(table)
        return lambda row: self.function.take(read(row))


@dataclass(frozen=True)
class Summary:
    """One calculation on the rows of a group, and the name of its column."""

    aggregation: Aggregation
    name: str


@dataclass(frozen=True)
class Group:
    columns: list
    summaries: list

    def apply(self, table, tables):
        # A column that is named again, in whatever letters, is taken once.
        indexes = dict.fromkeys(table.column_index(name) for name in self.columns)
        readers = [
            summary.aggregation.reader(table) for summary in self.summaries
        ]
        groups = grouped_inputs(table.rows, indexes, readers)
        columns = [table.columns[index] for index in indexes]
        columns += [summary.name for summary in self.summaries]
        rows = [self._row(values, inputs) for values, inputs in groups.items()]
        return Table(columns, rows)

    def _row(self, values, inputs):
        """Returns the row of the group with these values and inputs of rows."""
        results = [
            summary.aggregation.function.combine(of_summary)
            for summary, of_summary in zip(self.summaries, zip(*inputs))
        ]
        return [*values, *results]


def grouped_inputs(rows, indexes, readers):
    """Returns the inputs of the rows for each combination of group values.

    The combinations stand in the order in which they first appear.
    """
    groups = {}
    for row in rows:
        values = values_at(row, indexes)
        groups.setdefault(values, []).append([read(row) for read in readers])
    return groups


def parse_group(tokens):
    columns = tokens.list_of(tokens.name)
    tokens.expect(":")
    return Group(columns, tokens.list_of(lambda: _parse_summary(tokens)))


def _parse_summary(tokens):
    aggregation = parse_aggregation(tokens)
    tokens.expect("as")
    return Summary(aggregation, tokens.name())


def parse_aggregation(tokens):
    """Parses a calculation on many rows, like `count()` or `sum(amount)`."""
    function = tokens.one_of(_FUNCTIONS)
    tokens.expect("(")
    source = Column(tokens.name()) if function.takes_column else Constant(MISSING)
    tokens.expect(")")
    return Aggregation(function, source)
