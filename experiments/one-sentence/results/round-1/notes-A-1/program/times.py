"""Times: how long something takes, how it is written and how it is printed.

A time is kept as a whole number of minutes.
"""

import re

from amounts import BLANKS, WHOLE_PATTERN

_GAP = rf"[{BLANKS}]+"
_HOURS = rf"({WHOLE_PATTERN}){_GAP}h"
_MINUTES = rf"({WHOLE_PATTERN}){_GAP}min"
# Hours, with minutes if wanted, or minutes alone.
_TIME = re.compile(rf"{_HOURS}(?:{_GAP}{_MINUTES})?|{_MINUTES}")


def read_time(written):
    """Return the minutes of a time, or None if it is not written as one."""
    found = _TIME.fullmatch(written)
    if not found:
        return None
    hours, minutes_after_hours, minutes_alone = found.groups(default="0")
    return 60 * int(hours) + int(minutes_after_hours) + int(minutes_alone)


def format_time(minutes):
    """Return a time from 1 minute up as it is printed."""
    hours, rest = divmod(minutes, 60)
    parts = ((hours, "h"), (rest, "min"))
    return " ".join(f"{number} {unit}" for number, unit in parts if number)
