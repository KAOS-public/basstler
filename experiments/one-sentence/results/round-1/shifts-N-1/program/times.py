"""Lengths and points in time, as written in the text or in an option.

Read every length with `read_length` and every point in time with `read_point`;
both take all forms of `read_minutes` and apply their limits to the total. Only the time of day at minute 0 has a form of its own, read by
`read_time_of_day`.

Print every point in time with `format_point`. Lengths are printed as they are.
"""

import re

MINUTES = re.compile(r"([0-9]{1,5})m?")
HOURS = re.compile(r"([0-9]{1,5})h(?:([0-9]{1,5})m)?")
TIME_OF_DAY = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
DAY = 24 * 60  # minutes
MAX_LENGTH = 99999  # minutes
MAX_POINT = 99999  # minutes


def read_minutes(word):
    """The total in minutes, or None if the word is not a time."""
    if match := MINUTES.fullmatch(word):
        return int(match[1])
    if match := HOURS.fullmatch(word):
        return add_up(int(match[1]), int(match[2] or 0))
    return None


def add_up(hours, minutes):
    """The total in minutes, or None if the minutes beside hours exceed 59."""
    return 60 * hours + minutes if minutes <= 59 else None


def read_length(word):
    """A length in minutes, or None if the word is not an allowed one."""
    minutes = read_minutes(word)
    if minutes is None or not 1 <= minutes <= MAX_LENGTH:
        return None
    return minutes


def read_point(word):
    """A point in time in minutes, or None if the word is not an allowed one."""
    minutes = read_minutes(word)
    if minutes is None or minutes > MAX_POINT:
        return None
    return minutes


def read_time_of_day(word):
    """The minutes since midnight, or None if the word is not `hh:mm`."""
    if match := TIME_OF_DAY.fullmatch(word):
        return add_up(int(match[1]), int(match[2]))
    return None


def format_point(minute, clock=None):
    """The point in time `minute`, as printed.

    `clock` is the time of day at minute 0, in minutes since midnight. Without
    it the minute itself is shown.
    """
    if clock is None:
        return str(minute)
    days, of_day = divmod(clock + minute, DAY)
    hours, minutes = divmod(of_day, 60)
    later = f"+{days}" if days else ""
    return f"{hours:02}:{minutes:02}{later}"
