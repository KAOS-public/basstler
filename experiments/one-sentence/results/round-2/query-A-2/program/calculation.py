"""Calculations: how they are parsed and worked out for the rows of a table.

A calculation is kept as a list of steps in the order they are worked out,
each operation after its two sides. Neither parsing nor working out recurses,
so a calculation may be as long and as deeply nested as it likes.
"""

import operator
from dataclasses import dataclass
from fractions import Fraction

from errors import BadQuery, NotANumber, UnknownValue
from lexer import is_name, is_value_name
from table import name_key
from values import (
    NUMBER,
    TEXT,
    cell_key,
    is_text,
    number_key,
    text_key,
    text_of,
    unquoted,
)

OPERATIONS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
}
JOINING = "&"
# Every sign that may stand between two values.
OPERATORS = (JOINING, *OPERATIONS)
# An open parenthesis is the weakest, so no operation reaches past it.
STRENGTHS = {"(": 0, JOINING: 1, "+": 2, "-": 2, "*": 3, "/": 3}
WEAKEST_OPERATION = 1
# What each function makes of the text it is given.
FUNCTIONS = {
    "upper": lambda text: text_key(text.upper()),
    "lower": lambda text: text_key(text.lower()),
    "length": lambda text: number_key(Fraction(len(text))),
}


def check_number(key):
    """Returns the key of a number or a missing value; a text is an error."""
    if is_text(key):
        raise NotANumber(key[1])
    return key


class Operand:
    """A step that puts the key of a value on the stack."""

    def action(self, table):
        key = self.key_reader(table)
        return lambda stack, row: stack.append(key(row))


@dataclass
class Column(Operand):
    name: str

    def key_reader(self, table):
        """Returns a function giving this value's key for a row of the table."""
        index = table.column_index(self.name)
        return lambda row: cell_key(row[index])


@dataclass
class Constant(Operand):
    key: tuple | None

    def key_reader(self, table):
        return lambda row: self.key


@dataclass
class Given(Operand):
    """A value given at the start, written `$<name>` in the query."""

    name: str
    values: dict

    def key_reader(self, table):
        """An unknown name is an error here, as it is for a column."""
        if name_key(self.name) not in self.values:
            raise UnknownValue(self.name)
        key = self.values[name_key(self.name)]
        return lambda row: key


class TwoSided:
    """A step that replaces the two keys on top of the stack by the result."""

    def action(self, table):
        def act(stack, row):
            right = stack.pop()
            stack.append(self._result(stack.pop(), right))

        return act


class Joining(TwoSided):
    """A step that puts two values together as one text."""

    def _result(self, left, right):
        """Returns None, for a missing value, if either side is missing."""
        if left is None or right is None:
            return None
        return text_key(text_of(left) + text_of(right))


@dataclass
class Operation(TwoSided):
    """A step that calculates with two numbers."""

    sign: str

    def _result(self, left, right):
        """Returns None, for a missing value, if either side is missing or
        the division is by zero. A text on either side is an error first.
        """
        for key in (left, right):
            check_number(key)
        if left is None or right is None or self._divides_by_zero(right):
            return None
        return number_key(OPERATIONS[self.sign](left[1], right[1]))

    def _divides_by_zero(self, right):
        return self.sign == "/" and right[1] == 0


@dataclass
class Function:
    """A step that replaces the key on top of the stack by a function of it."""

    name: str

    def action(self, table):
        def act(stack, row):
            stack.append(self._result(stack.pop()))

        return act

    def _result(self, key):
        """Returns None, for a missing value, if the value is missing."""
        return None if key is None else FUNCTIONS[self.name](text_of(key))


@dataclass
class Calculation:
    steps: list

    def key_reader(self, table):
        """Returns a function giving the result's key for a row of the table.

        All columns are looked up here, before any row is worked out.
        """
        actions = [step.action(table) for step in self.steps]

        def work_out(row):
            stack = []
            for act in actions:
                act(stack, row)
            return stack.pop()

        return work_out


def parse_value(tokens):
    token = tokens.take()
    if is_name(token):
        return Column(token)
    if is_value_name(token):
        return Given(token[1:], tokens.values)
    if NUMBER.fullmatch(token):
        return Constant(number_key(token))
    if TEXT.fullmatch(token):
        return Constant(text_key(unquoted(token)))
    raise BadQuery()


def move_operations(pending, steps, strength):
    """Moves the last pending operations at least this strong to the steps."""
    while pending and STRENGTHS[pending[-1]] >= strength:
        sign = pending.pop()
        steps.append(Joining() if sign == JOINING else Operation(sign))


def open_parentheses(tokens, pending):
    """Takes every `(` before a value, with the name of its function if any.

    A function's name stays pending right below its parenthesis. Without a
    `(` behind it, the same word is the name of a column.
    """
    while True:
        if tokens.peek() in FUNCTIONS and tokens.peek(1) == "(":
            pending.append(tokens.take())
        if not tokens.accept("("):
            return
        pending.append("(")


def close_parentheses(tokens, pending, steps):
    """Closes parentheses; a `)` with none open is left for the caller."""
    while "(" in pending and tokens.accept(")"):
        move_operations(pending, steps, WEAKEST_OPERATION)
        pending.pop()
        if pending and pending[-1] in FUNCTIONS:
            steps.append(Function(pending.pop()))


def parse_open_calculation(tokens, opened):
    """Parses a calculation that follows `opened` opening parentheses.

    Returns it and how many of these it has not closed: those hold more than
    the calculation. A parenthesis opened later must be closed within it.
    """
    steps = []
    pending = ["("] * opened  # and operations waiting for what follows them
    while True:
        open_parentheses(tokens, pending)
        steps.append(parse_value(tokens))
        close_parentheses(tokens, pending, steps)
        sign = tokens.accept_operator(OPERATORS)
        if sign is None:
            break
        move_operations(pending, steps, STRENGTHS[sign])
        pending.append(sign)
    move_operations(pending, steps, WEAKEST_OPERATION)
    still_open = len(pending)
    # Only the parentheses from before the calculation may be left.
    if still_open > opened or pending != ["("] * still_open:
        raise BadQuery()
    return Calculation(steps), still_open


def parse_calculation(tokens):
    calculation, _ = parse_open_calculation(tokens, 0)
    return calculation
