"""The values of cells and calculations and the order between them.

Every value is held as its key: numbers before texts, numbers by their exact
value, texts by character code. A missing value has no key of its own: its key
is `MISSING`, and no comparison with it is true.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from errors import NotANumber, UnknownValue

NUMBER_PATTERN = r"-?[0-9]+(?:\.[0-9]+)?"
_NUMBER_RANK = 0
_TEXT_RANK = 1
MISSING = None


def is_number(text):
    return re.fullmatch(NUMBER_PATTERN, text) is not None


def text_key(text):
    """The key of a text, even of one that looks like a number.

    A text without characters is a missing value.
    """
    return (_TEXT_RANK, text) if text else MISSING


def number_key(number):
    """The key of a number, which is always held exactly."""
    return (_NUMBER_RANK, Fraction(number))


def is_text(key):
    return key is not MISSING and key[0] == _TEXT_RANK


def require_number(key):
    """Returns the key unless it is that of a text."""
    if is_text(key):
        raise NotANumber(key[1])
    return key


def cell_key(cell):
    """The key of a cell or of a written number: its form decides its kind."""
    if is_number(cell):
        return number_key(Decimal(cell))
    return text_key(cell)


def shown_number(number):
    """Returns a number rounded to at most 2 decimals, halves away from zero."""
    hundredths, rest = divmod(abs(number.numerator) * 100, number.denominator)
    if 2 * rest >= number.denominator:
        hundredths += 1
    whole, decimals = divmod(hundredths, 100)
    sign = "-" if number < 0 and hundredths else ""
    # Unlike `int`, `Decimal` turns numbers of any length into text.
    text = f"{sign}{Decimal(whole)}.{decimals:02d}"
    return text.rstrip("0").rstrip(".")


def shown_key(key):
    """Returns the value as a result shows it; only numbers change.

    This text is for showing and for working with texts. It is rounded, so it
    must never be used to calculate or compare with the number.
    """
    if key is MISSING:
        return ""
    rank, value = key
    return value if rank == _TEXT_RANK else shown_number(value)


def shown(cell):
    """Returns a written cell, such as a heading, as a result shows it."""
    return shown_key(cell_key(cell))


class ShownName(str):
    """A column name made of a value, already as a result shows it."""


def shown_name(name):
    """Returns the name of a column as a result shows it."""
    # A text such as `007` must not be read as a number once more.
    return name if isinstance(name, ShownName) else shown(name)


def holds(relation, left, right):
    """Says whether two keys are in the relation; never if one is missing."""
    if left is MISSING or right is MISSING:
        return False
    return relation(left, right)


@dataclass(frozen=True)
class Column:
    name: str

    def reader(self, table):
        """Returns a function that gives the key of this value in a row."""
        index = table.column_index(self.name)
        return lambda row: row[index]


@dataclass(frozen=True)
class Constant:
    key: tuple | None

    def reader(self, table):
        return lambda row: self.key


@dataclass(frozen=True)
class UnsetValue:
    """A `$` name that stands for nothing; found out like an unknown column."""

    name: str

    def reader(self, table):
        raise UnknownValue(self.name)
