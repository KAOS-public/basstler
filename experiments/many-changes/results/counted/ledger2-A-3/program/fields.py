"""Checks for the values that commands carry."""

from errors import Refused

MAX_NAME_LENGTH = 12


def clean_name(text):
    """Return a newly given name without the blanks around it."""
    name = text.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def check_amount(value, least=1):
    """Return the amount if it is a whole number of at least `least`."""
    # type() rather than isinstance(): JSON true arrives as a bool, an int subclass.
    if type(value) is not int or value < least:
        raise Refused("bad_amount")
    return value
