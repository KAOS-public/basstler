"""The names that users invent, and the values that are put in for them."""

import re

# A letter, then letters, digits or `-`, at most 20 characters in all.
NAME = r"[A-Za-z][A-Za-z0-9-]{0,19}"
# Two braces that stand for one, or else a name in braces.
PLACEHOLDER = re.compile(r"\{\{|\{(" + NAME + r")\}")


class BadName(Exception):
    """The message is what stands where a name should and is none."""


class UnknownValue(Exception):
    """The message is the name, as written, that has no value."""


def key_of(name):
    """Return the form of `name` that is the same however it is capitalized.

    Every name that a user invents goes through here; BadName if it is none.
    """
    if not re.fullmatch(NAME, name):
        raise BadName(name)
    return name.lower()


def put_in_values(line, values):
    """Replace each `{name}` by its value and each `{{` by `{`.

    This goes from left to right, and what is put in is not searched again.
    `values` are by the key of the name. UnknownValue at the first name without
    one.
    """

    def replacement(match):
        name = match[1]
        if name is None:
            return "{"
        key = key_of(name)
        if key not in values:
            raise UnknownValue(name)
        return values[key]

    return PLACEHOLDER.sub(replacement, line)
