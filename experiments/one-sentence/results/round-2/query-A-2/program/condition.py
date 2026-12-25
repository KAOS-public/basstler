"""Conditions: how they are parsed and tried on the rows of a table.

A condition is kept as a list of steps in the order they are worked out. Every
step sees the truth left by the steps before it and may change it, or skip
some of the steps behind it: that is how `and` and `or` leave out their right
side. As with calculations, nothing here recurses.
"""

import operator
from dataclasses import dataclass
from typing import Callable

from calculation import (
    OPERATORS,
    Calculation,
    parse_calculation,
    parse_open_calculation,
)
from errors import BadQuery

SIGNS = {
    "=": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}
# An open parenthesis is the weakest, so nothing reaches past it.
STRENGTHS = {"(": 0, "or": 1, "and": 2, "not": 3}
WEAKEST_OPERATION = 1
# For `and` and `or`: the truth of the left side that already decides.
DECIDING = {"and": False, "or": True}


class Test:
    """A step that finds out a truth from the row alone."""

    def action(self, table):
        holds = self.row_test(table)
        return lambda row, truth: (holds(row), 0)


@dataclass
class Comparison(Test):
    left: Calculation
    compare: Callable
    right: Calculation

    def row_test(self, table):
        left = self.left.key_reader(table)
        right = self.right.key_reader(table)
        return lambda row: self._holds(left(row), right(row))

    def _holds(self, left, right):
        """No comparison holds for a missing value, not even `!=`."""
        if left is None or right is None:
            return False
        return self.compare(left, right)


@dataclass
class MissingTest(Test):
    value: Calculation
    wants_missing: bool

    def row_test(self, table):
        key = self.value.key_reader(table)
        return lambda row: (key(row) is None) == self.wants_missing


class Not:
    """A step that turns the truth into the other one."""

    def action(self, table):
        return lambda row, truth: (not truth, 0)


@dataclass
class Skip:
    """A step between the sides of `and` or `or` that may skip the right one."""

    deciding: bool
    start: int  # where this step stands
    length: int = 0  # of the right side, known once that is parsed

    def action(self, table):
        def act(row, truth):
            return truth, self.length if truth == self.deciding else 0

        return act


@dataclass
class Condition:
    steps: list

    def row_test(self, table):
        """Returns a function telling whether the condition holds for a row.

        All columns are looked up here, before any row is tried.
        """
        actions = [step.action(table) for step in self.steps]

        def holds(row):
            truth = False
            position = 0
            while position < len(actions):
                truth, skipped = actions[position](row, truth)
                position += 1 + skipped
            return truth

        return holds


def parse_sign(tokens):
    compare = SIGNS.get(tokens.take())
    if compare is None:
        raise BadQuery()
    return compare


def parse_missing_test(value, tokens):
    """Parses what follows `<calculation> is`."""
    negated = tokens.accept("not")
    tokens.expect("missing")
    return MissingTest(value, wants_missing=not negated)


def parse_test(tokens, opened):
    """Parses a comparison or a test with `is`.

    It follows `opened` opening parentheses, which may belong to its first
    calculation or to conditions. Returns the test and how many of them the
    calculation has left open.
    """
    value, still_open = parse_open_calculation(tokens, opened)
    if tokens.accept("is"):
        return parse_missing_test(value, tokens), still_open
    compare = parse_sign(tokens)
    return Comparison(value, compare, parse_calculation(tokens)), still_open


def at_negation(tokens):
    """Tells whether `not` comes next as a word of the condition.

    It is the name of a column instead if what follows continues a value.
    """
    if tokens.peek() != "not":
        return False
    following = tokens.peek(1)
    if following == "is":
        return tokens.peek(2) not in ("missing", "not")
    return following != ")" and following not in (*SIGNS, *OPERATORS)


def open_conditions(tokens, pending):
    """Takes every `(` and `not` that stands before a test."""
    while True:
        if tokens.accept("("):
            pending.append("(")
        elif at_negation(tokens):
            pending.append(tokens.take())
        else:
            return


def take_parentheses(pending):
    """Removes the last pending parentheses and returns how many there were."""
    count = 0
    while pending and pending[-1] == "(":
        pending.pop()
        count += 1
    return count


def move_operations(pending, steps, strength):
    """Completes the last pending operations that are at least this strong.

    Pending are "(", "not" and the Skip of each `and` or `or`.
    """
    while pending:
        last = pending[-1]
        if isinstance(last, Skip):
            word = "or" if last.deciding else "and"
        else:
            word = last
        if STRENGTHS[word] < strength:
            return
        pending.pop()
        if word == "not":
            steps.append(Not())
        else:
            last.length = len(steps) - last.start - 1


def close_parentheses(tokens, pending, steps):
    while tokens.accept(")"):
        move_operations(pending, steps, WEAKEST_OPERATION)
        if not pending:
            raise BadQuery()
        pending.pop()


def accept_connective(tokens):
    """Takes `and` or `or` if one comes next, else gives None."""
    return next((word for word in DECIDING if tokens.accept(word)), None)


def parse_condition(tokens):
    steps = []
    pending = []  # what is still waiting for what follows it
    while True:
        open_conditions(tokens, pending)
        test, still_open = parse_test(tokens, take_parentheses(pending))
        pending.extend(["("] * still_open)
        steps.append(test)
        close_parentheses(tokens, pending, steps)
        word = accept_connective(tokens)
        if word is None:
            break
        move_operations(pending, steps, STRENGTHS[word])
        skip = Skip(DECIDING[word], start=len(steps))
        steps.append(skip)
        pending.append(skip)
    move_operations(pending, steps, WEAKEST_OPERATION)
    if pending:
        raise BadQuery()
    return Condition(steps)
