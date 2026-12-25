"""Lengths and points in time as they are written: 450, 450m, 7h, 7h30m.

A length or a point in time of a job or a pause, and the length of a step of
the chart, is read with parse_length or parse_point_in_time, which set the
limits.
"""

import re

MAX_LENGTH = 99999  # minutes
MAX_POINT_IN_TIME = 99999  # minutes

# Either hours, perhaps followed by minutes, or minutes alone.
DURATION = re.compile(
    r"(?P<hours>[0-9]{1,5})h(?:(?P<rest>[0-9]{1,5})m)?"
    r"|(?P<minutes>[0-9]{1,5})m?")


def parse_minutes(word):
    """Return the total in minutes that the word stands for, or None."""
    match = DURATION.fullmatch(word)
    if not match:
        return None
    if match["minutes"]:
        return int(match["minutes"])
    rest = int(match["rest"] or 0)
    if rest > 59:
        return None
    return 60 * int(match["hours"]) + rest


def parse_length(word):
    """Return the length that the word stands for, or None."""
    minutes = parse_minutes(word)
    if minutes is None or not 1 <= minutes <= MAX_LENGTH:
        return None
    return minutes


def parse_point_in_time(word):
    """Return the point in time that the word stands for, or None."""
    minute = parse_minutes(word)
    if minute is None or minute > MAX_POINT_IN_TIME:
        return None
    return minute
