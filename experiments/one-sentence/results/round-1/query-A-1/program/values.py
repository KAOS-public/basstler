"""What cells and written values are worth, and how they are shown.

A value is a pair whose first part puts every number before every text:
(0, exact number) or (1, text). A missing value, written as no characters,
is MISSING instead.
"""
import re
from decimal import Decimal
from fractions import Fraction

NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
MISSING = None


def is_number(text):
    return NUMBER.fullmatch(text) is not None


def number_value(text):
    # By way of Decimal, which reads any number of digits.
    return 0, Fraction(Decimal(text))


def text_value(text):
    return (1, text) if text else MISSING


def cell_value(cell):
    return number_value(cell) if is_number(cell) else text_value(cell)


def is_text(value):
    return value is not MISSING and value[0] == 1


def shown_number(number):
    """A number rounded to at most 2 decimals, the middle away from zero."""
    hundredths = int(abs(number) * 100 + Fraction(1, 2))
    # By way of Decimal, which writes any number of digits.
    digits = str(Decimal(hundredths)).zfill(3)
    trimmed = f"{digits[:-2]}.{digits[-2:]}".rstrip("0").rstrip(".")
    return f"-{trimmed}" if number < 0 and hundredths else trimmed


def shown(value):
    """A value as results show it."""
    if value is MISSING:
        return ""
    return value[1] if is_text(value) else shown_number(value[1])
