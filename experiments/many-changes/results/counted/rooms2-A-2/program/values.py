"""Checks of the values that commands carry."""

from errors import Refused

LONGEST_ROOM_NAME = 12


def whole_number(value, least, most=float("inf")):
    """Return value as an int, if it is a whole number from `least` to `most`.

    A command's `day` or `week` is a whole number of at least 0. It can be left
    out and then is that of the present time.
    """
    if isinstance(value, bool):  # JSON true and false are not numbers
        raise Refused("bad_value")
    is_whole = isinstance(value, int) or (
        isinstance(value, float) and value.is_integer()
    )
    if not is_whole or not least <= value <= most:
        raise Refused("bad_value")
    return int(value)


def require_different(first, second):
    """Refuse two values of a command that name the same thing."""
    # JSON true is not the number 1, although Python holds them equal.
    same_kind = isinstance(first, bool) == isinstance(second, bool)
    if same_kind and first == second:
        raise Refused("bad_value")


def true_or_false(value):
    """Return value, if it is JSON true or false."""
    if not isinstance(value, bool):
        raise Refused("bad_value")
    return value


def room_parts(value):
    """Return the set of names that a command gives as parts of a room."""
    if not isinstance(value, list):
        raise Refused("bad_value")
    if not all(isinstance(name, str) for name in value):
        raise Refused("bad_value")
    if len(set(value)) < 2:
        raise Refused("bad_value")
    return frozenset(value)


def new_room_name(text):
    """Return a new room's name. Every command that makes a room uses this."""
    name = text.strip()
    if not 1 <= len(name) <= LONGEST_ROOM_NAME:
        raise Refused("bad_value")
    return name
