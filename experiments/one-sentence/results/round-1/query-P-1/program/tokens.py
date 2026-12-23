"""Splits a query line into words and signs and hands them out in order."""

import re

from errors import BadQuery
from quoting import QUOTED_PATTERN
from values import NUMBER_PATTERN

NAME_PATTERN = r"[A-Za-z][A-Za-z0-9_]*"
RESERVED_WORDS = frozenset({"table", "end", "from", "select"})
# The first alternative that fits wins. Whole numbers without a sign are words.
TOKEN = re.compile(
    "|".join(
        [
            QUOTED_PATTERN,  # quoted text
            rf"\${NAME_PATTERN}",  # value from the command line
            rf"(?=-|[0-9]+\.){NUMBER_PATTERN}",  # number with `-` or `.`
            r"[A-Za-z0-9_]+",  # word
            r"!=|<=|>=",  # signs of two characters
            r"\S",
        ]
    )
)


def as_name(token):
    """Returns the token if it can name a table or a column."""
    if token in RESERVED_WORDS or not re.fullmatch(NAME_PATTERN, token):
        raise BadQuery()
    return token


def tokens_behind_groups(tokens):
    """Returns what follows the `)` of each `(`, or None at the end.

    A `(` is known by its distance from the end of the tokens, which stays the
    same when a token in front of it is split.
    """
    behind = {}
    open_places = []
    for place, token in enumerate(tokens):
        if token == "(":
            open_places.append(place)
        elif token == ")" and open_places:
            following = tokens[place + 1] if place + 1 < len(tokens) else None
            behind[len(tokens) - open_places.pop()] = following
    return behind


class Tokens:
    def __init__(self, text, settings):
        self.settings = settings  # the values that `$` names stand for
        self._tokens = TOKEN.findall(text)
        self._position = 0
        self._behind_groups = tokens_behind_groups(self._tokens)

    def at_end(self):
        return self._position == len(self._tokens)

    def take(self):
        if self.at_end():
            raise BadQuery()
        self._position += 1
        return self._tokens[self._position - 1]

    def peek(self, distance=0):
        """Returns a token to come without taking it, or None past the end."""
        place = self._position + distance
        return self._tokens[place] if place < len(self._tokens) else None

    def peek_behind_group(self):
        """Returns what follows the `)` of the `(` that comes next, if any."""
        return self._behind_groups.get(len(self._tokens) - self._position)

    def step_back(self):
        """Gives back the token that was taken last."""
        self._position -= 1

    def accept(self, expected):
        """Takes the next token only if it is `expected`; says whether it did."""
        found = self.peek() == expected
        if found:
            self._position += 1
        return found

    def accept_operator(self, signs):
        """Takes the next token if it is one of `signs`, else returns None.

        To be called only behind a value or `)`: there a `-` always subtracts,
        so it is first split off a number that was read together with it.
        """
        if self.at_end():
            return None
        token = self._tokens[self._position]
        if token.startswith("-") and len(token) > 1:
            here = slice(self._position, self._position + 1)
            self._tokens[here] = ["-", token[1:]]
        return next((sign for sign in signs if self.accept(sign)), None)

    def expect(self, expected):
        if not self.accept(expected):
            raise BadQuery()

    def take_name(self):
        return as_name(self.take())
