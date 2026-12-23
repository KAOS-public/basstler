"""Checks of the values a command brings along."""

from refusal import Refused

LONGEST_NAME = 12


def given_name(text):
    """A name that a command gives to something or someone, without the blanks around it."""
    name = text.strip()
    if not 1 <= len(name) <= LONGEST_NAME:
        raise Refused("bad_name")
    return name


def later_day(value, today):
    """The number of a day after today."""
    if type(value) is not int or value <= today:
        raise Refused("bad_day")
    return value


def past_day(value, today):
    """The number of a day from the first one to today."""
    if type(value) is not int or not 1 <= value <= today:
        raise Refused("bad_day")
    return value


def whole_amount(value, least=1):
    """An amount of money in whole cents. The type is compared exactly because `True` is an `int` too."""
    if type(value) is not int or value < least:
        raise Refused("bad_amount")
    return value
