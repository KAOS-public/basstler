"""Calculations: values combined with `+`, `-`, `*`, `/`, `&` and parentheses,
and the functions `upper`, `lower` and `length`.

A calculation is kept in postfix order and worked out with a stack, so neither
its length nor its depth of parentheses is limited by recursion.
"""

import operator
from collections.abc import Callable
from dataclasses import dataclass

from postfix import OPEN, parse_postfix
from texts import joined, length, lowercased, uppercased
from values import MISSING, number_key, number_of


@dataclass(frozen=True)
class Operation:
    """An operator or a function."""

    strength: int
    operand_count: int
    result: Callable  # makes a key of the keys of the operands


def _arithmetic(compute):
    """Returns a function that computes with the numbers of two keys."""

    def result(left, right):
        # The left side is looked at first, so its text is the one reported.
        first = number_of(left)
        second = number_of(right)
        if first is MISSING or second is MISSING:
            return MISSING
        # There is no quotient by zero, so its value is missing.
        if compute is operator.truediv and second == 0:
            return MISSING
        return number_key(compute(first, second))

    return result


_OPERATORS = {
    "&": Operation(1, 2, joined),
    "+": Operation(2, 2, _arithmetic(operator.add)),
    "-": Operation(2, 2, _arithmetic(operator.sub)),
    "*": Operation(3, 2, _arithmetic(operator.mul)),
    "/": Operation(3, 2, _arithmetic(operator.truediv)),
}
OPERATION_SIGNS = frozenset(_OPERATORS)
# A function binds stronger than all operators: it takes just its parentheses.
_FUNCTIONS = {
    "upper": Operation(4, 1, uppercased),
    "lower": Operation(4, 1, lowercased),
    "length": Operation(4, 1, length),
}


@dataclass(frozen=True)
class Calculation:
    steps: list  # values and operations in postfix order

    def reader(self, table):
        """Returns a function from a row of the table to the key."""
        # Columns are looked up from left to right, as they are written.
        actions = [_action(step, table) for step in self.steps]

        def read(row):
            stack = []
            for act in actions:
                act(row, stack)
            return stack.pop()

        return read


def _action(step, table):
    """Returns a function that does one step for a row on the stack."""
    if isinstance(step, Operation):

        def operate(row, stack):
            first = len(stack) - step.operand_count
            stack[first:] = [step.result(*stack[first:])]

        return operate
    read = step.reader(table)
    return lambda row, stack: stack.append(read(row))


def parse_calculation(tokens):
    steps = parse_postfix(
        tokens,
        lambda: _accept_opening(tokens),
        tokens.value,
        lambda: tokens.accept_after_value(_OPERATORS),
    )
    return Calculation(steps)


def _accept_opening(tokens):
    """Consumes a `(` or the name of a function that stands before its `(`."""
    ahead = tokens.upcoming(2)
    # Without a `(` behind it, the name of a function is that of a column.
    if ahead[1:] == ["("] and ahead[0] in _FUNCTIONS:
        return tokens.one_of(_FUNCTIONS)
    return OPEN if tokens.accept("(") else None
