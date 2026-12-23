"""Checks on the values that commands carry."""

from errors import Refused

MAX_NAME_LENGTH = 12
FEE_KINDS = ("withdraw", "transfer")


def clean_name(name):
    name = name.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def checked_owner(owner):
    """None stands for no owner."""
    if owner is None:
        return None
    return clean_name(owner)


def given_by(name):
    """Who gives a command; None if it does not say.

    It is only compared with owners, so it is never refused for itself.
    """
    return name.strip() if isinstance(name, str) else None


def checked_fee_kind(kind):
    """The command that a fee is for."""
    if kind not in FEE_KINDS:
        raise Refused("unknown_command")
    return kind


def checked_hold_number(number):
    return _checked_number(number, "unknown_hold")


def checked_payment_number(number):
    return _checked_number(number, "unknown_payment")


def checked_day(day):
    """Whether the day is late enough is up to the bank."""
    return _checked_number(day, "bad_day")


def checked_amount(amount):
    return _checked_whole_number(amount, least=1)


def checked_limit(limit):
    return _checked_whole_number(limit, least=0)


def checked_daily_limit(limit):
    """None stands for no limit."""
    if limit is None:
        return None
    return checked_limit(limit)


def checked_rate(rate):
    return _checked_whole_number(rate, least=0)


def checked_interest_rate(rate):
    return _checked_whole_number(rate, least=1)


def checked_receivers(receivers):
    """The names of the accounts that a split goes to."""
    return tuple(clean_name(receiver["account"]) for receiver in receivers)


def checked_weights(receivers):
    """The weights of a split, one for each receiver; there has to be one."""
    if not receivers:
        raise Refused("bad_amount")
    return tuple(checked_amount(receiver["weight"]) for receiver in receivers)


def _checked_number(number, code):
    """Only a whole number passes; true and 1.0 are none."""
    # type() rather than isinstance(): JSON true arrives as a bool, an int subclass.
    if type(number) is not int:
        raise Refused(code)
    return number


def _checked_whole_number(number, least):
    if type(number) is not int or number < least:
        raise Refused("bad_amount")
    return number
