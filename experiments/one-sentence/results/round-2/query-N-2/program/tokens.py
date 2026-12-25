"""Splitting a line into words and signs, and reading them in order."""
import re
from decimal import Decimal

from errors import BadQuery

NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
DIGITS = re.compile(r"[0-9]+")
# A double quote inside is written twice.
QUOTED_TEXT = re.compile(r'"[^"]*(?:""[^"]*)*"')
TWO_CHARACTER_SIGNS = re.compile(r"!=|<=|>=")
# A value given on the command line, see parameters.py.
PARAMETER = re.compile(rf"\${NAME.pattern}")
# The first pattern that fits wins; any other character is a token of its own.
TOKEN_PATTERNS = (QUOTED_TEXT, NAME, PARAMETER, NUMBER, TWO_CHARACTER_SIGNS)
TOKEN = re.compile(
    rf"\s*({'|'.join(pattern.pattern for pattern in TOKEN_PATTERNS)}|\S)")
RESERVED_WORDS = frozenset(
    {"table", "end", "from", "select", "where", "is", "not", "missing",
     "sort", "desc", "rename", "as", "let", "group", "count", "sum",
     "average", "min", "max", "join", "on",
     "first", "last", "by", "and", "or", "save", "upper", "lower", "length",
     "pivot", "append"})


def is_name(token):
    return bool(NAME.fullmatch(token)) and token not in RESERVED_WORDS


def _parentheses_around(tokens, words):
    """Return the positions of the "(" with one of these words inside."""
    found = set()
    opened = []  # positions of the "(" not yet closed
    for position, token in enumerate(tokens):
        if token == "(":
            opened.append(position)
        elif token == ")" and opened:
            opened.pop()
        elif token in words:
            _add_from_the_latest(found, opened)
    return found


def _add_from_the_latest(found, opened):
    for position in reversed(opened):
        if position in found:  # then all before it are, too
            break
        found.add(position)


class Tokens:
    def __init__(self, line, given):
        self.given = given  # the values from the command line
        self._tokens = TOKEN.findall(line)
        self._position = 0
        self._around = {}  # by the words, so the line is gone through once

    def at_end(self):
        return self._position == len(self._tokens)

    def expect_end(self):
        if not self.at_end():
            raise BadQuery()

    def take(self):
        if self.at_end():
            raise BadQuery()
        token = self._tokens[self._position]
        self._position += 1
        return token

    def accept(self, expected):
        """Consume the next token only if it is the expected one."""
        found = self._tokens[self._position:self._position + 1] == [expected]
        if found:
            self._position += 1
        return found

    def accept_parenthesis_around(self, words):
        """Consume a "(" only if one of these words stands inside it."""
        if words not in self._around:
            self._around[words] = _parentheses_around(self._tokens, words)
        found = self._position in self._around[words]
        if found:
            self._position += 1
        return found

    def accept_minus(self):
        """Consume a subtracting `-`, also one that is written onto a number."""
        if self.accept("-"):
            return True
        ahead = self._tokens[self._position:self._position + 1]
        found = bool(ahead) and ahead[0].startswith("-")
        if found:  # leave the number without its sign as the next token
            self._tokens[self._position] = ahead[0][1:]
        return found

    def expect(self, expected):
        if not self.accept(expected):
            raise BadQuery()

    def name(self):
        token = self.take()
        if not is_name(token):
            raise BadQuery()
        return token

    def whole_number(self):
        """Read a number that is written with digits only."""
        token = self.take()
        if not DIGITS.fullmatch(token):
            raise BadQuery()
        # By way of Decimal, which reads any number of digits.
        return int(Decimal(token))

    def comma_list(self, read_item):
        """Read one or more comma-separated items, each with `read_item()`."""
        items = [read_item()]
        while self.accept(","):
            items.append(read_item())
        return items

    def names(self):
        """Read one or more comma-separated names."""
        return self.comma_list(self.name)
