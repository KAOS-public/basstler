"""Checks of the values that commands carry."""

from booker.errors import require
from booker.times import DAY, WEEK

LONGEST_ROOM_NAME = 12


def whole(value, least=0, most=None):
    require(isinstance(value, int), "bad_value")
    require(value >= least, "bad_value")
    require(most is None or value <= most, "bad_value")
    return value


def whole_or_none(value, least):
    return None if value is None else whole(value, least)


def time_range(command):
    start = whole(command["start"])
    return start, whole(command["end"], least=start + 1)


def people(command):
    return whole(command.get("people", 1), least=1)


def day(command, state):
    return whole(command["day"]) if "day" in command else state.now // DAY


def week(command, state):
    return whole(command["week"]) if "week" in command else state.now // WEEK


def new_room_name(text):
    """The name under which a room is made, by whatever command."""
    name = text.strip()
    require(0 < len(name) <= LONGEST_ROOM_NAME, "bad_value")
    return name
