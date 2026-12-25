"""Calculations: values combined with `&`, `+`, `-`, `*`, `/`, parentheses
and the functions on texts, `upper`, `lower` and `length`.

A calculation is kept in postfix order, each operation behind its two sides and
each function behind its argument.
Reading and working it out this way needs no recursion, so there is no limit to
its length or to the depth of its parentheses (see nesting.py).
"""
import operator
from collections.abc import Callable
from dataclasses import dataclass

from errors import QueryError
from nesting import OperatorStack
from parameters import Parameter
from tokens import PARAMETER
from values import (MISSING, NUMBER_KIND, Column, Constant, parse_operand,
                    shown_value, text_value, whole_number_value)


@dataclass(frozen=True)
class Operation:
    work_out: Callable  # of two values, neither of them missing
    strength: int  # the stronger operation is worked out first

    def finish(self, steps):
        steps.append(self)

    def work_on(self, results):
        """Replace the two latest results by the outcome for them."""
        right, left = results.pop(), results.pop()
        missing = left is MISSING or right is MISSING
        results.append(MISSING if missing else self.work_out(left, right))


@dataclass(frozen=True)
class TextFunction:
    work_out: Callable  # of the text of a value that is not missing
    strength: int = 4  # stronger than any operation: it goes with its ")"

    def finish(self, steps):
        steps.append(self)

    def work_on(self, results):
        """Replace the latest result by the outcome for it."""
        value = results.pop()
        # A number is used as the text that a result shows for it.
        results.append(MISSING if value is MISSING
                       else self.work_out(shown_value(value)))


def number_in(value):
    kind, content = value
    if kind != NUMBER_KIND:
        raise QueryError(f"not a number: {content}")
    return content


def _on_numbers(work_out):
    """Make `work_out` of two numbers work on two values."""
    return lambda left, right: (
        NUMBER_KIND, work_out(number_in(left), number_in(right)))


def _divide(left, right):
    # Both sides are checked for texts before the divisor is looked at.
    dividend, divisor = number_in(left), number_in(right)
    return MISSING if divisor == 0 else (NUMBER_KIND, dividend / divisor)


def _put_together(left, right):
    return text_value(shown_value(left) + shown_value(right))


JOIN_TEXTS = Operation(_put_together, 1)
ADD = Operation(_on_numbers(operator.add), 2)
SUBTRACT = Operation(_on_numbers(operator.sub), 2)
MULTIPLY = Operation(_on_numbers(operator.mul), 3)
DIVIDE = Operation(_divide, 3)
# `-` is not listed: it may be written onto a number, see Tokens.accept_minus.
OPERATION_SIGNS = {"&": JOIN_TEXTS, "+": ADD, "*": MULTIPLY, "/": DIVIDE}
TEXT_FUNCTIONS = {
    "upper": TextFunction(lambda text: text_value(text.upper())),
    "lower": TextFunction(lambda text: text_value(text.lower())),
    "length": TextFunction(lambda text: whole_number_value(len(text))),
}
# The steps that are no operands: they work on the results of earlier steps.
WORKERS = (Operation, TextFunction)


@dataclass
class Calculation:
    # In postfix order.
    steps: list[Column | Constant | Parameter | Operation | TextFunction]

    def reader(self, table):
        """Return a function giving this calculation's value in a row."""
        # Columns are looked up here, from left to right.
        steps = [step if isinstance(step, WORKERS) else step.reader(table)
                 for step in self.steps]
        return lambda row: _work_out(steps, row)


def _work_out(steps, row):
    results = []
    for step in steps:
        if isinstance(step, WORKERS):
            step.work_on(results)
        else:
            results.append(step(row))
    return results.pop()


def parse_calculation(tokens):
    """Read the longest calculation that starts at the next token."""
    steps = []
    stack = OperatorStack(steps)
    while True:
        _read_openings(tokens, stack)
        steps.append(_read_operand(tokens))
        stack.close(tokens)
        operation = _accept_operation(tokens)
        if operation is None:
            break
        stack.finish_from(operation.strength)
        stack.wait(operation)
    stack.finish_all()
    return Calculation(steps)


def _read_operand(tokens):
    token = tokens.take()
    if PARAMETER.fullmatch(token):
        return Parameter(token.removeprefix("$"), tokens.given)
    return parse_operand(token)


def _read_openings(tokens, stack):
    """Read every "(" and function that stands before the next operand."""
    while True:
        function = _accept_one_of(tokens, TEXT_FUNCTIONS)
        if function is not None:
            tokens.expect("(")
            stack.wait(function)
        elif not tokens.accept("("):
            return
        stack.open()


def _accept_operation(tokens):
    if tokens.accept_minus():
        return SUBTRACT
    return _accept_one_of(tokens, OPERATION_SIGNS)


def _accept_one_of(tokens, meanings):
    """Consume a word or sign listed in `meanings` and return what it means."""
    for written, meaning in meanings.items():
        if tokens.accept(written):
            return meaning
    return None
