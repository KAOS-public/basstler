"""The time of day: reading what --clock says, and showing points in time.

Every point in time that a command prints goes through show_time. Lengths of
time do not; they are printed as plain minutes.
"""
import re

CLOCK = re.compile(r"([0-9]{2}):([0-9]{2})")
DAY = 24 * 60  # minutes


def parse_clock(word):
    """Return the minutes after midnight of hh:mm; raise ValueError if it is none."""
    match = CLOCK.fullmatch(word)
    if not match:
        raise ValueError
    hours, minutes = map(int, match.groups())
    if hours > 23 or minutes > 59:
        raise ValueError
    return 60 * hours + minutes


def show_time(time, clock):
    """Return how to print the point time, given in minutes.

    clock is the time of day at minute 0, in minutes after midnight, or None to
    show minutes. Days after that of minute 0 are counted behind a +.
    """
    if clock is None:
        return str(time)
    days, of_day = divmod(clock + time, DAY)
    hours, minutes = divmod(of_day, 60)
    later = f"+{days}" if days else ""
    return f"{hours:02}:{minutes:02}{later}"
