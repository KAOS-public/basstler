"""Refusals and the checks of the values that commands carry."""

MAX_ROOM_NAME_LENGTH = 12
MINUTES_PER_DAY = 1440
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


class Refused(Exception):
    """A command is refused; `code` is the error it answers with."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def whole_number(value, at_least, at_most=float("inf")):
    """Return `value` as an int, or refuse it with `bad_value`."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or not at_least <= value <= at_most:
        raise Refused("bad_value")
    return value


def time_span(command):
    start = whole_number(command["start"], at_least=0)
    end = whole_number(command["end"], at_least=start + 1)
    return start, end


def people_count(command):
    """The `people` of a booking command; left out, it is 1."""
    return whole_number(command.get("people", 1), at_least=1)


def number_or_none(value, at_least):
    """A setting that None switches off; else as `whole_number`."""
    if value is None:
        return None
    return whole_number(value, at_least)


def number_or_present(command, field, present):
    """The `day` or `week` of the command; left out, the present one."""
    return whole_number(command.get(field, present), at_least=0)


def hours_span(command):
    opening = whole_number(command["open"], at_least=0)
    closing = whole_number(command["close"], at_least=opening + 1,
                           at_most=MINUTES_PER_DAY)
    return opening, closing


def new_room_name(value):
    """Return the name under which a new room is made."""
    name = value.strip()
    if not 1 <= len(name) <= MAX_ROOM_NAME_LENGTH:
        raise Refused("bad_value")
    return name
