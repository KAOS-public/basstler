"""Checks of the values a command carries, independent of the accounts."""

from bank import FEE_KINDS
from errors import Refused

MAX_NAME_LENGTH = 12


def clean_name(value):
    """Return the name without surrounding blanks, or refuse it."""
    name = value.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def clean_name_or_null(value):
    """Like `clean_name`, but None (JSON `null`) is accepted too."""
    return None if value is None else clean_name(value)


def check_fee_kind(value):
    """Return the name of a command that can have a fee, or refuse it."""
    kind = clean_name(value)
    if kind not in FEE_KINDS:
        raise Refused("unknown_command")
    return kind


def check_amount(value):
    """Return the amount if it is a whole number of cents of at least 1."""
    return _check_whole(value, minimum=1)


def check_weights(parts):
    """Return the weights of the parts of a split; there has to be a part."""
    # No parts weigh nothing, and nothing can be divided by that.
    if not parts:
        raise Refused("bad_amount")
    return [check_amount(part["weight"]) for part in parts]


def check_zero_or_more(value):
    """Return a limit or rate if it is a whole number of at least 0."""
    return _check_whole(value, minimum=0)


def check_zero_or_more_or_null(value):
    """Like `check_zero_or_more`, but None (JSON `null`) is accepted too."""
    return None if value is None else check_zero_or_more(value)


def _check_whole(value, minimum):
    # type() rather than isinstance(): True is an int to Python, not to us.
    if type(value) is not int or value < minimum:
        raise Refused("bad_amount")
    return value
