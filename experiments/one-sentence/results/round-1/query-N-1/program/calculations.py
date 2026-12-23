"""Calculations: values combined with `+`, `-`, `*`, `/`, `&`, functions of
texts and parentheses.

A calculation is kept in postfix order, every operation and function behind its
operands, so that neither reading nor working it out has a limit on length or
depth.
"""

import operator
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar

from precedence import Pending
from values import (
    NUMBER,
    Column,
    Constant,
    UnknownValue,
    number_key,
    number_of,
    show_cell,
    text_key,
)


@dataclass(frozen=True)
class Function:
    """What works out one key from the keys of its operands."""

    # Is given the keys of the operands, none of them missing.
    compute: Callable
    operands: ClassVar[int] = 1

    def finish(self, steps):
        steps.append(self)

    def apply(self, *keys):
        return None if None in keys else self.compute(*keys)


@dataclass(frozen=True)
class Operation(Function):
    """A function of two operands that is written as a sign between them."""

    # The operation with the greater strength binds first.
    strength: int
    operands: ClassVar[int] = 2


def _on_numbers(compute):
    """Make a computation with two numbers one with two keys."""

    def on_keys(left, right):
        # The arguments are read in this order, so the left text is reported.
        numbers = number_of(left), number_of(right)
        try:
            return (NUMBER, compute(*numbers))
        except ZeroDivisionError:
            # Dividing by zero has no outcome: the value is missing.
            return None

    return on_keys


# A function of texts takes a number as the text that a result shows for it,
# which is what `show_cell` gives for every key.


def _concatenate(left, right):
    return text_key(show_cell(left) + show_cell(right))


def _upper(key):
    return text_key(show_cell(key).upper())


def _lower(key):
    return text_key(show_cell(key).lower())


def _length(key):
    return number_key(str(len(show_cell(key))))


# What each sign of a calculation means.
OPERATIONS = {
    "&": Operation(_concatenate, 1),
    "+": Operation(_on_numbers(operator.add), 2),
    "-": Operation(_on_numbers(operator.sub), 2),
    "*": Operation(_on_numbers(operator.mul), 3),
    "/": Operation(_on_numbers(operator.truediv), 3),
}

# The functions of a calculation, by their words.
TEXT_FUNCTIONS = {
    "upper": Function(_upper),
    "lower": Function(_lower),
    "length": Function(_length),
}


@dataclass(frozen=True)
class Calculation:
    # Values, operations and functions in postfix order.
    steps: tuple[Column | Constant | UnknownValue | Function, ...]

    def bind(self, table):
        # The values stand in the order of the query, so names are checked in it.
        steps = [
            step if isinstance(step, Function) else step.bind(table)
            for step in self.steps
        ]
        return lambda row: _work_out(steps, row)


def _work_out(steps, row):
    results = []
    for step in steps:
        if isinstance(step, Function):
            first = len(results) - step.operands
            results[first:] = [step.apply(*results[first:])]
        else:
            results.append(step(row))
    return results[0]


def take_calculation(tokens):
    """Consume a calculation, as far as it goes."""
    pending = Pending()
    while True:
        _take_openings(tokens, pending)
        pending.steps.append(tokens.take_value())
        pending.close_parentheses(tokens)
        sign = tokens.accept_after_value(OPERATIONS)
        if sign is None:
            return Calculation(pending.finish_all())
        operation = OPERATIONS[sign]
        pending.finish_operations(operation.strength)
        pending.wait_for_right_side(operation)


def _take_openings(tokens, pending):
    """Consume every `(` and every function with its `(` that stands here."""
    while True:
        function = _accept_function(tokens)
        if function is not None:
            tokens.expect("(")
        elif not tokens.accept("("):
            return
        pending.open_parenthesis(function)


def _accept_function(tokens):
    """Consume and return the function named here, if one is."""
    for word, function in TEXT_FUNCTIONS.items():
        if tokens.accept(word):
            return function
    return None
