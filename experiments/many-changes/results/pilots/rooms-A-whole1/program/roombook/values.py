"""Checks of the values that commands carry."""
from roombook.errors import Refused


def require(condition):
    if not condition:
        raise Refused("bad_value")


def is_whole(value, at_least):
    # JSON true is never given for a number, so bool needs no special case.
    return isinstance(value, int) and value >= at_least


def whole(value, at_least=0):
    require(is_whole(value, at_least))
    return value


def whole_or_null(value, at_least=0):
    return None if value is None else whole(value, at_least)


def span(command):
    """The `start` and `end` of a command."""
    start = whole(command["start"])
    end = whole(command["end"], at_least=start + 1)
    return start, end


def people(command):
    return whole(command.get("people", 1), at_least=1)
