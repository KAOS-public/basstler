"""Conditions: tests of values, combined with `not`, `and`, `or` and parentheses.

A condition is kept as its tests in the order in which they are written, each
with the place to go on if it holds and if it does not. That leaves out the
tests that cannot change the outcome, and needs no recursion.
"""

from collections.abc import Callable
from dataclasses import dataclass
from operator import eq, ge, gt, le, lt, ne

from calculation import OPERATION_SIGNS, Calculation, parse_calculation
from postfix import OPEN, parse_postfix
from values import MISSING

_COMPARISONS = {
    "=": eq,
    "!=": ne,
    "<": lt,
    "<=": le,
    ">": gt,
    ">=": ge,
}
# The signs that may follow a value.
_SIGNS = frozenset(_COMPARISONS) | OPERATION_SIGNS
# Where to go on if there are no more tests; other places are indexes of tests.
_PASSES = -1
_FAILS = -2


@dataclass(frozen=True)
class Comparison:
    left: Calculation
    compare: Callable
    right: Calculation

    def predicate(self, table):
        """Returns a function that tells whether a row of the table passes."""
        left = self.left.reader(table)
        right = self.right.reader(table)
        return lambda row: self._holds(left(row), right(row))

    def _holds(self, left, right):
        # No comparison holds for a missing value, not even `!=`.
        if left is MISSING or right is MISSING:
            return False
        return self.compare(left, right)


@dataclass(frozen=True)
class MissingTest:
    value: Calculation
    wants_missing: bool

    def predicate(self, table):
        """Returns a function that tells whether a row of the table passes."""
        read = self.value.reader(table)
        return lambda row: (read(row) is MISSING) == self.wants_missing


@dataclass(frozen=True)
class Condition:
    tests: list  # comparisons and tests for missing values, as written
    targets: list  # for each test where to go on, indexed by whether it holds

    def predicate(self, table):
        """Returns a function that tells whether a row of the table passes."""
        # Every test looks up its columns here, also one that no row reaches.
        predicates = [test.predicate(table) for test in self.tests]

        def passes(row):
            place = 0
            while place >= 0:
                place = self.targets[place][predicates[place](row)]
            return place == _PASSES

        return passes


@dataclass
class _Part:
    """A part of a condition whose places to go on are not all known yet."""

    start: int  # the index of its first test
    # For each outcome of the part, the (test, result) pairs that decide it.
    exits: dict


@dataclass(frozen=True)
class _Negation:
    strength: int

    def combine(self, parts, targets):
        exits = parts[-1].exits
        exits[False], exits[True] = exits[True], exits[False]


@dataclass(frozen=True)
class _Connective:
    strength: int
    deciding: bool  # the outcome of the left side that is that of the whole

    def combine(self, parts, targets):
        right = parts.pop()
        left = parts[-1]
        _link(targets, left.exits[not self.deciding], right.start)
        left.exits[self.deciding] += right.exits[self.deciding]
        left.exits[not self.deciding] = right.exits[not self.deciding]


_NOT = _Negation(3)
_CONNECTIVES = {
    "and": _Connective(2, deciding=False),
    "or": _Connective(1, deciding=True),
}


def _link(targets, exits, place):
    for test, result in exits:
        targets[test][result] = place


def _linked(steps):
    """Returns the Condition of tests and operators in postfix order."""
    tests = []
    targets = []
    parts = []
    for step in steps:
        if isinstance(step, (_Negation, _Connective)):
            step.combine(parts, targets)
            continue
        index = len(tests)
        parts.append(_Part(index, {False: [(index, False)], True: [(index, True)]}))
        tests.append(step)
        targets.append([None, None])
    whole = parts.pop()
    _link(targets, whole.exits[True], _PASSES)
    _link(targets, whole.exits[False], _FAILS)
    return Condition(tests, targets)


def parse_condition(tokens):
    steps = parse_postfix(
        tokens,
        lambda: _accept_opening(tokens),
        lambda: _parse_test(tokens),
        lambda: _accept_connective(tokens),
    )
    return _linked(steps)


def _accept_opening(tokens):
    if _starts_negation(tokens):
        tokens.expect("not")
        return _NOT
    if _opens_condition(tokens):
        tokens.expect("(")
        return OPEN
    return None


def _starts_negation(tokens):
    """Tells whether a `not` comes next that is not the name of a column."""
    ahead = tokens.upcoming(4)
    return ahead[:1] == ["not"] and not _follows_a_name(ahead[1:])


def _follows_a_name(ahead):
    """Tells whether these tokens make a test of a name that stands before."""
    return (
        (bool(ahead) and ahead[0] in _SIGNS)
        or ahead[:2] == ["is", "missing"]
        or ahead == ["is", "not", "missing"]
    )


def _opens_condition(tokens):
    """Tells whether a `(` comes next that holds a condition, not a value."""
    if tokens.upcoming(1) != ["("]:
        return False
    after = tokens.after_parentheses()
    # A `-` may touch the number behind it.
    return not (after in _SIGNS or after == "is" or after.startswith("-"))


def _parse_test(tokens):
    value = parse_calculation(tokens)
    if tokens.accept("is"):
        wants_missing = not tokens.accept("not")
        tokens.expect("missing")
        return MissingTest(value, wants_missing)
    compare = tokens.one_of(_COMPARISONS)
    return Comparison(value, compare, parse_calculation(tokens))


def _accept_connective(tokens):
    for word, connective in _CONNECTIVES.items():
        if tokens.accept(word):
            return connective
    return None
