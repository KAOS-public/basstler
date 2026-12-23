"""The names that users invent, and the values that they stand for.

Capital and small letters are the same in a name.
"""

import re

from errors import BadName, TextError

LONGEST_NAME = 20
# What may follow the first letter of a name, apart from further letters.
DIGITS_AND_HYPHEN = "0123456789-"
# Two opening braces, which stand for one, or braces with no further braces
# inside, so also the innermost of nested ones.
BRACES = re.compile(r"\{\{|\{([^{}]*)\}")


def is_name(word):
    return (len(word) <= LONGEST_NAME
            and word[:1].isalpha()
            and all(character.isalpha() or character in DIGITS_AND_HYPHEN
                    for character in word))


def check_name(word):
    """Raise a BadName if the word is not a name."""
    if not is_name(word):
        raise BadName(word)


class Values:
    """The values that names have been given so far."""

    def __init__(self):
        self.by_name = {}  # The names are kept in small letters.

    def set(self, name, value):
        self.by_name[name.lower()] = value

    def put_in(self, line, line_number):
        """Return the line with every {name} replaced by its value.

        Every {{ becomes a single brace, which starts no {name}. A value that
        is put in is not searched again. The leftmost name without a value
        raises a TextError.
        """
        return BRACES.sub(
            lambda match: self.replacement(match, line_number), line)

    def replacement(self, match, line_number):
        """Return what stands in the place of the braces that were found."""
        written, inside = match[0], match[1]
        if inside is None:  # Two opening braces.
            return "{"
        if not is_name(inside):
            return written
        if inside.lower() not in self.by_name:
            raise TextError(line_number, f"unknown value: {inside}")
        return self.by_name[inside.lower()]
