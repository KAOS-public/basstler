"""Checks of the values that commands carry. Each raises `bad_value`."""
from errors import BAD_VALUE, Refused

MAX_ROOM_NAME = 12
MINUTES_PER_DAY = 1440
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


def whole_number(value, at_least):
    """Return `value` as an int; 540.0 counts as the whole number 540."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or value < at_least:
        raise Refused(BAD_VALUE)
    return value


def optional_whole_number(value, at_least):
    """Like `whole_number`, but None stays None."""
    if value is None:
        return None
    return whole_number(value, at_least)


def different_bookings(first, second):
    """Two booking numbers that do not name the same booking."""
    if first == second:
        raise Refused(BAD_VALUE)
    return first, second


def joined_parts(parts):
    """The names of the parts of a joined room, at least two different."""
    if not isinstance(parts, list) or len(set(parts)) < 2:
        raise Refused(BAD_VALUE)
    return frozenset(parts)


def requested_day(request, now):
    """The request's `day`; without one, that of the present time `now`."""
    return _requested_period(request, "day", now // MINUTES_PER_DAY)


def requested_week(request, now):
    """The request's `week`; without one, that of the present time `now`."""
    return _requested_period(request, "week", now // MINUTES_PER_WEEK)


def _requested_period(request, field, present):
    return whole_number(request.get(field, present), at_least=0)


def requested_people(request):
    """The request's `people`; without the field it is one person."""
    return whole_number(request.get("people", 1), at_least=1)


def time_span(start, end):
    start = whole_number(start, at_least=0)
    return start, whole_number(end, at_least=start + 1)


def opening_hours(opening, closing):
    """A time span within a day, in minutes from the beginning of the day."""
    opening, closing = time_span(opening, closing)
    if closing > MINUTES_PER_DAY:
        raise Refused(BAD_VALUE)
    return opening, closing


def new_room_name(name):
    """The name under which a new room is kept. Use wherever a room is made."""
    name = name.strip()
    if not 1 <= len(name) <= MAX_ROOM_NAME:
        raise Refused(BAD_VALUE)
    return name
