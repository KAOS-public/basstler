"""Reading lengths and points in time, wherever the program takes one.

The forms are 450, 450m, 7h and 7h30m. The limits are up to the caller.
"""
import re

MINUTES = re.compile(r"(?P<minutes>[0-9]{1,5})m?")
HOURS = re.compile(r"(?P<hours>[0-9]{1,5})h(?:(?P<minutes>[0-9]{1,5})m)?")


def parse_minutes(word):
    """Return the minutes that word stands for; raise ValueError if it is none."""
    if match := MINUTES.fullmatch(word):
        return int(match["minutes"])
    if match := HOURS.fullmatch(word):
        return 60 * int(match["hours"]) + minutes_after_hours(match["minutes"])
    raise ValueError


def parse_minutes_within(word, lowest, highest):
    """Like parse_minutes, but also raise ValueError outside the limits."""
    minutes = parse_minutes(word)
    if not lowest <= minutes <= highest:
        raise ValueError
    return minutes


def minutes_after_hours(digits):
    """Return the minutes that follow the hours; digits is None if none do."""
    minutes = int(digits or 0)
    if minutes > 59:
        raise ValueError
    return minutes
