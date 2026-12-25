"""Times: how durations are written, kept as minutes and printed."""

import re

from amounts import WHOLE
from names import BLANKS

HOUR_UNIT = "h"
MINUTE_UNIT = "min"
MINUTES_PER_HOUR = 60
GAP = f"[{BLANKS}]+"
HOURS = f"{WHOLE}{GAP}{HOUR_UNIT}"
MINUTES = f"{WHOLE}{GAP}{MINUTE_UNIT}"
# Hours, minutes, or hours and then minutes.
TIME = re.compile(f"{MINUTES}|{HOURS}(?:{GAP}{MINUTES})?")


def read_time(text):
    """Return the minutes of a text that has the form of a time."""
    factors = {HOUR_UNIT: MINUTES_PER_HOUR, MINUTE_UNIT: 1}
    words = text.split()
    return sum(
        int(number) * factors[unit]
        for number, unit in zip(words[::2], words[1::2])
    )


def format_time(minutes):
    """Write a time, which is above zero, in hours and minutes."""
    hours, rest = divmod(minutes, MINUTES_PER_HOUR)
    parts = ((hours, HOUR_UNIT), (rest, MINUTE_UNIT))
    return " ".join(f"{number} {unit}" for number, unit in parts if number)
