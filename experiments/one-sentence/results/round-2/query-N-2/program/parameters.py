"""Values given on the command line and their use in queries as `$<name>`.

The given values are kept in a dict by the `name_key` of their names.
"""
from dataclasses import dataclass

from errors import QueryError
from table import name_key
from tokens import NAME, NUMBER
from values import number_value, text_value


def read_arguments(arguments):
    """Return the values set by `--set <name>=<value>` pairs.

    Return None if the arguments are anything else.
    """
    if len(arguments) % 2:
        return None
    given = {}
    for option, setting in zip(arguments[::2], arguments[1::2]):
        name, equals, written = setting.partition("=")
        if option != "--set" or not equals or not NAME.fullmatch(name):
            return None
        given[name_key(name)] = _given_value(written)
    return given


def _given_value(written):
    # Not values.cell_value: quotes are part of a given text.
    return (number_value(written) if NUMBER.fullmatch(written)
            else text_value(written))


@dataclass
class Parameter:
    """An operand written `$<name>`."""
    name: str  # as the query writes it, without the `$`
    given: dict

    def reader(self, table):
        """Return a function giving the value, which is the same in every row."""
        # Looked up here, together with the column names.
        key = name_key(self.name)
        if key not in self.given:
            raise QueryError(f"unknown value {self.name}")
        value = self.given[key]
        return lambda row: value
