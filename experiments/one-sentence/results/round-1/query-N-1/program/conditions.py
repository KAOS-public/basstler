"""Conditions: comparisons and tests for missing, with `not`, `and` and `or`.

A condition is kept as a list of steps that is run from the front, so that
neither reading nor working it out has a limit on length or depth. There is only
one outcome at a time: a test sets it, `not` turns it around, and between the two
sides of `and` and `or` a jump skips the right side if the left one decides."""

from collections.abc import Callable
from dataclasses import dataclass

from calculations import Calculation, take_calculation
from comparisons import COMPARISONS, false_if_missing, is_missing, is_not_missing
from precedence import Pending
from table import QueryError


@dataclass(frozen=True)
class Check:
    # `test` is given the keys of the `values` in one row.
    test: Callable
    values: tuple[Calculation, ...]

    def bind(self, table):
        keys = [value.bind(table) for value in self.values]
        return lambda row: self.test(*(key(row) for key in keys))


@dataclass(frozen=True)
class Jump:
    """Go on at step `target` if the outcome is `decides`."""

    decides: bool
    target: int


# The step for `not`.
NEGATE = object()


class Not:
    strength = 3

    def finish(self, steps):
        steps.append(NEGATE)


@dataclass(frozen=True)
class Junction:
    """`and` or `or`, whose jump stands between its two sides."""

    # The outcome of the left side that is already the outcome of the whole.
    decides: bool
    strength: int
    # Where the jump stands in the steps.
    place: int = 0

    def finish(self, steps):
        # Only now is it known where the right side ends.
        steps[self.place] = Jump(self.decides, len(steps))


# For each word, what its left side decides and how strongly it binds.
JUNCTIONS = {"and": (False, 2), "or": (True, 1)}


@dataclass(frozen=True)
class Condition:
    steps: tuple[Check | Jump | object, ...]

    def bind(self, table):
        # The tests stand in the order of the query, so names are checked in it.
        steps = [
            step.bind(table) if isinstance(step, Check) else step for step in self.steps
        ]
        return lambda row: _holds(steps, row)


def _holds(steps, row):
    outcome = False
    position = 0
    while position < len(steps):
        step = steps[position]
        position += 1
        if step is NEGATE:
            outcome = not outcome
        elif not isinstance(step, Jump):
            outcome = step(row)
        elif outcome == step.decides:
            position = step.target
    return outcome


def take_condition(tokens):
    """Consume a condition, as far as it goes."""
    pending = Pending()
    while True:
        _take_openings(tokens, pending)
        pending.steps.append(_take_check(tokens))
        pending.close_parentheses(tokens)
        if not _take_junction(tokens, pending):
            return Condition(pending.finish_all())


def _take_openings(tokens, pending):
    """Consume every `not` and every `(` around a condition that stands here."""
    while True:
        if tokens.accept("not"):
            pending.wait_for_right_side(Not())
        elif tokens.accept_condition_parenthesis():
            pending.open_parenthesis()
        else:
            return


def _take_junction(tokens, pending):
    """Consume `and` or `or` if one stands here, and tell whether it did."""
    for word, (decides, strength) in JUNCTIONS.items():
        if tokens.accept(word):
            pending.finish_operations(strength)
            place = len(pending.steps)
            pending.wait_for_right_side(Junction(decides, strength, place))
            # Holds the place of the jump until the right side has been read.
            pending.steps.append(None)
            return True
    return False


def _take_check(tokens):
    """Consume a comparison or a test with `is missing`."""
    value = take_calculation(tokens)
    if tokens.accept("is"):
        test = is_not_missing if tokens.accept("not") else is_missing
        tokens.expect("missing")
        return Check(test, (value,))
    compare = COMPARISONS.get(tokens.take())
    if compare is None:
        raise QueryError("bad query")
    return Check(false_if_missing(compare), (value, take_calculation(tokens)))
