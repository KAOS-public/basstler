"""Reading and checking the fields of a command. All failures are bad_value."""

from booker.errors import Refused
from booker.times import day_of, week_of

LONGEST_ROOM_NAME = 12


def require(condition):
    if not condition:
        raise Refused("bad_value")


def whole(value, least):
    require(type(value) is int and value >= least)
    return value


def whole_or_none(value, least):
    return None if value is None else whole(value, least)


def interval(command):
    start = whole(command["start"], 0)
    return start, whole(command["end"], start + 1)


def people(command):
    return whole(command.get("people", 1), 1)


def day(state, command):
    return whole(command.get("day", day_of(state.now)), 0)


def week(state, command):
    return whole(command.get("week", week_of(state.now)), 0)


def new_room_name(value):
    """The name under which a room is made. Use it for every new room."""
    require(isinstance(value, str))
    name = value.strip()
    require(0 < len(name) <= LONGEST_ROOM_NAME)
    return name
