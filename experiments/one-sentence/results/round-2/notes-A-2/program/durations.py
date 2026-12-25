"""Durations: how they are written in a text and how they are printed.

In between they are whole numbers of minutes.
"""

import re

from amounts import WHOLE
from names import BLANKS

_GAP = f"[{BLANKS}]+"
_HOURS = rf"(?P<hours>{WHOLE}){_GAP}h"
_MINUTES = rf"{_GAP}(?P<minutes>{WHOLE}){_GAP}min"
_MINUTES_ALONE = rf"(?P<minutes_alone>{WHOLE}){_GAP}min"
# A regular expression for a written duration: hours with or without minutes,
# or minutes alone.
DURATION = re.compile(rf"{_HOURS}(?:{_MINUTES})?|{_MINUTES_ALONE}")


def read_duration(written):
    """Return the minutes of a text that matches DURATION."""
    parts = DURATION.fullmatch(written).groupdict(default="0")
    minutes = int(parts["minutes"]) + int(parts["minutes_alone"])
    return 60 * int(parts["hours"]) + minutes


def format_duration(duration):
    """Return a positive number of minutes as hours and minutes, without zeros."""
    hours, minutes = divmod(duration, 60)
    parts = ((hours, "h"), (minutes, "min"))
    return " ".join(f"{number} {unit}" for number, unit in parts if number)
