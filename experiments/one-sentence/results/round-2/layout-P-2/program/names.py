"""The names that users invent, and the values they stand for.

A name is a letter followed by letters, digits or "-", at most LONGEST_NAME
characters in all. Capital and small letters are the same, so values are kept
under the key of their name.
"""

import re

from blocks import TextError

LONGEST_NAME = 20
# A doubled "{", or braces with no further braces inside; the group is what
# those are around and None for a doubled "{".
BRACES = re.compile(r"\{\{|\{([^{}]*)\}")


def is_name(word):
    """Tell whether the word follows the rule for names."""
    return (
        len(word) <= LONGEST_NAME
        and word[:1].isalpha()
        and all(c.isalpha() or c.isdecimal() or c == "-" for c in word)
    )


def key_of(name):
    """Return what is the same for all ways to write the name."""
    return name.lower()


def read_name(line_number, word):
    """Return the key of the name a directive got, or raise TextError."""
    if not is_name(word):
        raise TextError(line_number, "bad name", word)
    return key_of(word)


def put_values(line_number, line, values):
    """Replace each {name} by its value and each {{ by {, from left to right.

    The values, by key, that are put in are not searched again. TextError is
    raised for the leftmost name that has no value.
    """
    def replacement(match):
        written, name = match.group(0, 1)
        if name is None:
            return "{"
        if not is_name(name):
            return written
        if key_of(name) not in values:
            raise TextError(line_number, "unknown value", name)
        return values[key_of(name)]

    return BRACES.sub(replacement, line)
