"""Refusals and the checks on values that commands share."""

MAX_ROOM_NAME = 12
DAY = 1440  # minutes
WEEK = 7 * DAY  # week 0 is day 0 to 6


class Refused(Exception):
    """A command is refused; the only argument is the error code."""


def is_whole(value):
    """Tell whether a JSON value is a whole number (540 and 540.0 both are)."""
    if isinstance(value, float):
        return value.is_integer()
    return isinstance(value, int)


def whole_at_least(value, minimum):
    """Return the value as an int, or refuse it with bad_value."""
    if not is_whole(value) or value < minimum:
        raise Refused("bad_value")
    return int(value)


def whole_between(value, minimum, maximum):
    """Like whole_at_least, but also refuse a value above the maximum."""
    number = whole_at_least(value, minimum)
    if number > maximum:
        raise Refused("bad_value")
    return number


def whole_or_none(value, minimum):
    """Like whole_at_least, but also accept None (JSON null) and return it."""
    return None if value is None else whole_at_least(value, minimum)


def day_of(minute):
    """Return the number of the day in which the minute lies."""
    return minute // DAY


def week_of(minute):
    """Return the number of the week in which the minute lies."""
    return minute // WEEK


def new_room_name(text):
    """Return the name under which a room is made. For every command that makes one."""
    name = text.strip()
    if not 1 <= len(name) <= MAX_ROOM_NAME:
        raise Refused("bad_value")
    return name


def day_asked(request, now):
    """Return the day asked for, today if none. For every command that takes one."""
    return whole_at_least(request.get("day", day_of(now)), 0)


def week_asked(request, now):
    """Return the week asked for, this one if none. For every command that takes one."""
    return whole_at_least(request.get("week", week_of(now)), 0)
