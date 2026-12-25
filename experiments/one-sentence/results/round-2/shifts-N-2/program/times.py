"""Reading and showing lengths and points in time, counted in minutes.

A time of day is counted in minutes since midnight.
"""

import re

# Minutes alone, with or without "m", or hours, which minutes may follow.
TIME = re.compile(
    r"(?P<alone>[0-9]{1,5})m?"
    r"|(?P<hours>[0-9]{1,5})h(?:(?P<minutes>[0-9]{1,5})m)?"
)
CLOCK = re.compile(r"(?P<hours>[01][0-9]|2[0-3]):(?P<minutes>[0-5][0-9])")
DAY = 24 * 60  # minutes


def parse_time(word):
    """Return the word's total in minutes, or None if it has no allowed form.

    Read every length and point in time with this, in the text and in the
    arguments; only the time of day of --clock has its own form. The limits of the place are the caller's to check, on the total.
    """
    match = TIME.fullmatch(word)
    if not match:
        return None
    if match["alone"]:
        return int(match["alone"])
    minutes = int(match["minutes"] or 0)
    if minutes > 59:
        return None
    return 60 * int(match["hours"]) + minutes


def parse_clock(word):
    """Return the time of day written hh:mm, or None if the word is not one."""
    match = CLOCK.fullmatch(word)
    if not match:
        return None
    return 60 * int(match["hours"]) + int(match["minutes"])


def show_point(minute, clock):
    """Return the point in time as it is to be printed.

    Print every point in time with this, and no length. The clock is the time
    of day of minute 0; if it is None, the point is shown in minutes.
    """
    if clock is None:
        return str(minute)
    days, time_of_day = divmod(clock + minute, DAY)
    hours, minutes = divmod(time_of_day, 60)
    shown = f"{hours:02}:{minutes:02}"
    return f"{shown}+{days}" if days else shown
