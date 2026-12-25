"""Splits a query into words and signs, and hands them out one by one."""

import re

from errors import BadQuery
from values import NUMBER, TEXT

TOKEN = re.compile(rf"{TEXT.pattern}|{NUMBER.pattern}|\$\w+|\w+|[!<>]=|\S")
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
RESERVED = frozenset({"table", "end", "from", "select"})


def is_name(word):
    return NAME.fullmatch(word) is not None and word not in RESERVED


def is_value_name(word):
    """Tells whether the word is `$<name>`; words of the language are allowed."""
    return word.startswith("$") and NAME.fullmatch(word[1:]) is not None


class Tokens:
    def __init__(self, line, values):
        self.values = values  # the values given at the start, by name key
        self._tokens = TOKEN.findall(line)
        self._position = 0

    def at_end(self):
        return self._position == len(self._tokens)

    def peek(self, ahead=0):
        """Returns a token still to come without taking it, or None."""
        position = self._position + ahead
        return self._tokens[position] if position < len(self._tokens) else None

    def take(self):
        if self.at_end():
            raise BadQuery()
        token = self._tokens[self._position]
        self._position += 1
        return token

    def accept(self, expected):
        """Takes the next token only if it is the expected one."""
        found = not self.at_end() and self._tokens[self._position] == expected
        if found:
            self._position += 1
        return found

    def accept_operator(self, operators):
        """Takes the next sign if it is one of the operators, else gives None.

        It is only asked for after a value or `)`, where a `-` always
        subtracts: a number written with a sign is split, and its digits stay.
        """
        if self.at_end():
            return None
        token = self._tokens[self._position]
        if token in operators:
            self._position += 1
            return token
        if token.startswith("-") and NUMBER.fullmatch(token):
            self._tokens[self._position] = token[1:]
            return "-"
        return None

    def expect(self, expected):
        if not self.accept(expected):
            raise BadQuery()

    def take_name(self):
        token = self.take()
        if not is_name(token):
            raise BadQuery()
        return token
