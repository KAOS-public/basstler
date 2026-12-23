"""Checks of the values in a command; each refuses with bad_value."""
from errors import Refused

LONGEST_ROOM_NAME = 12
MINUTES_PER_DAY = 1440
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


def require(condition):
    if not condition:
        raise Refused("bad_value")


def is_whole_number(value):
    return isinstance(value, int)


def count_of_at_least_one(value):
    """A number of things, such as seats or people."""
    require(is_whole_number(value) and value >= 1)
    return value


def two_different(first, second):
    """Two numbers of things that may not be one and the same."""
    require(first != second)
    return first, second


def new_room_name(name):
    """The name to store for a room; use it in every command that makes one."""
    name = name.strip()
    require(0 < len(name) <= LONGEST_ROOM_NAME)
    return name


def part_names(parts):
    """The different names of the rooms to join, at least two."""
    require(isinstance(parts, list))
    require(all(isinstance(part, str) for part in parts))
    different = frozenset(parts)
    require(len(different) >= 2)
    return different


def time_span(start, end):
    require(is_whole_number(start) and is_whole_number(end))
    require(0 <= start < end)
    return start, end


def opening_hours(opens, closes):
    """Opening and closing time, in minutes from the beginning of a day."""
    time_span(opens, closes)
    require(closes <= MINUTES_PER_DAY)
    return opens, closes


def day_of(command, now):
    """The command's `day`; use it in every command that takes one."""
    return number_from_zero(command.get("day", now // MINUTES_PER_DAY))


def week_of(command, now):
    """The command's `week`; use it in every command that takes one."""
    return number_from_zero(command.get("week", now // MINUTES_PER_WEEK))


def time_not_before(value, earliest):
    """A new present time: a whole number, as time does not run backwards."""
    require(is_whole_number(value) and value >= earliest)
    return value


def number_from_zero(value):
    require(is_whole_number(value) and value >= 0)
    return value


def quota_minutes(value):
    """The minutes of a quota, or None for no limit."""
    return None if value is None else number_from_zero(value)


def confirm_minutes(value):
    """How early to confirm, or None if no confirmation is needed."""
    return None if value is None else count_of_at_least_one(value)


def list_limit(command):
    """How many list entries `first` asks for, or None for all of them."""
    if "first" not in command:
        return None
    return count_of_at_least_one(command["first"])
