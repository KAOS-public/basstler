"""The stage `pivot`: a column for every value of a column.

The columns not named in the stage stay, with one row for each combination of
their values. A new column's cell holds the calculation over the rows with its
value and the row's combination; without such rows it is missing.
"""

from dataclasses import dataclass
from operator import itemgetter

from group import Count, Summary, grouped
from table import Table
from values import Text, cell_key, cell_of, text_of


def heading(key):
    """Returns the name of the column for a value: the value as it is shown.

    It is a Text, so that a text such as "007" is not shown as a number.
    """
    return Text(text_of(key))


@dataclass
class Pivot:
    column: str
    calculation: Count | Summary

    def apply(self, table, tables):
        index = table.column_index(self.column)
        table = table.filter(lambda row: cell_key(row[index]) is not None)
        kept = table.pick(self._kept_indexes(table))
        members = self._members(table, index, kept)
        values = sorted({cell_key(row[index]) for row in table.rows})
        rows = [
            self._row(combination, pairs, values)
            for combination, pairs in members.items()
        ]
        return Table([*kept.columns, *map(heading, values)], rows)

    def _kept_indexes(self, table):
        """Returns where the columns stand that the stage does not name."""
        names = [self.column, *self.calculation.column_names()]
        named = {table.column_index(name) for name in names}
        return [i for i in range(len(table.columns)) if i not in named]

    def _members(self, table, index, kept):
        """Maps each combination of the kept values, in order of appearance,
        to a pair for each of its rows: the value that picks the new column
        and the value to calculate with.
        """
        read = self.calculation.value_reader(table)
        return grouped(
            zip(kept.rows, table.rows),
            lambda both: tuple(map(cell_key, both[0])),
            lambda both: (cell_key(both[1][index]), read(both[1])),
        )

    def _row(self, combination, pairs, values):
        found = grouped(pairs, itemgetter(0), itemgetter(1))
        results = [
            self.calculation.result(found[value]) if value in found else None
            for value in values
        ]
        return [cell_of(key) for key in (*combination, *results)]
