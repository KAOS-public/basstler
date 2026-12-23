"""Reads the values that the command line gives to queries."""

import os
import re

from tables import name_key
from tokens import NAME_PATTERN
from values import cell_key

# The value may hold anything, even line breaks and more `=`.
SETTING = re.compile(rf"({NAME_PATTERN})=(.*)", re.DOTALL)


class BadArguments(Exception):
    """The command line is not made of `--set <name>=<value>` pairs."""


def as_written(argument):
    """Reads an argument as UTF-8, like the input, whatever the locale says."""
    return os.fsencode(argument).decode("utf-8", "surrogateescape")


def read_setting(option, pair):
    """Returns the name and the key of the value given by one pair."""
    setting = SETTING.fullmatch(as_written(pair))
    if option != "--set" or not setting:
        raise BadArguments()
    name, value = setting.groups()
    # Like a cell that is not in quotes, but nothing is stripped from it.
    return name_key(name), cell_key(value)


def read_settings(arguments):
    """Returns the key of every set value; a later one replaces an earlier."""
    if len(arguments) % 2:
        raise BadArguments()
    return dict(map(read_setting, arguments[::2], arguments[1::2]))
