"""The stage `group`: one row for each combination of values in some columns.

Every calculation reads a value from each row of a group and then makes one
result of these values. Missing values are left out of all but `count()`; a
calculation left with no value gives a missing one.
"""

from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

from calculation import Column, check_number
from table import Table
from values import cell_of, number_key


def total(keys):
    return number_key(sum(key[1] for key in keys))


def average(keys):
    return number_key(total(keys)[1] / len(keys))


def grouped(items, key_of, value_of):
    """Maps each key, in order of appearance, to the values of its items."""
    groups = {}
    for item in items:
        groups.setdefault(key_of(item), []).append(value_of(item))
    return groups


@dataclass
class Count:
    def column_names(self):
        return []

    def value_reader(self, table):
        return lambda row: None

    def result(self, values):
        return number_key(Fraction(len(values)))


@dataclass
class Summary:
    """A calculation over the present values of one column."""

    column: Column
    combine: Callable
    numbers_only: bool

    def column_names(self):
        return [self.column.name]

    def value_reader(self, table):
        key = self.column.key_reader(table)
        if not self.numbers_only:
            return key
        return lambda row: check_number(key(row))

    def result(self, values):
        present = [value for value in values if value is not None]
        return self.combine(present) if present else None


@dataclass
class Group:
    columns: list
    calculations: list
    names: list  # of the calculations' columns

    def apply(self, table, tables):
        headings = table.select(self.columns).columns
        rows = [
            self._row(combination, members)
            for combination, members in self._members(table).items()
        ]
        return Table([*headings, *self.names], rows)

    def _members(self, table):
        """Maps each combination, in order of appearance, to its rows' values.

        Rows are read from top to bottom, so the first text that is not a
        number is the one reported.
        """
        combination_of = table.combination_reader(self.columns)
        readers = [item.value_reader(table) for item in self.calculations]
        return grouped(
            table.rows, combination_of, lambda row: [read(row) for read in readers]
        )

    def _row(self, combination, members):
        results = [
            calculation.result(values)
            for calculation, values in zip(self.calculations, zip(*members))
        ]
        return [cell_of(key) for key in (*combination, *results)]
