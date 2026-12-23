"""Refusals, and the checks of values that a command gives."""

LONGEST_NAME = 12


class Refused(Exception):
    """A command that is not accepted; `code` is the error it is answered with, `details` what else the answer says."""

    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details


def accepted(fields):
    """The answer to an accepted command."""
    return {"ok": True, **fields}


def given_name(text):
    """A name that a command gives to something or someone, as it is to be kept."""
    name = text.strip()
    if not 1 <= len(name) <= LONGEST_NAME:
        raise Refused("bad_name")
    return name


def given_by(command):
    """The name of the person who gives the command; None if it does not say."""
    by = command.get("by")
    return None if by is None else given_name(by)


def checked_amount(amount, least=1):
    """An amount of money in whole cents. `type` rather than `isinstance`: true is not a number."""
    if type(amount) is not int or amount < least:
        raise Refused("bad_amount")
    return amount


def checked_day(day, today):
    """A day after today. `type` rather than `isinstance`: true is not a number."""
    if type(day) is not int or day <= today:
        raise Refused("bad_day")
    return day


def checked_past_day(day, today):
    """A day that has begun: from day 1 up to today. `type` rather than `isinstance`: true is not a number."""
    if type(day) is not int or not 1 <= day <= today:
        raise Refused("bad_day")
    return day


def asked_first(command):
    """How many entries of its list a reading command asks for with `first`; None, which slices to all, if not said."""
    return checked_amount(command["first"]) if "first" in command else None
