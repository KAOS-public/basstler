"""Puts operands and operators, as written, into postfix order.

This works with a list of waiting operators instead of recursion, so neither
the length of the input nor its depth of parentheses is limited.
"""

from dataclasses import dataclass

from errors import BadQuery


@dataclass(frozen=True)
class _Parenthesis:
    strength: int


# Waits for its `)`. It is weaker than all operators, so none moves past it.
OPEN = _Parenthesis(0)
_WEAKEST = 1


def parse_postfix(tokens, accept_opening, parse_operand, accept_operator):
    """Returns the operands and operators in postfix order.

    accept_opening consumes what may stand before an operand and returns OPEN
    or a prefix operator; accept_operator consumes an operator between two
    operands and returns it. Both return None if no such thing comes next. The
    strength of an operator is at least 1; a stronger one binds first.
    """
    steps = []
    waiting = []  # operators and `(` that are not yet among the steps
    while True:
        while (opening := accept_opening()) is not None:
            waiting.append(opening)
        steps.append(parse_operand())
        _close_parentheses(tokens, waiting, steps)
        operator = accept_operator()
        if operator is None:
            break
        # Equal strength goes from left to right, so equals are placed too.
        _place(waiting, steps, operator.strength)
        waiting.append(operator)
    _place(waiting, steps, _WEAKEST)
    if waiting:
        raise BadQuery()
    return steps


def _close_parentheses(tokens, waiting, steps):
    # A `)` without its `(` here belongs to whatever stands around.
    while OPEN in waiting and tokens.accept(")"):
        _place(waiting, steps, _WEAKEST)
        waiting.pop()


def _place(waiting, steps, strength):
    """Moves the waiting operators of at least this strength to the steps."""
    while waiting and waiting[-1].strength >= strength:
        steps.append(waiting.pop())
