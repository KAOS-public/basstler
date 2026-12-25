"""Reads the options that follow the command: pairs of a name and a value."""

import re


class OptionError(Exception):
    """Wrong arguments; the text says what is wrong with the first of them."""


def number(lowest, highest):
    """Return a reader for whole numbers from lowest to highest.

    A reader turns the text of a value into the value, or None if not allowed.
    """
    longest = len(str(highest))

    def read(text):
        # The length is checked first: int() refuses extremely long texts.
        if len(text) > longest or not re.fullmatch("0|[1-9][0-9]*", text):
            return None
        value = int(text)
        return value if lowest <= value <= highest else None

    return read


def parse(arguments, readers):
    """Return the values of the given options, keyed by name without "--".

    readers maps each option of the command to the reader of its value.
    Raises OptionError for the first wrong argument from the left.
    """
    values = {}
    remaining = iter(arguments)
    for name in remaining:
        if name not in readers:
            raise OptionError(f"unknown option: {name}")
        key = name.removeprefix("--")
        if key in values:
            raise OptionError(f"option given twice: {name}")
        values[key] = read_value(name, next(remaining, None), readers[name])
    return values


def read_value(name, text, read):
    if text is None:
        raise OptionError(f"missing value: {name}")
    value = read(text)
    if value is None:
        shown = f" {text}" if text else ""
        raise OptionError(f"bad value: {name}:{shown}")
    return value
