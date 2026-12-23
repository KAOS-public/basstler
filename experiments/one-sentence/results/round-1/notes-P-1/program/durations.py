"""Times that recipes take: how they are written and printed. They are minutes."""

import re

from amounts import BLANKS, WHOLE

MINUTES_PER_HOUR = 60

_GAP = f"[{BLANKS}]+"
_HOURS = f"(?P<hours>{WHOLE}){_GAP}h"
_MINUTES = f"(?P<minutes>{WHOLE}){_GAP}min"
# Hours, perhaps followed by minutes, or minutes alone.
_DURATION = re.compile(
    f"{_HOURS}(?:{_GAP}{_MINUTES})?|(?P<only_minutes>{WHOLE}){_GAP}min"
)


def read_duration(written):
    """Return the minutes, or None if the time is wrongly written."""
    match = _DURATION.fullmatch(written)
    if not match:
        return None
    hours, minutes, only_minutes = (int(number or 0) for number in match.groups())
    return hours * MINUTES_PER_HOUR + minutes + only_minutes


def format_duration(duration):
    """Return a positive number of minutes in hours and minutes."""
    hours, minutes = divmod(duration, MINUTES_PER_HOUR)
    parts = ((hours, "h"), (minutes, "min"))
    # A part that is zero is left out.
    return " ".join(f"{number} {unit}" for number, unit in parts if number)
