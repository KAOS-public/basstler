"""How lengths and points in time are written: whatever is one is read here.

Limits of lengths, and of points in time given in minutes, depend on the place
where the word stands, so they are checked there, on the total in minutes. A
time of day has the same limits wherever it stands.

A point in time is a number of minutes after minute 0. Whatever prints one does
so with format_point.
"""

import re

PLAIN_MINUTES = re.compile(r"([0-9]{1,5})m?")
HOURS_AND_MINUTES = re.compile(r"([0-9]{1,5})h(?:([0-9]{1,5})m)?")
TIME_OF_DAY = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
MINUTES_PER_DAY = 24 * 60


def parse_minutes(word):
    """Return the minutes that the word stands for, or raise ValueError."""
    if match := PLAIN_MINUTES.fullmatch(word):
        return int(match[1])
    if match := HOURS_AND_MINUTES.fullmatch(word):
        return total_minutes(int(match[1]), int(match[2] or 0))
    raise ValueError(word)


def total_minutes(hours, minutes):
    """Add up the two; minutes that stand beside hours stay below one hour."""
    if minutes > 59:
        raise ValueError(minutes)
    return 60 * hours + minutes


def parse_time_of_day(word):
    """Return the minutes after midnight of hh:mm, or raise ValueError."""
    if match := TIME_OF_DAY.fullmatch(word):
        return total_minutes(int(match[1]), int(match[2]))
    raise ValueError(word)


def format_point(minute, clock):
    """Return how a point in time is printed.

    The clock is the time of day of minute 0, in minutes after midnight, or None
    if points in time are printed as minutes.
    """
    if clock is None:
        return str(minute)
    days, time_of_day = divmod(clock + minute, MINUTES_PER_DAY)
    hours, minutes = divmod(time_of_day, 60)
    later = f"+{days}" if days else ""
    return f"{hours:02}:{minutes:02}{later}"
