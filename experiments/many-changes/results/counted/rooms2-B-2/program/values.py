"""Refusals and checks of the values that commands carry."""

MAX_ROOM_NAME = 12
MINUTES_PER_DAY = 1440
# The refusals of a booking's place and time, in the error order.
PLACE_ERRORS = (
    "past", "too_small", "outside_hours", "blocked", "over_quota", "taken")


class Refused(Exception):
    """A command is refused; the argument is the error code."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def whole_number(value, at_least, at_most=None):
    """Return value as an int, or refuse it."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or value < at_least:
        raise Refused("bad_value")
    if at_most is not None and value > at_most:
        raise Refused("bad_value")
    return value


def whole_number_or_none(value, at_least):
    """Return None as it is, and any other value as a whole number."""
    if value is None:
        return None
    return whole_number(value, at_least)


def new_room_name(text):
    """Return the name under which a new room is made, or refuse it."""
    name = text.strip()
    if not 1 <= len(name) <= MAX_ROOM_NAME:
        raise Refused("bad_value")
    return name
