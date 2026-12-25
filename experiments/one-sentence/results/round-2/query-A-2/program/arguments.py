"""The values given at the start, as `--set <name>=<value>`."""

from lexer import NAME
from table import name_key
from values import NUMBER, number_key, text_key


class BadArguments(Exception):
    pass


def value_key(value):
    """Returns the key of a value: a number if all of it has that form."""
    return number_key(value) if NUMBER.fullmatch(value) else text_key(value)


def parse_setting(flag, setting):
    """Returns the name and the value of `--set <name>=<value>`."""
    name, equals, value = setting.partition("=")
    if flag != "--set" or not equals or not NAME.fullmatch(name):
        raise BadArguments()
    return name, value


def parse_arguments(arguments):
    """Maps the name key of each value set to the key of the value."""
    if len(arguments) % 2:
        raise BadArguments()
    values = {}
    for flag, setting in zip(arguments[::2], arguments[1::2]):
        name, value = parse_setting(flag, setting)
        values[name_key(name)] = value_key(value)
    return values
