"""The conditions of `where`: tests combined with `not`, `and` and `or`.

A test is a comparison or `is missing`. `predicate(table)` of a test or a
condition returns a function telling whether it is true for a row.

A condition is kept as steps that are worked through from the first one, each
changing or using the latest outcome: a test sets it, NEGATION turns it around,
and a Jump skips the right side of `and` or `or` if the outcome is decided.
"""
import operator
from collections.abc import Callable
from dataclasses import dataclass

from calculations import Calculation, parse_calculation
from errors import BadQuery
from nesting import OperatorStack
from values import MISSING

COMPARISONS = {
    "=": operator.eq, "!=": operator.ne,
    "<": operator.lt, "<=": operator.le,
    ">": operator.gt, ">=": operator.ge,
}
# What every condition holds and no calculation does: a "(" with one of these
# inside belongs to a condition, any other to a calculation.
CONDITION_SIGNS = frozenset({*COMPARISONS, "is"})


@dataclass
class Comparison:
    left: Calculation
    compare: Callable
    right: Calculation

    def predicate(self, table):
        # Left before right, so the leftmost unknown column is reported.
        left = self.left.reader(table)
        right = self.right.reader(table)
        return lambda row: self._holds(left(row), right(row))

    def _holds(self, left, right):
        if left is MISSING or right is MISSING:
            return False
        return self.compare(left, right)


@dataclass
class MissingTest:
    operand: Calculation
    negated: bool

    def predicate(self, table):
        read = self.operand.reader(table)
        return lambda row: (read(row) is MISSING) != self.negated


class Negation:
    strength = 3

    def finish(self, steps):
        steps.append(self)


NEGATION = Negation()


@dataclass
class Jump:
    """Stands between the two sides of `and` or `or`."""
    decided_by: bool  # the outcome of the left side that skips the right one
    strength: int
    target: int = 0  # the step behind the right side

    def finish(self, steps):
        self.target = len(steps)


@dataclass
class Condition:
    steps: list[Comparison | MissingTest | Negation | Jump]

    def predicate(self, table):
        # Columns are looked up here, from left to right.
        steps = [step.predicate(table)
                 if isinstance(step, (Comparison, MissingTest)) else step
                 for step in self.steps]
        return lambda row: _work_through(steps, row)


def _work_through(steps, row):
    outcome = False
    position = 0
    while position < len(steps):
        step = steps[position]
        position += 1
        if isinstance(step, Jump):
            if outcome == step.decided_by:
                position = step.target
        elif step is NEGATION:
            outcome = not outcome
        else:
            outcome = step(row)
    return outcome


def parse_condition(tokens):
    """Read the longest condition that starts at the next token."""
    steps = []
    stack = OperatorStack(steps)
    while True:
        _read_openings(tokens, stack)
        steps.append(_parse_test(tokens))
        stack.close(tokens)
        jump = _accept_jump(tokens)
        if jump is None:
            break
        stack.finish_from(jump.strength)
        steps.append(jump)
        stack.wait(jump)
    stack.finish_all()
    return Condition(steps)


def _read_openings(tokens, stack):
    """Read every `not` and "(" that stands before the next test."""
    while True:
        if tokens.accept("not"):
            stack.wait(NEGATION)
        elif tokens.accept_parenthesis_around(CONDITION_SIGNS):
            stack.open()
        else:
            return


def _accept_jump(tokens):
    if tokens.accept("and"):
        return Jump(decided_by=False, strength=2)
    if tokens.accept("or"):
        return Jump(decided_by=True, strength=1)
    return None


def _parse_test(tokens):
    left = parse_calculation(tokens)
    if tokens.accept("is"):
        negated = tokens.accept("not")
        tokens.expect("missing")
        return MissingTest(left, negated)
    compare = COMPARISONS.get(tokens.take())
    if compare is None:
        raise BadQuery()
    return Comparison(left, compare, parse_calculation(tokens))
