"""Read the options that follow a command.

The known options of a command are a dict from each name, such as "--width",
to a reader that returns the value of a text, or None if it is not allowed.
"""
import re


class ArgumentError(Exception):
    """The first wrong argument; its message is the line to print."""


def number(low, high):
    """Return a reader of whole numbers from low to high."""
    def read(text):
        # The length is checked first: int() refuses very long texts.
        if len(text) > len(str(high)) or not re.fullmatch("0|[1-9][0-9]*", text):
            return None
        value = int(text)
        return value if low <= value <= high else None
    return read


def parse_options(arguments, known):
    """Return the values of the given options, keyed by name without "--"."""
    values = {}
    remaining = iter(arguments)
    for name in remaining:
        key = name.removeprefix("--")
        check_name(name, known, given=key in values)
        values[key] = read_value(name, known[name], next(remaining, None))
    return values


def check_name(name, known, given):
    if name not in known:
        raise ArgumentError(f"error: unknown option: {name}")
    if given:
        raise ArgumentError(f"error: option given twice: {name}")


def read_value(name, read, text):
    """Return the value of the text that follows the option, None if none does."""
    if text is None:
        raise ArgumentError(f"error: missing value: {name}")
    value = read(text)
    if value is None:
        shown = f" {text}" if text else ""
        raise ArgumentError(f"error: bad value: {name}:{shown}")
    return value
