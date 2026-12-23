"""Amounts: how they are written, and how numbers are printed.

Numbers are kept as exact fractions. Only printing rounds them.
"""

import re
import sys
from fractions import Fraction

# An amount may have any number of digits; Python limits them by default.
sys.set_int_max_str_digits(0)

BLANKS = " \t"

# A pattern for a whole number from 1 up.
WHOLE_PATTERN = r"[1-9][0-9]*"
_DECIMAL = rf"(?:0|{WHOLE_PATTERN})\.[0-9]+"
_FRACTION = rf"{WHOLE_PATTERN}/{WHOLE_PATTERN}"
_MIXED = rf"(?:{WHOLE_PATTERN}[{BLANKS}]+)?{_FRACTION}"
# A pattern for every way to write an amount. It also matches decimal
# zeros, such as 0.0, which read_amount turns down.
AMOUNT_PATTERN = rf"(?:{_MIXED}|{_DECIMAL}|{WHOLE_PATTERN})"


def read_amount(written):
    """Return the value of a match of AMOUNT_PATTERN, or None for zero."""
    # A whole number before a fraction is added to it.
    return sum(map(Fraction, written.split())) or None


def read_whole(written):
    """Return a whole number from 1 up, or None if it is not written as one."""
    return int(written) if re.fullmatch(WHOLE_PATTERN, written) else None


def format_number(number):
    """Return a number from 0 up as it is printed."""
    # Hundredths, rounded to the nearest, a half upwards.
    hundredths = (200 * number.numerator + number.denominator) // (
        2 * number.denominator
    )
    if number and not hundredths:
        hundredths = 1  # something is never printed as 0
    whole, decimals = divmod(hundredths, 100)
    return f"{whole}.{decimals:02}".rstrip("0").rstrip(".")
