"""The stages `first` and `last`: only some of the rows, in all or per group."""

from collections import Counter
from dataclasses import dataclass

from table import Table, values_at


@dataclass(frozen=True)
class Limit:
    count: int
    columns: list  # rows are counted per combination of their values
    from_end: bool

    def apply(self, table, tables):
        indexes = [table.column_index(name) for name in self.columns]
        # The last rows are the first rows of the reversed table, reversed back.
        step = -1 if self.from_end else 1
        kept = _first_of_each(table.rows[::step], indexes, self.count)
        return Table(table.columns, kept[::step])


def _first_of_each(rows, indexes, count):
    """Returns the first `count` rows of each combination of values, in order.

    Without indexes there is only one combination, so all rows count together.
    """
    seen = Counter()
    kept = []
    for row in rows:
        values = values_at(row, indexes)
        if seen[values] < count:
            seen[values] += 1
            kept.append(row)
    return kept


def parse_first(tokens):
    return _parse_limit(tokens, from_end=False)


def parse_last(tokens):
    return _parse_limit(tokens, from_end=True)


def _parse_limit(tokens, from_end):
    count = tokens.count()
    columns = tokens.list_of(tokens.name) if tokens.accept("by") else []
    return Limit(count, columns, from_end)
