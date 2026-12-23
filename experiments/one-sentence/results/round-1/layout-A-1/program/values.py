"""Names that users invent, and the values that "{name}" stands for."""

import re
from dataclasses import dataclass, field

# A letter, then letters, digits or "-", at most 20 characters in all.
NAME = r"[A-Za-z][A-Za-z0-9-]{0,19}"
# A doubled brace, which stands for a single one, or a name in braces.
PLACEHOLDER = re.compile(rf"\{{\{{|\{{({NAME})\}}")


class BadName(Exception):
    """A word that cannot be a name; the message is the word."""


def check_name(word):
    """Return the word if it is a name, else raise BadName."""
    if not re.fullmatch(NAME, word):
        raise BadName(word)
    return word


class UnknownValue(Exception):
    """A name in braces that has no value; the message is the name."""


@dataclass
class Values:
    """The values by name; capital and small letters in a name are the same."""

    by_name: dict[str, str] = field(default_factory=dict)

    def set(self, name, value):
        self.by_name[name.lower()] = value

    def put_into(self, line):
        """Return the line with each "{name}" replaced by its value.

        "{{" becomes "{". The values that are put in are not searched again.
        Raise UnknownValue for the leftmost name that has no value.
        """
        return PLACEHOLDER.sub(self.replacement, line)

    def replacement(self, match):
        name = match[1]
        if name is None:
            return "{"
        try:
            return self.by_name[name.lower()]
        except KeyError:
            raise UnknownValue(name) from None
