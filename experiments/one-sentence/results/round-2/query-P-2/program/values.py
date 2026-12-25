"""The values that a query works with, and the order among them.

A value is kept as its sort key, in the cells of a table too.
"""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from errors import NotANumber, UnknownValue
from lexis import (
    is_name,
    is_number,
    is_quoted,
    is_value_use,
    name_key,
    unquoted,
)

# The key of a missing value. It takes no part in the order of the other keys.
MISSING = None

# Keys start with their kind, so every number is less than every text.
_NUMBER_KIND = 0
_TEXT_KIND = 1


def number_key(number):
    """Returns the key of an exact number, given as a Fraction."""
    return _NUMBER_KIND, number


def text_key(text):
    """Returns the key of a text; a text without characters is missing."""
    return (_TEXT_KIND, text) if text else MISSING


def cell_key(cell):
    """Returns the key of a written cell: by value if a number, else as text."""
    if is_number(cell):
        # By way of Decimal, as that reads numbers of any length.
        return number_key(Fraction(Decimal(cell)))
    return text_key(cell)


def quoted_key(word):
    """Returns the key of a quoted word, which is a text even if like a number."""
    return text_key(unquoted(word))


def is_number_key(key):
    return key is not MISSING and key[0] == _NUMBER_KIND


def number_of(key):
    """Returns the number of the key, or MISSING; a text is an error."""
    if key is MISSING:
        return MISSING
    kind, content = key
    if kind == _TEXT_KIND:
        raise NotANumber(content)
    return content


@dataclass(frozen=True)
class Constant:
    key: tuple | None

    def reader(self, table):
        """Returns a function from a row of the table to the key."""
        return lambda row: self.key


@dataclass(frozen=True)
class Column:
    name: str

    def reader(self, table):
        """Returns a function from a row of the table to the key."""
        index = table.column_index(self.name)
        return lambda row: row[index]


@dataclass(frozen=True)
class UnsetValue:
    """The use of a value that was not set at the start."""

    name: str

    def reader(self, table):
        # Raised here and not by the parser, as it is an error about a name.
        raise UnknownValue(self.name)


def _given_value(name, given):
    key = name_key(name)
    return Constant(given[key]) if key in given else UnsetValue(name)


def parse_value(token, given):
    """Returns the value that the token stands for, or None if it is none.

    given holds the keys of the values set at the start, by their name keys.
    """
    if is_value_use(token):
        return _given_value(token[1:], given)
    if is_quoted(token):
        return Constant(quoted_key(token))
    if is_number(token):
        return Constant(cell_key(token))
    if is_name(token):
        return Column(token)
    return None
