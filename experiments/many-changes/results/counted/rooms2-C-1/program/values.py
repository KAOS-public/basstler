"""Checks of the values a command gives; each refuses with `bad_value`."""

from refusal import Refused

LONGEST_ROOM_NAME = 12


def require(condition):
    if not condition:
        raise Refused("bad_value")


def whole_number(value, at_least, at_most=None):
    require(type(value) is int and value >= at_least)
    require(at_most is None or value <= at_most)
    return value


def whole_number_or_null(request, field, at_least):
    """The value of a field that must be there and be a whole number or `null`, which is given as None."""
    require(field in request)
    value = request[field]
    return None if value is None else whole_number(value, at_least)


def flag(request, field):
    """The value of a field that is `true` or `false`; left out, it is False."""
    value = request.get(field, False)
    require(type(value) is bool)
    return value


def day_of(request):
    """The `day` a command asks about; left out, it is None, which stands for the present day."""
    return number_or_present(request, "day")


def week_of(request):
    """The `week` a command asks about; left out, it is None, which stands for the present week."""
    return number_or_present(request, "week")


def number_or_present(request, field):
    return whole_number(request[field], at_least=0) if field in request else None


def new_room_name(given):
    """The name under which a room is made. Every command that makes a room takes it from here."""
    name = given.strip()
    require(0 < len(name) <= LONGEST_ROOM_NAME)
    return name
