"""Checks of the values that commands carry."""

from refusal import Refused

LONGEST_ROOM_NAME = 12


def whole_number(value, at_least, at_most=None):
    """The value, if it is a whole number of at least `at_least` and, when given, at most `at_most`."""
    if type(value) is not int or value < at_least or (at_most is not None and value > at_most):
        raise Refused("bad_value")
    return value


def whole_number_or_null(command, field, at_least):
    """The field of a command, which must be there and be null or a whole number of at least `at_least`."""
    if field in command and command[field] is None:
        return None
    return whole_number(command.get(field), at_least)


def true_or_false(value):
    """The value, if it is true or false."""
    if type(value) is not bool:
        raise Refused("bad_value")
    return value


def different_names(value, at_least):
    """The different names in a list of names, if it is one and has at least `at_least` of them."""
    if type(value) is not list or not all(type(name) is str for name in value) or len(set(value)) < at_least:
        raise Refused("bad_value")
    return set(value)


def new_room_name(value):
    """The name under which a room is made; every command that makes a room takes its name through here."""
    name = value.strip()
    if not 1 <= len(name) <= LONGEST_ROOM_NAME:
        raise Refused("bad_value")
    return name
