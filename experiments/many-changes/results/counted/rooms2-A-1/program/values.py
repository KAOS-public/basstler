"""Checks of the values in a command; each refuses with `bad_value`."""

from errors import Refused

LONGEST_ROOM_NAME = 12
MINUTES_PER_DAY = 24 * 60
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY
LENGTHS = {"day": MINUTES_PER_DAY, "week": MINUTES_PER_WEEK}


def require(condition):
    if not condition:
        raise Refused("bad_value")


def is_whole_number(value):
    # JSON's true and false arrive as bool, which Python counts as int.
    return isinstance(value, int) and not isinstance(value, bool)


def whole_number_of_at_least(least, value):
    require(is_whole_number(value) and value >= least)
    return value


def count(value):
    """A number of things: a whole number of at least 1."""
    return whole_number_of_at_least(1, value)


def gap_minutes(value):
    return whole_number_of_at_least(0, value)


def minutes_or_none(least, command):
    """The `minutes` of a command: None, which has to be given, or a number."""
    require("minutes" in command)
    minutes = command["minutes"]
    if minutes is None:
        return None
    return whole_number_of_at_least(least, minutes)


def quota_minutes(command):
    """The `minutes` of a quota; None is no limit."""
    return minutes_or_none(0, command)


def confirm_minutes(command):
    """The `minutes` to confirm ahead; None means no confirmation."""
    return minutes_or_none(1, command)


def switch(command, field):
    """A field that is true or false; left out, it is false."""
    value = command.get(field, False)
    require(isinstance(value, bool))
    return value


def new_room_name(name):
    """The name under which a room is made; for every command that makes one."""
    name = name.strip()
    require(0 < len(name) <= LONGEST_ROOM_NAME)
    return name


def room_parts(parts):
    """The names of at least two different rooms, each of them once."""
    require(isinstance(parts, list)
            and all(isinstance(part, str) for part in parts))
    different = list(dict.fromkeys(parts))
    require(len(different) >= 2)
    return different


def time_span(start, end):
    require(is_whole_number(start) and is_whole_number(end))
    require(0 <= start < end)
    return start, end


def two_bookings(first, second):
    """The numbers of two bookings, which must not be the same one twice."""
    # Other values than whole numbers name no booking, so none twice.
    require(not (is_whole_number(first) and is_whole_number(second)
                 and first == second))
    return first, second


def opening_hours(opening, closing):
    require(is_whole_number(opening) and is_whole_number(closing))
    require(0 <= opening < closing <= MINUTES_PER_DAY)
    return opening, closing


def clock_time(value, present):
    """The new present time; the clock does not go back."""
    return whole_number_of_at_least(present, value)


def day_or_week(command, field, now):
    """The `day` or `week` of a command; left out, it is that of `now`.

    For every command that takes one of the two.
    """
    present = now // LENGTHS[field]
    return whole_number_of_at_least(0, command.get(field, present))


def list_limit(command):
    """How many list entries a reading command asks for; None means all."""
    if "first" not in command:
        return None
    return count(command["first"])
