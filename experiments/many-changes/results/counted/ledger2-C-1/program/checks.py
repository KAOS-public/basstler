"""The refusal of a command and the checks on the values it gives."""

LONGEST_NAME = 12


class Refused(Exception):
    """A command is refused; `code` is the error code, `more` are further fields of the answer."""

    def __init__(self, code, **more):
        super().__init__(code)
        self.code = code
        self.more = more


def clean_name(name):
    name = name.strip()
    if not 1 <= len(name) <= LONGEST_NAME:
        raise Refused("bad_name")
    return name


def check_amount(amount, least=1):
    """Refuse what is not a whole number of at least `least`."""
    # type() and not isinstance(): JSON true arrives as bool, which is a kind of int
    if type(amount) is not int or amount < least:
        raise Refused("bad_amount")


def check_day(day, after):
    """Refuse what is not the number of a day later than `after`."""
    if type(day) is not int or day <= after:
        raise Refused("bad_day")


def check_limit(limit):
    """Refuse what is neither null, for no limit, nor a whole number of at least 0."""
    if limit is not None:
        check_amount(limit, least=0)


def check_reached_day(day, today):
    """Refuse what is not the number of a day from 1 up to today."""
    if type(day) is not int or not 1 <= day <= today:
        raise Refused("bad_day")
