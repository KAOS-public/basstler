"""Amounts: how they are written in a text and how they are printed.

In between they are exact fractions, so that only printed numbers are rounded.
"""

from fractions import Fraction

# A regular expression for a whole number from 1 up.
WHOLE = r"[1-9][0-9]*"
_FRACTION = rf"(?:{WHOLE}[ \t]+)?{WHOLE}/{WHOLE}"
_DECIMAL = r"(?:0|[1-9][0-9]*)\.[0-9]+"
# A regular expression for a written amount. It also matches zero decimals.
AMOUNT = f"{_FRACTION}|{_DECIMAL}|{WHOLE}"


def read_amount(written):
    """Return the exact value of a text that matches AMOUNT."""
    # "1 1/2" has two parts that add up; all other forms have one.
    return sum(map(Fraction, written.split()))


def format_amount(amount):
    """Return a positive amount as a decimal number with at most two places."""
    hundredths = int(amount * 100 + Fraction(1, 2))  # a half goes upwards
    whole, decimals = divmod(max(hundredths, 1), 100)  # never print 0
    return f"{whole}.{decimals:02}".rstrip("0").rstrip(".")
