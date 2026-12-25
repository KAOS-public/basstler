"""Numbers: how amounts are kept exactly and printed."""

import math
import sys
from fractions import Fraction

# A whole number from 1 up without leading zeros, as a pattern.
WHOLE = r"[1-9][0-9]*"

# An amount may have any length, so lift Python's limit on converting digits.
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)


def read_number(text):
    """Return the exact value of a decimal number, fraction or whole number.

    Blanks may separate a whole number from a fraction.
    """
    # A whole number and the fraction after it add up.
    return sum(Fraction(part) for part in text.split())


def format_amount(amount):
    """Write an amount, which is above zero, with at most two decimals."""
    # Round half upwards, but never down to zero.
    hundredths = max(math.floor(amount * 100 + Fraction(1, 2)), 1)
    whole, decimals = divmod(hundredths, 100)
    return f"{whole}.{decimals:02d}".rstrip("0").rstrip(".")
