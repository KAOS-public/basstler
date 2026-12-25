"""The values in table cells and queries, and how they are shown.

A value is a pair (kind, content), so that Python's own comparison of pairs
puts every number before every text and never finds the two equal. The missing
value is MISSING (None): test for it before comparing or working with a value.

Table cells hold values. Numbers are exact fractions, also after dividing; round
only when printing them, with `shown_value`.
"""
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from errors import BadQuery
from tokens import NUMBER, QUOTED_TEXT, is_name

NUMBER_KIND, TEXT_KIND = 0, 1
MISSING = None


def number_value(written):
    # By way of Decimal, which reads any number of digits.
    return NUMBER_KIND, Fraction(Decimal(written))


def whole_number_value(number):
    """Return the value of an int, such as a count."""
    # A Fraction, as dividing ints would not be exact.
    return NUMBER_KIND, Fraction(number)


def text_value(text):
    """Return the value of a text; one without characters is missing."""
    return (TEXT_KIND, text) if text else MISSING


def quoted_value(written):
    """Return the value of a text in double quotes, as queries and cells hold it."""
    return text_value(written[1:-1].replace('""', '"'))


def cell_value(cell):
    """Return the value of a cell of an input table, given as written."""
    if QUOTED_TEXT.fullmatch(cell):
        return quoted_value(cell)
    return number_value(cell) if NUMBER.fullmatch(cell) else text_value(cell)


def shown_number(number):
    """Return a Fraction as a result shows it, with at most 2 decimals."""
    # Adding a half and cutting off takes the middle away from zero.
    hundredths = int(abs(number) * 100 + Fraction(1, 2))
    # By way of Decimal, which writes any number of digits.
    digits = str(Decimal(hundredths)).zfill(3)
    shown = f"{digits[:-2]}.{digits[-2:]}".rstrip("0").rstrip(".")
    return f"-{shown}" if number < 0 and hundredths else shown


def shown_value(value):
    """Return a value as a result shows it."""
    if value is MISSING:
        return ""
    kind, content = value
    return shown_number(content) if kind == NUMBER_KIND else content


def printed_field(shown):
    """Return a column name or shown value as it stands in a result line."""
    # Tabs count as spaces.
    if "," in shown or '"' in shown or shown != shown.strip(" \t"):
        doubled = shown.replace('"', '""')
        return f'"{doubled}"'
    return shown


@dataclass
class Column:
    name: str

    def reader(self, table):
        """Return a function giving this operand's value in a row."""
        index = table.column_index(self.name)
        return lambda row: row[index]


@dataclass
class Constant:
    value: tuple | None

    def reader(self, table):
        return lambda row: self.value


def parse_operand(token):
    if is_name(token):
        return Column(token)
    if NUMBER.fullmatch(token):
        return Constant(number_value(token))
    if QUOTED_TEXT.fullmatch(token):
        return Constant(quoted_value(token))
    raise BadQuery()
