"""Points in time as they are printed: minutes, or the time of day.

A command prints every point in time with the function time_writer returns.
Lengths of time are not points in time, and stay plain minutes.
"""

import re

CLOCK = re.compile(r"(?P<hours>[01][0-9]|2[0-3]):(?P<minutes>[0-5][0-9])")
MINUTES_PER_DAY = 24 * 60


def parse_clock(word):
    """Return the minutes after midnight that hh:mm stands for, or None."""
    match = CLOCK.fullmatch(word)
    if not match:
        return None
    return 60 * int(match["hours"]) + int(match["minutes"])


def format_time_of_day(minute, clock):
    """Write the minute as hh:mm, with +days if it is on a later day.

    The clock is the time of day at minute 0, in minutes after midnight.
    """
    days, minute_of_day = divmod(clock + minute, MINUTES_PER_DAY)
    hours, minutes = divmod(minute_of_day, 60)
    later = f"+{days}" if days else ""
    return f"{hours:02}:{minutes:02}{later}"


def time_writer(clock):
    """Return what writes a point in time; the clock is None if not given."""
    if clock is None:
        return str
    return lambda minute: format_time_of_day(minute, clock)
