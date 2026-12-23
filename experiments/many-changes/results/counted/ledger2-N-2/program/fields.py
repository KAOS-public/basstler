"""Checks of the values a command carries, before any account is looked at."""

from errors import Refused
from fees import FEE_KINDS

MAX_NAME_LENGTH = 12


def new_name(value):
    """A name being given to something or someone, without outer blanks."""
    name = value.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def owner(value):
    """The name of who is to own something, or None for no owner."""
    return None if value is None else new_name(value)


def _whole_number(value, least):
    # type() rather than isinstance(): JSON true arrives as a bool, an int subclass.
    if type(value) is not int or value < least:
        raise Refused("bad_amount")
    return value


def fee_kind(value):
    """The name of a command that has a fee."""
    if value not in FEE_KINDS:
        raise Refused("unknown_command")
    return value


def rate(value):
    """A whole number of hundredths of a percent, at least 0."""
    return _whole_number(value, 0)


def interest_rate(value):
    """A whole number of hundredths of a percent, at least 1."""
    return _whole_number(value, 1)


def amount(value):
    """A whole number of cents, at least 1."""
    return _whole_number(value, 1)


def recipients(value):
    """Who is to receive parts of an amount, as pairs of account and weight."""
    if not value:
        raise Refused("bad_command")
    return [(entry["account"], _whole_number(entry["weight"], 1)) for entry in value]


def limit(value):
    """A whole number of cents that bounds something, at least 0."""
    return _whole_number(value, 0)


def daily_limit(value):
    """A bound in money for one day, or None for no bound."""
    return None if value is None else limit(value)
