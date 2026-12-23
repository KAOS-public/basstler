"""Refusals and the checks on the values a command carries."""

MAX_NAME_LENGTH = 12
# The commands that can carry a fee.
FEE_KINDS = ("withdraw", "transfer")


class Refused(Exception):
    """A command that is answered with an error code."""

    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        # Further fields of the answer.
        self.details = details


def new_name(text):
    """Return a name being given to something, without surrounding blanks."""
    name = text.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def owner(value):
    """Return the name of an owner, or None for no owner."""
    return None if value is None else new_name(value)


def amount(value):
    """Return an amount of money in cents."""
    return _whole_number(value, at_least=1)


def weight(value):
    """Return the weight of a share of a split amount."""
    return _whole_number(value, at_least=1)


def receivers(value):
    """Return the list of those an amount is split over, at least one."""
    # Money taken for nobody would be lost.
    if not value:
        raise Refused("bad_command")
    return value


def limit(value):
    """Return a credit limit in cents; 0 allows no credit."""
    return _whole_number(value, at_least=0)


def minimum(value):
    """Return a minimum balance in cents; 0 asks for none."""
    return _whole_number(value, at_least=0)


def daily_limit(value):
    """Return a daily limit in cents, or None for no limit."""
    return None if value is None else _whole_number(value, at_least=0)


def rate(value):
    """Return a fee rate in hundredths of a percent; 0 means no fee."""
    return _whole_number(value, at_least=0)


def interest_rate(value):
    """Return an interest rate in hundredths of a percent."""
    return _whole_number(value, at_least=1)


def fee_kind(value):
    """Return the name of a command whose fee can be set."""
    if value not in FEE_KINDS:
        raise Refused("bad_kind")
    return value


def _whole_number(value, at_least):
    # type() rather than isinstance(): JSON true arrives as a subclass of int.
    if type(value) is not int or value < at_least:
        raise Refused("bad_amount")
    return value
