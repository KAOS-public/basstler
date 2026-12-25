"""Read the options that follow a command.

The options of a command are a dictionary that maps each name, such as
"--width", to a function that turns the written value into the value to use,
or into None if the written value is not allowed.
"""

import re

NUMBER = re.compile(r"0|[1-9][0-9]*")


class OptionError(Exception):
    """The first wrong argument, described in the words shown to the user."""


def read_options(arguments, options):
    """Return the given values by keyword, as in {"width": 80}.

    Arguments are checked from left to right; OptionError reports the first
    wrong one.
    """
    values = {}
    remaining = iter(arguments)
    for name in remaining:
        if name not in options:
            raise OptionError(f"unknown option: {name}")
        keyword = name.lstrip("-").replace("-", "_")
        if keyword in values:
            raise OptionError(f"option given twice: {name}")
        values[keyword] = read_value(name, next(remaining, None), options[name])
    return values


def read_value(name, written, convert):
    """Return the value of one option; written is None if nothing follows."""
    if written is None:
        raise OptionError(f"missing value: {name}")
    value = convert(written)
    if value is None:
        shown = f" {written}" if written else ""
        raise OptionError(f"bad value: {name}:{shown}")
    return value


def number_between(lowest, highest):
    """Return a converter for whole numbers from lowest to highest."""
    def convert(written):
        # The length is checked first because int() rejects huge numbers.
        if len(written) > len(str(highest)) or not NUMBER.fullmatch(written):
            return None
        number = int(written)
        return number if lowest <= number <= highest else None

    return convert
