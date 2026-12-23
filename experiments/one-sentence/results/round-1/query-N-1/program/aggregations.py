"""Aggregations: what `group` and `pivot` work out over several rows."""

from collections.abc import Callable
from dataclasses import dataclass

from table import QueryError
from values import NUMBER, Column, Constant, number_key, number_of


def _count(keys):
    return (NUMBER, len(keys))


def _sum(keys):
    return (NUMBER, sum(number_of(key) for key in keys))


def _average(keys):
    _, total = _sum(keys)
    return (NUMBER, total / len(keys))


@dataclass(frozen=True)
class Function:
    # Gives one key for one or more keys, none of them missing.
    combine: Callable
    numbers_only: bool = False


# The functions that take a column, by their words.
FUNCTIONS = {
    "sum": Function(_sum, numbers_only=True),
    "average": Function(_average, numbers_only=True),
    "min": Function(min),
    "max": Function(max),
}


@dataclass(frozen=True)
class Aggregation:
    # What is read in each row.
    value: Column | Constant
    function: Function

    def column_names(self):
        """Return the columns that the aggregation names."""
        return [self.value.name] if isinstance(self.value, Column) else []

    def bind(self, table):
        """Return what reads and checks the key of one row."""
        read = self.value.bind(table)
        if not self.function.numbers_only:
            return read
        return lambda row: _check_number(read(row))

    def work_out(self, keys):
        """Return the outcome for the keys read in the rows of one group."""
        present = [key for key in keys if key is not None]
        return self.function.combine(present) if present else None


def _check_number(key):
    """Return the key unchanged, reporting a text at once."""
    if key is not None:
        number_of(key)
    return key


def take_aggregation(tokens):
    """Consume `count()` or a function with its column in parentheses."""
    word = tokens.take()
    tokens.expect("(")
    if word == "count":
        # Every row has this value, so none is left out of the count.
        aggregation = Aggregation(Constant(number_key("1")), Function(_count))
    elif word in FUNCTIONS:
        aggregation = Aggregation(Column(tokens.take_name()), FUNCTIONS[word])
    else:
        raise QueryError("bad query")
    tokens.expect(")")
    return aggregation
