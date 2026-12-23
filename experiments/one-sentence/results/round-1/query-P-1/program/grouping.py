"""The calculations of `group` and `pivot`: each makes one value from rows.

Missing values are left out, as `<` does not order them and they add nothing.
A calculation that is left without any value gives a missing value.
"""

from collections.abc import Callable
from dataclasses import dataclass

from values import (
    MISSING,
    Column,
    Constant,
    number_key,
    require_number,
)


def count_of(keys):
    return number_key(len(keys))


def sum_of(keys):
    return number_key(sum(number for _, number in keys))


def average_of(keys):
    return number_key(sum_of(keys)[1] / len(keys))


@dataclass(frozen=True)
class Function:
    combine: Callable  # makes one key out of one or more keys
    takes_column: bool = True
    check: Callable = lambda key: key  # rejects a key that cannot be combined


FUNCTIONS = {
    "count": Function(count_of, takes_column=False),
    "sum": Function(sum_of, check=require_number),
    "average": Function(average_of, check=require_number),
    "min": Function(min),
    "max": Function(max),
}
# What a function without a column is given: one value for every row.
EVERY_ROW = Constant(number_key(1))


@dataclass(frozen=True)
class Measure:
    """A function together with the value that it takes from every row."""

    function: Function
    value: Column | Constant

    def column_names(self):
        """Returns the names of the columns that are read."""
        return [self.value.name] if isinstance(self.value, Column) else []

    def reader(self, table):
        """Returns a function that gives the checked key of a row."""
        read = self.value.reader(table)
        return lambda row: self.function.check(read(row))

    def combine(self, keys):
        """Returns the key for a group, given the keys read from its rows."""
        present = [key for key in keys if key is not MISSING]
        return self.function.combine(present) if present else MISSING


@dataclass(frozen=True)
class Aggregate(Measure):
    """A measure of `group`, with the name of the column that it makes."""

    name: str
