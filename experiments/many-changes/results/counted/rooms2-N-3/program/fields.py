"""Checks on the values that commands carry."""

from errors import Refused
from hours import MINUTES_PER_DAY, day_of, week_of

LONGEST_ROOM_NAME = 12


def check_whole_number(value, minimum):
    # JSON true is never given for a number, so bool needs no own case.
    if not isinstance(value, int) or value < minimum:
        raise Refused("bad_value")


def check_whole_number_or_null(value, minimum):
    if value is not None:
        check_whole_number(value, minimum)


def read_day(request, present_time):
    """Return the day a command is about. Every command taking one uses this."""
    day = request.get("day", day_of(present_time))
    check_whole_number(day, minimum=0)
    return day


def read_week(request, present_time):
    """Return the week a command is about. Every command taking one uses this."""
    week = request.get("week", week_of(present_time))
    check_whole_number(week, minimum=0)
    return week


def check_times(start, end):
    check_whole_number(start, minimum=0)
    check_whole_number(end, minimum=start + 1)


def check_hours(opening, closing):
    check_times(opening, closing)
    if closing > MINUTES_PER_DAY:
        raise Refused("bad_value")


def new_room_name(text):
    """Return the name a new room gets. Every command making a room uses this."""
    name = text.strip()
    if not 1 <= len(name) <= LONGEST_ROOM_NAME:
        raise Refused("bad_value")
    return name
