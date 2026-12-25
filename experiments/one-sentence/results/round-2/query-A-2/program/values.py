"""What cells and written values are, and the keys they are compared by.

A cell is a string or an exact number that was calculated. A string that
looks like a number stands for that number, unless it is a Text. A missing
value is a string with no characters; its key is None.
Numbers are rounded only when shown; cells and keys keep the exact value.
"""

import re
from decimal import Decimal
from fractions import Fraction

NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
# A text in double quotes; each double quote inside it is written twice.
TEXT = re.compile(r'"[^"]*(?:""[^"]*)*"')

# The first part of a key: all numbers sort before all texts.
NUMBER_KIND = 0
TEXT_KIND = 1


class Text(str):
    """A cell that is a text even if it looks like a number."""


def unquoted(text):
    """Returns what a text in double quotes stands for."""
    return text[1:-1].replace('""', '"')


def quoted(text):
    """Returns a text as results write it: in double quotes only if needed."""
    needs_quotes = (
        "," in text or '"' in text or text.startswith(" ") or text.endswith(" ")
    )
    if not needs_quotes:
        return text
    doubled = text.replace('"', '""')
    return f'"{doubled}"'


def number_key(number):
    """Takes a number as written or as a Fraction.

    Going through Decimal reads written numbers of any length.
    """
    if isinstance(number, str):
        number = Fraction(Decimal(number))
    return (NUMBER_KIND, number)


def text_key(text):
    """Texts sort after all numbers, then by character code."""
    return (TEXT_KIND, text) if text else None


def is_text(key):
    return key is not None and key[0] == TEXT_KIND


def cell_key(cell):
    if isinstance(cell, Text):
        return text_key(cell)
    if isinstance(cell, Fraction) or NUMBER.fullmatch(cell):
        return number_key(cell)
    return text_key(cell)


def cell_of(key):
    """Returns the cell holding the value that has this key."""
    if key is None:
        return ""
    return Text(key[1]) if is_text(key) else key[1]


def rounded(number):
    """Writes a Fraction with 2 decimals, halves rounded away from zero.

    Unlike str, Decimal writes integers of any length.
    """
    hundredths = int(abs(number) * 100 + Fraction(1, 2))
    digits = str(Decimal(hundredths)).zfill(3)
    sign = "-" if number < 0 and hundredths else ""
    return f"{sign}{digits[:-2]}.{digits[-2:]}"


def shown_number(number):
    """Writes a Fraction as results show it: without needless zeros."""
    return rounded(number).rstrip("0").rstrip(".")


def text_of(key):
    """Returns the text that the value with this key, not a missing one, is
    used as: a number gives what a result would show for it.
    """
    return key[1] if is_text(key) else shown_number(key[1])


def shown(cell):
    """Returns a cell as results show it; only numbers are rewritten."""
    key = cell_key(cell)
    if key is None or is_text(key):
        return cell
    return shown_number(key[1])
