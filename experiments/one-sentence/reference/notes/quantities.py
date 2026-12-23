"""Exact numbers, units and times: how they are written and how they are printed."""

import re
from dataclasses import dataclass
from fractions import Fraction

from steps import Step, reached

BLANKS = "[ \t]+"
WHOLE = "[1-9][0-9]*"
AMOUNT = re.compile(
    rf"(?:(?P<decimal>(?:0|{WHOLE})\.[0-9]+)"
    rf"|(?:(?P<whole>{WHOLE}){BLANKS})?(?P<over>{WHOLE})/(?P<under>{WHOLE})"
    rf"|(?P<plain>{WHOLE}))"
    rf"(?:{BLANKS}(?P<unit>[a-z]+))?"
)
TIME = re.compile(
    rf"(?:(?P<hours>{WHOLE}){BLANKS}h)?(?:(?P<gap>{BLANKS})?(?P<minutes>{WHOLE}){BLANKS}min)?"
)
LARGE_UNITS = {"kg": "g", "l": "ml"}
SMALL_UNITS = {small: large for large, small in LARGE_UNITS.items()}
LARGE_UNIT_SIZE = 1000


@dataclass(frozen=True)
class Quantity:
    """An amount with its unit, which is empty for things that are counted."""

    amount: Fraction
    unit: str = ""

    def times(self, factor):
        return Quantity(self.amount * factor, self.unit)

    def in_adding_unit(self):
        """The same quantity in the unit in which a shopping list adds it up."""
        if reached(Step.UNITS) and self.unit in LARGE_UNITS:
            return Quantity(self.amount * LARGE_UNIT_SIZE, LARGE_UNITS[self.unit])
        return self

    def in_printed_unit(self):
        """The same quantity in the unit in which a shopping list prints it."""
        if reached(Step.UNITS) and self.unit in SMALL_UNITS and self.amount >= LARGE_UNIT_SIZE:
            return Quantity(self.amount / LARGE_UNIT_SIZE, SMALL_UNITS[self.unit])
        return self

    def __str__(self):
        return " ".join(filter(None, [number_text(self.amount), self.unit]))


def number_text(number):
    """A number with at most two decimals, a half rounded upwards."""
    hundredths = (number * 200 + 1) // 2
    if number > 0:
        hundredths = max(hundredths, 1)
    whole, rest = divmod(int(hundredths), 100)
    return f"{whole}.{rest:02}".rstrip("0").rstrip(".") if rest else str(whole)


def parse_whole(text):
    """The whole number from 1 up that the text is, or nothing."""
    return int(text) if re.fullmatch(WHOLE, text) else None


def parse_quantity(text):
    """The quantity written in the text, or nothing if it has another form."""
    match = AMOUNT.fullmatch(text)
    if not match:
        return None
    if match["over"]:
        if not reached(Step.NUMBERS):
            return None
        amount = Fraction(int(match["over"]), int(match["under"])) + int(match["whole"] or 0)
    elif match["decimal"]:
        if not reached(Step.NUMBERS):
            return None
        amount = Fraction(match["decimal"])
    else:
        amount = Fraction(int(match["plain"]))
    return Quantity(amount, match["unit"] or "") if amount else None


def parse_time(text):
    """The number of minutes written in the text, or nothing."""
    match = TIME.fullmatch(text)
    if not text or not match or bool(match["gap"]) != bool(match["hours"] and match["minutes"]):
        return None
    return int(match["hours"] or 0) * 60 + int(match["minutes"] or 0)


def time_text(minutes):
    """A time in hours and minutes, without a part that is zero."""
    hours, rest = divmod(minutes, 60)
    return " ".join(([f"{hours} h"] if hours else []) + ([f"{rest} min"] if rest else []))
