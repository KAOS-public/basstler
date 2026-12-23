"""Checks of the values a command carries. All of them refuse with bad_value."""
from errors import Refused

MAX_ROOM_NAME = 12
MINUTES_PER_DAY = 1440
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


def require(condition):
    if not condition:
        raise Refused("bad_value")


def whole_number(value, at_least):
    require(isinstance(value, int) and value >= at_least)
    return value


def day_number(time):
    """The number of the day in which this time lies."""
    return time // MINUTES_PER_DAY


def week_number(time):
    """The number of the week in which this time lies."""
    return time // MINUTES_PER_WEEK


def whole_number_or_none(value, at_least):
    """A whole number as above, or None, which switches a setting off."""
    if value is None:
        return None
    return whole_number(value, at_least)


def day_of(command, now):
    """The `day` of a command; without the field, that of the time `now`."""
    return whole_number(
        command.get("day", day_number(now)), at_least=0)


def week_of(command, now):
    """The `week` of a command; without the field, that of the time `now`."""
    return whole_number(command.get("week", week_number(now)), at_least=0)


def time_span(start, end):
    whole_number(start, at_least=0)
    whole_number(end, at_least=start + 1)
    return start, end


def opening_hours(opening, closing):
    whole_number(opening, at_least=0)
    whole_number(closing, at_least=opening + 1)
    require(closing <= MINUTES_PER_DAY)
    return opening, closing


def room_parts(parts):
    """The names of the parts of a joined room, each once."""
    require(isinstance(parts, list))
    distinct = frozenset(parts)
    require(len(distinct) >= 2)
    return distinct


def new_room_name(name):
    """The name under which a new room is kept."""
    name = name.strip()
    require(0 < len(name) <= MAX_ROOM_NAME)
    return name
