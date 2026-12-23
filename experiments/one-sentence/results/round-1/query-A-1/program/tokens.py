import re
from decimal import Decimal

from errors import BadQuery
from quoting import QUOTED
from values import NUMBER

OPERATORS = {"+", "-", "*", "/", "&"}
WORDS = {"table", "end", "from", "select"}
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
DIGITS = re.compile(r"[0-9]+")
# A `$` directly before a name stands for a value set on the command line.
VALUE_NAME = re.compile(rf"\${NAME.pattern}")
# Tried in this order; a sign or quote that fits nothing longer stands alone.
TOKEN = re.compile(
    "|".join(
        [
            QUOTED.pattern,
            NUMBER.pattern,
            VALUE_NAME.pattern,
            r"[A-Za-z0-9_]+",
            r"[!<>]=",
            r"\S",
        ]
    )
)


def is_name(token):
    return NAME.fullmatch(token) is not None and token not in WORDS


def name_key(name):
    """Equal for two names that differ only in capital and small letters."""
    return name.lower()


def is_quoted(token):
    return QUOTED.fullmatch(token) is not None


def parse_list(tokens, parse_item):
    """One or more items with commas between them."""
    items = [parse_item(tokens)]
    while tokens.accept(","):
        items.append(parse_item(tokens))
    return items


class Tokens:
    """The words and signs of one line, consumed from left to right."""

    def __init__(self, line, find_value):
        # Gets the value of a `$` name; kept here for whoever reads a value.
        self.find_value = find_value
        self._tokens = TOKEN.findall(line)
        self._position = 0

    def at_end(self):
        return self._position == len(self._tokens)

    def take(self):
        if self.at_end():
            raise BadQuery()
        self._position += 1
        return self._tokens[self._position - 1]

    def peek(self, ahead=0):
        """The token that many places after the next one, or None past the end."""
        position = self._position + ahead
        return self._tokens[position] if position < len(self._tokens) else None

    def accept(self, expected):
        """Consume the next token only if it is the expected one."""
        found = self.peek() == expected
        if found:
            self._position += 1
        return found

    def accept_operator(self):
        """Consume and return `+ - * / &` if one comes next, else return None.

        To be asked right after a value or `)`: there a `-` always subtracts,
        so one that was read as the sign of a number is split off from it.
        """
        if self.at_end():
            return None
        token = self._tokens[self._position]
        if token in OPERATORS:
            self._position += 1
            return token
        if token.startswith("-"):
            self._tokens[self._position] = token[1:]
            return "-"
        return None

    def expect(self, expected):
        if not self.accept(expected):
            raise BadQuery()

    def whole_number(self):
        """A number written with digits only."""
        token = self.take()
        if not DIGITS.fullmatch(token):
            raise BadQuery()
        # By way of Decimal, which reads any number of digits.
        return int(Decimal(token))

    def name(self):
        token = self.take()
        if not is_name(token):
            raise BadQuery()
        return token
