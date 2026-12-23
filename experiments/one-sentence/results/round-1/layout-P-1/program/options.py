"""Reads the options that follow a command.

Every option takes the argument after it as its value, whatever it looks like.
A command describes its options as a mapping from each name to a reader, which
turns a value into what it stands for, or into None if it is not allowed.
"""

import re

NUMBER = re.compile("0|[1-9][0-9]*")


class ArgumentError(Exception):
    """A wrong argument; the message is the line to print."""


def read_options(arguments, readers):
    """Return the value of every given option by its name.

    The arguments are checked from left to right, and the first wrong one
    raises an ArgumentError.
    """
    values = {}
    remaining = iter(arguments)
    for name in remaining:
        if name not in readers:
            raise argument_error("unknown option", name)
        if name in values:
            raise argument_error("option given twice", name)
        values[name] = read_value(name, next(remaining, None), readers[name])
    return values


def read_value(name, argument, reader):
    """Return what the argument after the option stands for."""
    if argument is None:
        raise argument_error("missing value", name)
    value = reader(argument)
    if value is None:
        raise argument_error(f"bad value: {name}", argument)
    return value


def argument_error(problem, subject):
    """Return the error; an empty subject leaves no space after the colon."""
    ending = f" {subject}" if subject else ""
    return ArgumentError(f"error: {problem}:{ending}")


def number_between(lowest, highest):
    """Return a reader of numbers from lowest to highest, both included."""
    def read(argument):
        # The length is checked first: int() refuses thousands of digits.
        if len(argument) > len(str(highest)) or not NUMBER.fullmatch(argument):
            return None
        number = int(argument)
        return number if lowest <= number <= highest else None

    return read
