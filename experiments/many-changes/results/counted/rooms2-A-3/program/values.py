"""Checks of the values that commands carry. Each returns the value to use."""
from refusal import Refused

MAX_ROOM_NAME = 12
MINUTES_PER_DAY = 1440
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


def whole_number(value, least, most=float("inf")):
    """A whole number from `least` to `most`; 2.0 counts as 2."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    # JSON true and false are not numbers, though Python's bool is an int.
    if (isinstance(value, bool) or not isinstance(value, int)
            or not least <= value <= most):
        raise Refused("bad_value")
    return value


def time_span(start, end):
    start = whole_number(start, least=0)
    return start, whole_number(end, least=start + 1)


def people_count(command):
    """The `people` of a command that books; one if it is left out."""
    return whole_number(command.get("people", 1), least=1)


def repeated_spans(start, end, every, times):
    """The time span `times` times, `every` days apart, in the order of time."""
    step = every * MINUTES_PER_DAY
    return ((start + i * step, end + i * step) for i in range(times))


def week_of(minute):
    """The number of the week in which this minute lies."""
    return minute // MINUTES_PER_WEEK


def minutes_or_none(command, least):
    """The `minutes` of a setting; None, to set none, only if given as null."""
    if "minutes" in command and command["minutes"] is None:
        return None
    return whole_number(command.get("minutes"), least)


def day_number(command, now):
    """The `day` of a command; every command that takes one reads it here.

    Left out, it is the day of `now`, the present time.
    """
    return whole_number(command.get("day", now // MINUTES_PER_DAY), least=0)


def week_number(command, now):
    """The `week` of a command; every command that takes one reads it here.

    Left out, it is the week of `now`, the present time.
    """
    return whole_number(command.get("week", week_of(now)), least=0)


def opening_hours(opening, closing):
    opening = whole_number(opening, least=0, most=MINUTES_PER_DAY)
    return opening, whole_number(
        closing, least=opening + 1, most=MINUTES_PER_DAY)


def part_names(value):
    """The `parts` of a joined room, each name once; two at the least."""
    if (not isinstance(value, list)
            or not all(isinstance(name, str) for name in value)):
        raise Refused("bad_value")
    names = list(dict.fromkeys(value))
    if len(names) < 2:
        raise Refused("bad_value")
    return names


def new_room_name(name):
    """The name under which a command may make a room."""
    name = name.strip()
    if not 1 <= len(name) <= MAX_ROOM_NAME:
        raise Refused("bad_value")
    return name
