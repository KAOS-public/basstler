"""The stage `pivot`: a column for every value of a column."""

from dataclasses import dataclass

from display import ShownName, shown
from grouping import Aggregation, grouped_inputs, parse_aggregation
from table import Table
from values import MISSING


@dataclass(frozen=True)
class Pivot:
    column: str  # the column whose values become columns
    aggregation: Aggregation  # makes the cells of these columns

    def apply(self, table, tables):
        # The names are looked up in the order in which they are written.
        split = table.column_index(self.column)
        read = self.aggregation.reader(table)
        kept = self._kept_indexes(table)
        rows = [row for row in table.rows if row[split] is not MISSING]
        cells = self._cells(rows, [*kept, split], read)
        # A key of the cells is a combination of kept values and then the value.
        combinations = dict.fromkeys(key[:-1] for key in cells)
        values = sorted({key[-1] for key in cells})
        columns = [table.columns[index] for index in kept]
        # A text like a number must not be shown as a number in the header.
        columns += [ShownName(shown(value)) for value in values]
        return Table(columns, _spread(cells, combinations, values))

    def _kept_indexes(self, table):
        """Returns the indexes of the columns that the stage does not name."""
        names = [self.column, *self.aggregation.column_names()]
        named = {table.column_index(name) for name in names}
        return [index for index in range(len(table.columns)) if index not in named]

    def _cells(self, rows, indexes, read):
        """Returns the result for each combination of values in these columns."""
        groups = grouped_inputs(rows, indexes, [read])
        combine = self.aggregation.function.combine
        return {
            key: combine([value for (value,) in inputs])
            for key, inputs in groups.items()
        }


def _spread(cells, combinations, values):
    """Returns a row for each combination, with a cell for each of the values."""
    return [
        [*combination, *(cells.get((*combination, value), MISSING) for value in values)]
        for combination in combinations
    ]


def parse_pivot(tokens):
    column = tokens.name()
    tokens.expect(":")
    return Pivot(column, parse_aggregation(tokens))
