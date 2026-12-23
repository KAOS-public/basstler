"""Rules for the values that commands carry."""

from refusal import Refused

MAX_NAME_LENGTH = 12


def given_name(value):
    """Return a newly given name as it is to be stored."""
    name = value.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def given_name_or_none(value):
    """Return a newly given name as it is to be stored, or None for no name."""
    return None if value is None else given_name(value)


def amount(value):
    """Return an amount of money in cents."""
    return count(value)


def weighted_accounts(value):
    """Return the (account, weight) pairs of a list of accounts to divide money over."""
    # Without any weight there is nothing to divide by.
    if not value:
        raise Refused("bad_amount")
    return [(each["account"], count(each["weight"])) for each in value]


def limit(value):
    """Return a limit in cents, which may be 0."""
    return whole_number(value, minimum=0)


def daily_limit(value):
    """Return a daily limit in cents, which may be 0, or None for no limit."""
    return None if value is None else limit(value)


def rate(value):
    """Return a fee rate in hundredths of a percent, which may be 0."""
    return whole_number(value, minimum=0)


def interest_rate(value):
    """Return an interest rate in hundredths of a percent, at least 1."""
    return whole_number(value, minimum=1)


def count(value):
    """Return a number of things, at least 1."""
    return whole_number(value, minimum=1)


def whole_number(value, minimum):
    """Return a whole number of at least `minimum`; anything else is refused as a bad amount."""
    # type() rather than isinstance(): JSON true arrives as a bool, an int subclass.
    if type(value) is not int or value < minimum:
        raise Refused("bad_amount")
    return value
