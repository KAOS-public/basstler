"""The named values of a text and their places, written "{name}"."""

import re

import names

# A doubled opening brace, or braces with no further braces inside, so the
# innermost ones.
PLACE = re.compile(r"\{\{|\{([^{}]*)\}")


class Unknown(Exception):
    """A name without a value; holds the name as written."""


class Values:
    """The values that were set so far."""

    def __init__(self):
        self._by_key = {}

    def set(self, name, value):
        """Give the name the value; raises names.BadName."""
        self._by_key[names.key(name)] = value

    def put_in(self, line):
        """Replace each "{name}" by its value and each "{{" by "{".

        The line is searched once, from the left. Raises Unknown for the first
        name without a value.
        """
        return PLACE.sub(self._replacement, line)

    def _replacement(self, place):
        name = place[1]
        if name is None:
            return "{"
        if not names.is_name(name):
            return place[0]
        try:
            return self._by_key[names.key(name)]
        except KeyError:
            raise Unknown(name) from None
