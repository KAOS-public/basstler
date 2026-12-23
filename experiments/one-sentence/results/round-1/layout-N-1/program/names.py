"""The names that users invent, and the values that lines refer to by name.

All such names follow one rule, and capital and small letters are the same in
them. Values are kept in a dict from the key of each name.
"""
import re

# A letter, then letters, digits or "-", at most 20 characters in all.
NAME = "[A-Za-z][A-Za-z0-9-]{0,19}"
# Either a doubled brace, which stands for one, or a name in braces.
REFERENCE = re.compile(f"[{{][{{]|[{{]({NAME})[}}]")


class BadName(Exception):
    """What was given as a name is none; its message is that text."""


def name_key(name):
    """Return what a name is stored and looked up as; raise BadName."""
    if not re.fullmatch(NAME, name):
        raise BadName(name)
    return name.lower()


class UnknownValue(Exception):
    """A name in braces has no value; its message is the name as written."""


def put_in_values(line, values):
    """Return the line with each {name} replaced by its value and {{ by {.

    A value put in is not searched again. Raise UnknownValue for the leftmost
    name without one.
    """
    return REFERENCE.sub(lambda match: replacement(match, values), line)


def replacement(match, values):
    name = match[1]
    if name is None:
        return "{"
    key = name_key(name)
    if key not in values:
        raise UnknownValue(name)
    return values[key]
