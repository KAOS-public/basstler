"""Reads the tokens of a query from left to right."""

from decimal import Decimal

from errors import BadQuery
from lexis import is_count, is_name, tokenize
from values import parse_value


class TokenStream:
    def __init__(self, line, given):
        self._given = given  # the values set at the start
        self._tokens = tokenize(line)
        self._position = 0
        self._closings = _closing_positions(self._tokens)

    def at_end(self):
        return self._position == len(self._tokens)

    def accept(self, expected):
        """Consumes the next token if it is the expected one."""
        found = not self.at_end() and self._tokens[self._position] == expected
        if found:
            self._position += 1
        return found

    def upcoming(self, count):
        """Returns up to count of the next tokens without consuming them."""
        return self._tokens[self._position : self._position + count]

    def after_parentheses(self):
        """Returns the token behind the `)` of the `(` that comes next.

        Returns an empty text if there is no such token.
        """
        closing = self._closings.get(self._position, len(self._tokens))
        return "".join(self._tokens[closing + 1 : closing + 2])

    def accept_after_value(self, choices):
        """Consumes a sign that is a key of choices and returns its value.

        Returns None and consumes nothing if no such sign comes next. This is
        for the place after a value, where a `-` always is a sign of its own.
        """
        if self.at_end():
            return None
        token = self._tokens[self._position]
        if token.startswith("-") and len(token) > 1:
            # The number that the `-` touches stays as the next token.
            self._tokens[self._position] = token[1:]
            return choices["-"]
        if token not in choices:
            return None
        self._position += 1
        return choices[token]

    def expect(self, expected):
        if not self.accept(expected):
            raise BadQuery()

    def name(self):
        token = self._take()
        if not is_name(token):
            raise BadQuery()
        return token

    def count(self):
        """Consumes a number of rows, which is written with digits only."""
        token = self._take()
        if not is_count(token):
            raise BadQuery()
        # By way of Decimal, as that reads numbers of any length.
        return int(Decimal(token))

    def value(self):
        value = parse_value(self._take(), self._given)
        if value is None:
            raise BadQuery()
        return value

    def one_of(self, choices):
        """Consumes a token that is a key of choices and returns its value."""
        token = self._take()
        if token not in choices:
            raise BadQuery()
        return choices[token]

    def list_of(self, parse_item):
        """Parses one or more items with commas between them."""
        items = [parse_item()]
        while self.accept(","):
            items.append(parse_item())
        return items

    def _take(self):
        if self.at_end():
            raise BadQuery()
        token = self._tokens[self._position]
        self._position += 1
        return token


def _closing_positions(tokens):
    """Returns for the position of each closed `(` the position of its `)`."""
    closings = {}
    opened = []
    for position, token in enumerate(tokens):
        if token == "(":
            opened.append(position)
        elif token == ")" and opened:
            closings[opened.pop()] = position
    return closings
