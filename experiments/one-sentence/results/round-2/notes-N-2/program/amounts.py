"""Exact numbers: read from the text as written, rounded only when printed."""
import math
import sys
from fractions import Fraction

# Numbers may be of any length; newer Pythons refuse very long ones by default.
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

WHOLE_PATTERN = r"[1-9][0-9]*"
_DECIMAL = rf"(?:0|{WHOLE_PATTERN})\.[0-9]+"
_FRACTION = rf"(?:{WHOLE_PATTERN}[ \t]+)?{WHOLE_PATTERN}/{WHOLE_PATTERN}"
# Regular expression for the written forms of a number. It also matches "0.0".
NUMBER_PATTERN = rf"(?:{_FRACTION}|{_DECIMAL}|{WHOLE_PATTERN})"

_SMALLEST_AMOUNT = Fraction(1, 100)


def read_number(written):
    """Return the exact value of a text that matches NUMBER_PATTERN."""
    # "1 1/2" is the sum of its parts.
    return sum(map(Fraction, written.split()))


def format_number(value):
    """Return the value with at most two decimals, a half rounded upwards."""
    hundredths = math.floor(value * 100 + Fraction(1, 2))
    sign = "-" if hundredths < 0 else ""
    whole, decimals = divmod(abs(hundredths), 100)
    return f"{sign}{whole}.{decimals:02}".rstrip("0").rstrip(".")


def format_amount(amount):
    """Like format_number, but an amount is never printed as 0."""
    return format_number(max(amount, _SMALLEST_AMOUNT))
