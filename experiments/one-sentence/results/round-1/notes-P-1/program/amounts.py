"""Amounts: how they are written, read and printed. They are exact fractions."""

import sys
from fractions import Fraction

# Amounts may be of any length, but by default int() and str() refuse long ones.
sys.set_int_max_str_digits(0)

BLANKS = " \t"

# A whole number from 1 up, without leading zeros.
WHOLE = "[1-9][0-9]*"
_DECIMAL = r"(?:0|[1-9][0-9]*)\.[0-9]+"
_FRACTION = f"{WHOLE}/{WHOLE}"
_MIXED = rf"(?:{WHOLE}[{BLANKS}]+)?{_FRACTION}"
# A regular expression for every way to write an amount, zero decimals included.
WRITTEN_AMOUNT = f"(?:{_MIXED}|{_DECIMAL}|{WHOLE})"


def read_amount(written):
    """Return the value of a text that matches WRITTEN_AMOUNT."""
    # A whole number before a fraction is added to it.
    return sum(Fraction(part) for part in written.split())


def format_amount(amount):
    """Return a positive amount rounded to hundredths, a half upwards."""
    hundredths = (200 * amount.numerator + amount.denominator) // (
        2 * amount.denominator
    )
    # An amount is never printed as 0.
    whole, decimals = divmod(max(hundredths, 1), 100)
    return f"{whole}.{decimals:02}".rstrip("0").rstrip(".")
