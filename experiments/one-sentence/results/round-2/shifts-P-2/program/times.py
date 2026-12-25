"""Lengths and points in time as they are written, counted in minutes.

Everything that reads one, in the text or in the arguments, does it here and
then applies its own limits to the minutes. Points in time are written here
too.
"""

import re

NUMBER = "[0-9]{1,5}"
# Either hours with optional minutes, or minutes alone.
TIME = re.compile(
    f"(?:(?P<hours>{NUMBER})h(?:(?P<rest>{NUMBER})m)?"
    f"|(?P<minutes>{NUMBER})m?)"
)
TIME_OF_DAY = re.compile("(?P<hours>[01][0-9]|2[0-3]):(?P<minutes>[0-5][0-9])")
MINUTES_PER_DAY = 24 * 60


def parse_minutes(word):
    """Return the total minutes, which may be 0, or None for a faulty word."""
    match = TIME.fullmatch(word)
    if match is None:
        return None
    if match["minutes"] is not None:
        return int(match["minutes"])
    rest = int(match["rest"] or 0)
    if rest > 59:
        return None
    return int(match["hours"]) * 60 + rest


def parse_time_of_day(word):
    """Return the minutes since midnight of an hh:mm word, or None."""
    match = TIME_OF_DAY.fullmatch(word)
    if match is None:
        return None
    return int(match["hours"]) * 60 + int(match["minutes"])


def format_point(point, clock):
    """Write a point in time, which is counted in minutes from minute 0.

    The clock is the time of day of minute 0 in minutes since midnight. If it
    is None, the point is written as minutes.
    """
    if clock is None:
        return str(point)
    days, minute_of_day = divmod(clock + point, MINUTES_PER_DAY)
    hours, minutes = divmod(minute_of_day, 60)
    later = f"+{days}" if days else ""
    return f"{hours:02}:{minutes:02}{later}"
