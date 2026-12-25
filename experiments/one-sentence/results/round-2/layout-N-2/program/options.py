"""Reading the options that follow the command, each with one value.

An option table maps each option of a command to a reader of its value. A reader
takes the text of the value and returns what it means, or None if not allowed.
"""

import re

NUMBER = re.compile(r"0|[1-9][0-9]*")


class ArgumentError(Exception):
    """Wrong arguments; the message is what is wrong with the first of them."""


def error_about(problem, text):
    """Name the text that has the problem; no space is left at an empty one."""
    return ArgumentError(f"{problem}: {text}" if text else f"{problem}:")


def number_between(low, high):
    """Return a reader of the numbers from `low` to `high`, both included."""

    def read(text):
        # The length is checked first: int() refuses thousands of digits.
        if not NUMBER.fullmatch(text) or len(text) > len(str(high)):
            return None
        number = int(text)
        return number if low <= number <= high else None

    return read


def keyword_of(option):
    return option.removeprefix("--").replace("-", "_")


def read_option(option, remaining, readers, values):
    """Check `option` and take its value from the `remaining` arguments."""
    if option not in readers:
        raise error_about("unknown option", option)
    if keyword_of(option) in values:
        raise error_about("option given twice", option)
    text = next(remaining, None)
    if text is None:
        raise error_about("missing value", option)
    value = readers[option](text)
    if value is None:
        raise error_about(f"bad value: {option}", text)
    return value


def read_options(arguments, readers):
    """Return the values of the given options by keyword (`--width`: `width`)."""
    values = {}
    remaining = iter(arguments)
    for option in remaining:
        values[keyword_of(option)] = read_option(
            option, remaining, readers, values
        )
    return values
