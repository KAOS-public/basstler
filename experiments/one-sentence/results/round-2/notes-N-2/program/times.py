"""Times that recipes take, held as whole minutes."""
import re

from amounts import WHOLE_PATTERN

_HOURS = rf"({WHOLE_PATTERN})[ \t]+h"
_MINUTES = rf"({WHOLE_PATTERN})[ \t]+min"
# Hours with or without minutes, or minutes alone.
_TIME = re.compile(rf"{_HOURS}(?:[ \t]+{_MINUTES})?|{_MINUTES}")


def read_time(written):
    """Return the time in minutes, or None if the text is not a time."""
    match = _TIME.fullmatch(written)
    if not match:
        return None
    hours, minutes_after_hours, minutes_alone = match.groups()
    return 60 * int(hours or 0) + int(minutes_after_hours or minutes_alone or 0)


def format_time(minutes):
    """Return a time of at least one minute in hours and minutes."""
    hours, rest = divmod(minutes, 60)
    parts = [(hours, "h"), (rest, "min")]
    return " ".join(f"{number} {unit}" for number, unit in parts if number)
