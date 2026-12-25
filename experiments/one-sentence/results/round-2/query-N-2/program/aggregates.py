"""The calculations of `group` and `pivot`, each working out one value from many rows."""
from collections.abc import Callable
from dataclasses import dataclass

from calculations import number_in
from errors import BadQuery
from values import (MISSING, NUMBER_KIND, Column, Constant,
                    whole_number_value)


@dataclass(frozen=True)
class Function:
    combine: Callable  # of one or more values, none of them missing
    needs_numbers: bool = False


def _total(values):
    return sum(map(number_in, values))


COUNT = Function(lambda values: whole_number_value(len(values)))
# The functions that are written with a column between the parentheses.
COLUMN_FUNCTIONS = {
    "sum": Function(lambda values: (NUMBER_KIND, _total(values)),
                    needs_numbers=True),
    "average": Function(
        lambda values: (NUMBER_KIND, _total(values) / len(values)),
        needs_numbers=True),
    "min": Function(min),
    "max": Function(max),
}
# What `count()` reads in every row: anything that is not missing.
EVERY_ROW = Constant((NUMBER_KIND, 1))


@dataclass
class Aggregate:
    function: Function
    operand: Column | Constant

    def column_names(self):
        """Return the names of the columns that the calculation is written with."""
        return [self.operand.name] if isinstance(self.operand, Column) else []

    def reader(self, table):
        """Return a function giving what a row contributes, after checking it."""
        read = self.operand.reader(table)
        if not self.function.needs_numbers:
            return read
        return lambda row: _number_or_missing(read(row))

    def outcome(self, values):
        """Return the value for the rows that contributed these values."""
        present = [value for value in values if value is not MISSING]
        return self.function.combine(present) if present else MISSING


def _number_or_missing(value):
    if value is not MISSING:
        number_in(value)  # raises for a text
    return value


def parse_aggregate(tokens):
    """Read one calculation such as `sum(age)`."""
    word = tokens.take()
    tokens.expect("(")
    if word == "count":
        function, operand = COUNT, EVERY_ROW
    elif word in COLUMN_FUNCTIONS:
        function, operand = COLUMN_FUNCTIONS[word], Column(tokens.name())
    else:
        raise BadQuery()
    tokens.expect(")")
    return Aggregate(function, operand)
