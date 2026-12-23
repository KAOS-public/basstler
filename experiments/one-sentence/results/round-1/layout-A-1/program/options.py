"""Read the options that follow a command.

A command describes its options as a mapping from the option's name to a
function that turns the written value into its meaning, or into None if the
value is not allowed.
"""

import re

WIDTHS = range(20, 201)
PAGE_LENGTHS = range(10, 201)
NUMBER = re.compile(r"[1-9][0-9]*")


class ArgumentError(Exception):
    """A wrong argument; the message says what is wrong with it."""


def parse_number(written, allowed):
    """Return the number if it is well written and in the range, else None."""
    if not NUMBER.fullmatch(written) or len(written) > len(str(allowed[-1])):
        return None
    number = int(written)
    return number if number in allowed else None


def parse_width(written):
    return parse_number(written, WIDTHS)


def parse_page(written):
    return parse_number(written, PAGE_LENGTHS)


def parse_options(arguments, known):
    """Return the values by option name without "--", checking left to right."""
    values = {}
    remaining = iter(arguments)
    for name in remaining:
        if name not in known:
            raise ArgumentError(f"unknown option: {name}")
        keyword = name.removeprefix("--")
        if keyword in values:
            raise ArgumentError(f"option given twice: {name}")
        values[keyword] = parse_value(name, next(remaining, None), known[name])
    return values


def parse_value(name, written, parse):
    """Return the meaning of one option's value; None stands for no argument."""
    if written is None:
        raise ArgumentError(f"missing value: {name}")
    value = parse(written)
    if value is None:
        shown = f" {written}" if written else ""
        raise ArgumentError(f"bad value: {name}:{shown}")
    return value
