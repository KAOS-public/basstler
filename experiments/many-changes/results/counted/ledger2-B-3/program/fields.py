"""Rules for the values that commands carry."""

from errors import Refused

MAX_NAME_LENGTH = 12


def new_name(text):
    """A name that a command gives to something or someone."""
    name = text.strip() if isinstance(text, str) else ""
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def new_name_or_null(value):
    """Like `new_name`, but null stands for nobody."""
    return None if value is None else new_name(value)


def _whole_number(value, least):
    # type() rather than isinstance(): JSON true arrives as a kind of int.
    if type(value) is not int or value < least:
        raise Refused("bad_amount")
    return value


def weighted_accounts(value):
    """A list of one or more accounts with weights, as (account, weight)."""
    if not isinstance(value, list) or not value:
        raise Refused("bad_command")
    # The shape of every item comes first: bad_command is before bad_amount.
    pairs = [_account_and_weight(item) for item in value]
    # The account is only looked up later, so it stays as it is.
    return [(account, amount(weight)) for account, weight in pairs]


def _account_and_weight(item):
    if not isinstance(item, dict) or not {"account", "weight"} <= item.keys():
        raise Refused("bad_command")
    return item["account"], item["weight"]


def choice(value, allowed):
    """One of a few fixed words; any other makes it no command we know."""
    if value not in allowed:
        raise Refused("unknown_command")
    return value


def amount(value):
    return _whole_number(value, least=1)


def from_zero(value):
    """A value that may be nothing, such as a credit limit or a fee rate."""
    return _whole_number(value, least=0)


def from_zero_or_null(value):
    """Like `from_zero`, but null stands for none at all."""
    return None if value is None else from_zero(value)
