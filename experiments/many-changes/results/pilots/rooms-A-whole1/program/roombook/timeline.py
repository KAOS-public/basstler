"""Arithmetic on times, which are whole minutes from the beginning of day 0."""

DAY = 1440
WEEK = 7 * DAY


def day_of(time):
    return time // DAY


def week_of(time):
    return time // WEEK


def overlap(start, end, other_start, other_end):
    """Whether two stretches, each without its end, share a minute."""
    return start < other_end and other_start < end


def subtract(window, busy):
    """The stretches of `window` that no stretch in `busy` touches, earliest first."""
    start, end = window
    free = []
    for busy_start, busy_end in sorted(busy):
        if start < min(busy_start, end):
            free.append((start, min(busy_start, end)))
        start = max(start, busy_end)
    if start < end:
        free.append((start, end))
    return free
