"""The words and signs of the language, and how to read them from a line."""

import re
from decimal import Decimal

from table import Name, QueryError
from values import (
    NUMBER_PATTERN,
    QUOTED_PATTERN,
    Column,
    Constant,
    UnknownValue,
    is_number,
    number_key,
    text_key,
    unquote,
)

# Words of the language, which are therefore never names.
RESERVED_WORDS = frozenset(
    {
        "table",
        "end",
        "from",
        "select",
        "where",
        "is",
        "not",
        "and",
        "or",
        "missing",
        "sort",
        "desc",
        "rename",
        "as",
        "let",
        "group",
        "pivot",
        "count",
        "sum",
        "average",
        "min",
        "max",
        "join",
        "on",
        "append",
        "first",
        "last",
        "by",
        "save",
        "upper",
        "lower",
        "length",
    }
)

# What stands in every condition and in no calculation.
_CONDITION_MARKS = frozenset({"=", "!=", "<", "<=", ">", ">=", "is"})

_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_COUNT = re.compile(r"[0-9]+")
# A quoted text, a number, a `$` name, a word, a sign of two characters or any other
# character.
_TOKEN = re.compile(rf"{QUOTED_PATTERN}|{NUMBER_PATTERN}|\$\w+|\w+|[!<>]=|\S")


def has_name_form(text):
    """Tell whether the text is formed like a name, also if it is a word."""
    return bool(_NAME.fullmatch(text))


def is_name(text):
    return has_name_form(text) and text not in RESERVED_WORDS


def _condition_parentheses(tokens):
    """Return where each `(` stands that has a condition up to its `)`.

    A place is counted from the end, so that it stays right when a token before
    it is split in two.
    """
    found = set()
    # Each open `(` with its place, and whether a mark stands inside it.
    opened = []
    for index, token in enumerate(tokens):
        if token == "(":
            opened.append([len(tokens) - index, False])
        elif token in _CONDITION_MARKS and opened:
            opened[-1][1] = True
        elif token == ")" and opened:
            place, marked = opened.pop()
            if marked:
                found.add(place)
                # What stands inside also stands inside the one around it.
                if opened:
                    opened[-1][1] = True
    return found


class Tokens:
    """The words and signs of one line, consumed from left to right."""

    def __init__(self, line, values):
        # The keys of the values that `$` names stand for.
        self._values = values
        self._tokens = _TOKEN.findall(line)
        self._position = 0
        self._condition_parentheses = _condition_parentheses(self._tokens)

    def at_end(self):
        return self._position == len(self._tokens)

    def accept(self, expected):
        """Consume the next token if it is the expected one."""
        found = not self.at_end() and self._tokens[self._position] == expected
        if found:
            self._position += 1
        return found

    def accept_condition_parenthesis(self):
        """Consume the next token if it is a `(` around a condition.

        A `(` that is never closed is not taken for one.
        """
        place = len(self._tokens) - self._position
        return place in self._condition_parentheses and self.accept("(")

    def expect(self, expected):
        if not self.accept(expected):
            raise QueryError("bad query")

    def take(self):
        if self.at_end():
            raise QueryError("bad query")
        self._position += 1
        return self._tokens[self._position - 1]

    def accept_after_value(self, signs):
        """Consume and return the next token if it is one of the signs.

        To be used only behind a value or `)`, where a `-` always subtracts,
        also the one that looks like the sign of a number.
        """
        self._split_off_minus()
        if self.at_end() or self._tokens[self._position] not in signs:
            return None
        return self.take()

    def _split_off_minus(self):
        """Make two tokens of a next one such as `-2`."""
        if self.at_end():
            return
        token = self._tokens[self._position]
        if token.startswith("-") and is_number(token):
            self._tokens[self._position : self._position + 1] = ["-", token[1:]]

    def take_list(self, take_item):
        """Consume one or more items with commas between them."""
        items = [take_item()]
        while self.accept(","):
            items.append(take_item())
        return items

    def take_name(self):
        token = self.take()
        if not is_name(token):
            raise QueryError("bad query")
        return Name(token)

    def take_count(self):
        """Consume a number of things, written with digits only."""
        token = self.take()
        if not _COUNT.fullmatch(token):
            raise QueryError("bad query")
        # `int` refuses a very long text, but not a very long Decimal.
        return int(Decimal(token))

    def take_value(self):
        """Consume a column name, a `$` name, a number or a quoted text."""
        if self.at_end():
            raise QueryError("bad query")
        token = self._tokens[self._position]
        if is_number(token):
            return Constant(number_key(self.take()))
        # A double quote on its own is a text that is never closed.
        if token.startswith('"') and len(token) > 1:
            return Constant(text_key(unquote(self.take())))
        if token.startswith("$"):
            return self._take_named_value()
        return Column(self.take_name())

    def _take_named_value(self):
        """Consume `$<name>` and return the value it stands for."""
        name = self.take()[1:]
        if not has_name_form(name):
            raise QueryError("bad query")
        name = Name(name)
        # An unset name is only reported when the stage binds its names.
        if name not in self._values:
            return UnknownValue(name)
        return Constant(self._values[name])
