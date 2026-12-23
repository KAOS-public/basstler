"""The values of cells and queries, their order and how they are shown.

The key of a missing value is None, so that it cannot be ordered by accident.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from table import Name, QueryError

# How a number is written, both in a cell and in a query.
NUMBER_PATTERN = r"-?[0-9]+(?:\.[0-9]+)?"

_NUMBER = re.compile(NUMBER_PATTERN)

# A text in double quotes, both in a cell and in a query: each double quote
# inside it is written twice.
QUOTED_PATTERN = r'"[^"]*(?:""[^"]*)*"'

# A key is what values are compared by: every number is less than every text.
NUMBER, TEXT = 0, 1
Key = tuple[int, Fraction | str] | None

def number_of(key):
    """Return the number of a key that is not missing; a text is an error."""
    kind, content = key
    if kind != NUMBER:
        raise QueryError(f"not a number: {content}")
    return content


# A cell of a table is the text of an unquoted input cell, or else a key, read
# from a quoted input cell or worked out by a stage: that keeps numbers exact and
# quoted texts texts.
Cell = str | Key


def number_key(written):
    # Fractions stay exact, also in arithmetic. The way through Decimal allows
    # any number of digits, which `Fraction(written)` does not.
    return (NUMBER, Fraction(Decimal(written)))


def text_key(text):
    # An empty cell, `""` and every other text without characters are missing.
    return (TEXT, text) if text else None


def unquote(quoted):
    """Return the text that stands in double quotes."""
    return quoted[1:-1].replace('""', '"')


def quote_if_needed(text):
    """Return a column name or a shown cell as it stands in a result."""
    if "," in text or '"' in text or text != text.strip(" "):
        doubled = text.replace('"', '""')
        return f'"{doubled}"'
    return text


def is_number(text):
    return bool(_NUMBER.fullmatch(text))


def cell_key(cell):
    if not isinstance(cell, str):
        return cell
    return number_key(cell) if is_number(cell) else text_key(cell)


def _hundredths(number):
    """Round the size of a number to whole hundredths, a middle one upwards."""
    size = abs(number)
    return (200 * size.numerator + size.denominator) // (2 * size.denominator)


def format_number(number):
    """Show an exact number with at most 2 decimals."""
    hundredths = _hundredths(number)
    whole, decimals = divmod(hundredths, 100)
    sign = "-" if number < 0 and hundredths else ""
    # `str` of a very long int is refused by Python, that of a Decimal is not.
    tail = f".{decimals:02}".rstrip("0").rstrip(".")
    return f"{sign}{Decimal(whole)}{tail}"


def show_cell(cell):
    """Return a cell as a result shows it."""
    key = cell_key(cell)
    if key is None:
        return ""
    kind, content = key
    return format_number(content) if kind == NUMBER else content


# A value of a query is bound to a table and then gives the key for each row.


@dataclass(frozen=True)
class Column:
    name: Name

    def bind(self, table):
        index = table.column_index(self.name)
        return lambda row: cell_key(row[index])


@dataclass(frozen=True)
class Constant:
    key: Key

    def bind(self, table):
        return lambda row: self.key


@dataclass(frozen=True)
class UnknownValue:
    """A `$` name that was not set."""

    name: Name

    def bind(self, table):
        raise QueryError(f"unknown value {self.name}")
