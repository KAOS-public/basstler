"""Durations: how they are written and how they are printed."""

import re
from dataclasses import dataclass

from amounts import WHOLE_PATTERN
from names import BLANKS


_NUMBER_AND_BLANKS = rf"({WHOLE_PATTERN})[{BLANKS}]+"
_HOURS = rf"{_NUMBER_AND_BLANKS}h"
_MINUTES = rf"{_NUMBER_AND_BLANKS}min"
# Hours, perhaps followed by minutes, or minutes alone.
_DURATION = re.compile(rf"{_HOURS}(?:[{BLANKS}]+{_MINUTES})?|{_MINUTES}")


@dataclass(frozen=True)
class Duration:
    """A time in whole minutes, above 0. str() gives it in hours and minutes."""

    minutes: int

    def __str__(self):
        hours, minutes = divmod(self.minutes, 60)
        parts = ((hours, "h"), (minutes, "min"))
        return " ".join(f"{number} {unit}" for number, unit in parts if number)


def read_duration(text):
    """Return the Duration written as text, or None if it is none."""
    match = _DURATION.fullmatch(text)
    if not match:
        return None
    hours, minutes, only_minutes = (int(part or 0) for part in match.groups())
    return Duration(hours * 60 + minutes + only_minutes)
