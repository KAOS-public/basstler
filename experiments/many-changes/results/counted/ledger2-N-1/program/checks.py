"""Refusals and the rules for values that commands carry.

The order in which errors win is in REQUIREMENTS.md.
"""

from fees import FEE_KINDS

MAX_NAME_LENGTH = 12


class Refused(Exception):
    """A command is refused; the message is the error code.

    `details` are the further fields of the answer.
    """

    def __init__(self, code, **details):
        super().__init__(code)
        self.details = details


def given_name(text):
    """Return a newly given name without surrounding blanks.

    Not for names that only look something up.
    """
    name = text.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def valid_amount(value):
    return _whole_number(value, at_least=1)


def valid_weight(value):
    return _whole_number(value, at_least=1)


def valid_weights(receivers):
    """The weights of those that an amount is to be divided over, in order."""
    # With nobody to receive it there is no weight to divide the amount by.
    if not receivers:
        raise Refused("bad_amount")
    return [valid_weight(receiver["weight"]) for receiver in receivers]


def valid_limit(value):
    return _whole_number(value, at_least=0)


def valid_minimum(value):
    return _whole_number(value, at_least=0)


def valid_daily_limit(value):
    """None stands for no limit."""
    return None if value is None else valid_limit(value)


def valid_owner(value):
    """None stands for no owner."""
    return None if value is None else given_name(value)


def valid_rate(value):
    return _whole_number(value, at_least=0)


def valid_interest_rate(value):
    return _whole_number(value, at_least=1)


def valid_day(value, today):
    """A day that is still to come."""
    # type() rather than isinstance(), as for amounts.
    if type(value) is not int or value <= today:
        raise Refused("bad_day")
    return value


def valid_past_day(value, today):
    """A day that has begun: today or one before it."""
    if type(value) is not int or not 1 <= value <= today:
        raise Refused("bad_day")
    return value


def fee_kind(value):
    """Return the command whose fee is meant."""
    if value not in FEE_KINDS:
        raise Refused("unknown_command")
    return value


def _whole_number(value, at_least):
    # type() rather than isinstance(): JSON true must not count as 1.
    if type(value) is not int or value < at_least:
        raise Refused("bad_amount")
    return value
