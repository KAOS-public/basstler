"""Amounts: how they are written, and how numbers are printed.

Numbers are kept as exact fractions; only printing rounds them.
"""

import math
from fractions import Fraction

WHOLE_PATTERN = r"[1-9][0-9]*"
_DECIMAL = r"(?:0|[1-9][0-9]*)\.[0-9]+"
_FRACTION = rf"(?:{WHOLE_PATTERN}[ \t]+)?{WHOLE_PATTERN}/{WHOLE_PATTERN}"
# Every way to write an amount. Zero fits too, as a decimal number.
AMOUNT_PATTERN = rf"(?:{_FRACTION}|{_DECIMAL}|{WHOLE_PATTERN})"


def amount_value(text):
    """Return the exact value of a text that fits AMOUNT_PATTERN."""
    # "1 1/2" is the sum of its two parts.
    return sum(Fraction(part) for part in text.split())


def format_number(value):
    """Round a number, not negative, to two decimals, a half upwards."""
    hundredths = math.floor(value * 100 + Fraction(1, 2))
    whole, decimals = divmod(hundredths, 100)
    return f"{whole}.{decimals:02}".rstrip("0").rstrip(".")


def format_amount(amount):
    """Like format_number, but an amount never shows as 0."""
    return format_number(max(amount, Fraction(1, 100)))
