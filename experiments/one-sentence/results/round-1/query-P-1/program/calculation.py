"""Calculations: parsing them and working them out row by row.

A calculation is kept in postfix order: every sign stands behind its two sides,
and the name of a function stands behind the value that it takes. So it can be
worked out without recursion, however long or deeply nested it is, and left
sides are always worked out before right sides.
"""

import operator
from dataclasses import dataclass
from functools import partial

from errors import BadQuery
from quoting import unquoted
from tables import name_key
from tokens import as_name
from values import (
    MISSING,
    Column,
    Constant,
    UnsetValue,
    cell_key,
    is_number,
    number_key,
    require_number,
    shown_key,
    text_key,
)

ARITHMETIC = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
}
# What each function makes of the text it is given, which is never empty.
TEXT_FUNCTIONS = {
    "upper": lambda text: text_key(text.upper()),
    "lower": lambda text: text_key(text.lower()),
    "length": lambda text: number_key(len(text)),
}
# How strongly a waiting sign binds. What opens a group, `(` or the name of a
# function with its `(`, holds back everything before it.
STRENGTHS = {
    "(": 0,
    **dict.fromkeys(TEXT_FUNCTIONS, 0),
    "&": 1,
    "+": 2,
    "-": 2,
    "*": 3,
    "/": 3,
}
# The strength of the signs that bind the least.
WEAKEST = STRENGTHS["&"]
ZERO = number_key(0)


def calculate(sign, left, right):
    """Returns the key of `<left> <sign> <right>` for a sign of arithmetic.

    A missing side and a division by zero give a missing value.
    """
    for key in (left, right):
        require_number(key)
    divides_by_zero = sign == "/" and right == ZERO
    if left is MISSING or right is MISSING or divides_by_zero:
        return MISSING
    return number_key(ARITHMETIC[sign](left[1], right[1]))


def join_texts(left, right):
    """Returns the key of `<left> & <right>`; numbers count as shown."""
    if left is MISSING or right is MISSING:
        return MISSING
    return text_key(shown_key(left) + shown_key(right))


# Every sign with what makes one key out of the keys of its two sides.
OPERATIONS = {
    "&": join_texts,
    **{sign: partial(calculate, sign) for sign in ARITHMETIC},
}


def apply_function(name, key):
    """Returns the key of `<name>(<value>)`; numbers count as shown."""
    if key is MISSING:
        return MISSING
    return TEXT_FUNCTIONS[name](shown_key(key))


def work_out(step, keys):
    """Replaces the keys that a sign or function takes by the one it makes."""
    if step in TEXT_FUNCTIONS:
        keys.append(apply_function(step, keys.pop()))
    else:
        right = keys.pop()
        keys.append(OPERATIONS[step](keys.pop(), right))


@dataclass(frozen=True)
class Calculation:
    steps: list  # values, signs and names of functions in postfix order

    def reader(self, table):
        """Returns a function that gives the key of this value in a row."""
        # Made in the order of the query, so the first unknown name is found.
        steps = [
            step if isinstance(step, str) else step.reader(table)
            for step in self.steps
        ]

        def read(row):
            keys = []
            for step in steps:
                if isinstance(step, str):
                    work_out(step, keys)
                else:
                    keys.append(step(row))
            return keys.pop()

        return read


def given_value(name, settings):
    """Returns what `$<name>` stands for."""
    key = name_key(name)
    return Constant(settings[key]) if key in settings else UnsetValue(name)


def parse_value(tokens):
    token = tokens.take()
    # A quote without a partner is a token of its own and no value.
    if len(token) > 1 and token.startswith('"'):
        return Constant(text_key(unquoted(token)))
    if is_number(token):
        return Constant(cell_key(token))
    # A `$` without a name behind it is a token of its own and no value.
    if len(token) > 1 and token.startswith("$"):
        return given_value(token[1:], tokens.settings)
    return Column(as_name(token))


def move_signs(waiting, steps, strength):
    """Moves the waiting signs that bind at least this strongly to the steps."""
    while waiting and STRENGTHS[waiting[-1]] >= strength:
        steps.append(waiting.pop())


def accept_opening(tokens):
    """Takes a `(` or `<function>(` if one comes next; returns what it was.

    The names of the functions are not reserved: without a `(` behind it, each
    of them is the name of a column.
    """
    word = tokens.peek()
    if word in TEXT_FUNCTIONS and tokens.peek(1) == "(":
        tokens.take()
        tokens.take()
        return word
    return "(" if tokens.accept("(") else None


def close_group(waiting, steps):
    """Completes the innermost group, whose `)` has been taken."""
    move_signs(waiting, steps, WEAKEST)
    opening = waiting.pop()
    if opening != "(":
        steps.append(opening)


def parse_calculation(tokens):
    steps = []
    waiting = []  # signs and openings whose right side is not complete yet
    open_count = 0
    while True:
        while opening := accept_opening(tokens):
            waiting.append(opening)
            open_count += 1
        steps.append(parse_value(tokens))
        while open_count and tokens.accept(")"):
            close_group(waiting, steps)
            open_count -= 1
        sign = tokens.accept_operator(OPERATIONS)
        if sign is None:
            break
        move_signs(waiting, steps, STRENGTHS[sign])
        waiting.append(sign)
    if open_count:
        raise BadQuery()
    move_signs(waiting, steps, WEAKEST)
    return Calculation(steps)
