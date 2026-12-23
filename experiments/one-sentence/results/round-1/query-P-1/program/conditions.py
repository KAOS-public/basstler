"""Conditions of `where`: parsing them and testing rows against them.

A condition is kept as a flat program that works on one truth value: a test
sets it, `not` turns it around, and between the two sides of `and` and `or`
stands a jump that leaves out the right side if the left one has decided. So
it is worked out without recursion, however long or deeply nested it is.

`and`, `or` and `not` are not reserved, so they can name columns too.
"""

import operator
from collections.abc import Callable
from dataclasses import dataclass

from calculation import OPERATIONS, Calculation, parse_calculation
from errors import BadQuery
from values import MISSING, holds

COMPARISONS = {
    "=": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}
# How strongly a waiting word binds; `(` holds back everything before it.
STRENGTHS = {"(": 0, "or": 1, "and": 2, "not": 3}
# The truth of the left side that already decides the outcome.
DECIDING = {"and": False, "or": True}
NEGATE = "not"


@dataclass(frozen=True)
class Comparison:
    left: Calculation
    relation: Callable
    right: Calculation

    def tester(self, table):
        """Returns a function that says whether a row passes this test."""
        left = self.left.reader(table)
        right = self.right.reader(table)
        return lambda row: holds(self.relation, left(row), right(row))


@dataclass(frozen=True)
class MissingTest:
    value: Calculation
    wants_missing: bool

    def tester(self, table):
        """Returns a function that says whether a row passes this test."""
        value = self.value.reader(table)
        return lambda row: (value(row) is MISSING) == self.wants_missing


@dataclass(frozen=True)
class Jump:
    when: bool  # the truth value at which the jump is taken
    target: int  # the position in the program to go on from


@dataclass(frozen=True)
class Condition:
    program: list  # tests, `NEGATE` and jumps

    def tester(self, table):
        """Returns a function that says whether a row meets this condition."""
        # All testers are made before any row, in the order of the query.
        program = [
            step if step == NEGATE or isinstance(step, Jump)
            else step.tester(table)
            for step in self.program
        ]
        return lambda row: run_program(program, row)


def run_program(program, row):
    """Says whether the row meets the condition that the program stands for."""
    truth = False
    position = 0
    while position < len(program):
        step = program[position]
        position += 1
        if step == NEGATE:
            truth = not truth
        elif not isinstance(step, Jump):
            truth = step(row)
        elif truth == step.when:
            position = step.target
    return truth


def parse_relation(tokens):
    sign = tokens.take()
    if sign not in COMPARISONS:
        raise BadQuery()
    return COMPARISONS[sign]


def parse_missing_test(tokens, value):
    """Parses what follows `<value> is`."""
    wants_missing = not tokens.accept("not")
    tokens.expect("missing")
    return MissingTest(value, wants_missing)


def parse_test(tokens):
    """Parses a comparison or a test for a missing value."""
    value = parse_calculation(tokens)
    if tokens.accept("is"):
        return parse_missing_test(tokens, value)
    relation = parse_relation(tokens)
    return Comparison(value, relation, parse_calculation(tokens))


def goes_on_a_value(token):
    """Says whether a token can only stand behind a value, as a sign or `is`.

    A `-` that is read together with its number counts, as it can subtract.
    """
    if token is None:
        return False
    return (
        token in COMPARISONS
        or token in OPERATIONS
        or token.startswith("-")
        or token == "is"
    )


def starts_missing_test(tokens):
    """Says whether `is missing` or `is not missing` comes next."""
    if tokens.peek() != "is":
        return False
    distance = 2 if tokens.peek(1) == "not" else 1
    return tokens.peek(distance) == "missing"


def accept_negation(tokens):
    """Takes a `not` unless it is the name of a column here.

    It is a name if a sign or a test for a missing value follows it. A number
    with `-`, as in `not -1 < x`, starts a condition and leaves `not` a word.
    """
    if tokens.peek() != "not":
        return False
    tokens.take()
    following = tokens.peek()
    is_name = (
        following in COMPARISONS
        or following in OPERATIONS
        or starts_missing_test(tokens)
    )
    if is_name:
        tokens.step_back()
    return not is_name


def accept_group(tokens):
    """Takes a `(` only if it opens a condition and not a calculation.

    A calculation in parentheses is followed by the rest of its test, which
    can never follow a condition in parentheses.
    """
    if tokens.peek() != "(" or goes_on_a_value(tokens.peek_behind_group()):
        return False
    return tokens.accept("(")


class ConditionParser:
    def __init__(self, tokens):
        self._tokens = tokens
        self._program = []
        # Pairs (word, place of its jump) whose right side is not complete.
        self._waiting = []
        self._open_count = 0

    def parse(self):
        while True:
            self._open()
            self._program.append(parse_test(self._tokens))
            self._close()
            word = next(filter(self._tokens.accept, DECIDING), None)
            if word is None:
                break
            self._join(word)
        if self._open_count:
            raise BadQuery()
        self._finish_words(STRENGTHS["or"])
        return Condition(self._program)

    def _open(self):
        """Takes every `not` and `(` in front of a test."""
        while True:
            if accept_negation(self._tokens):
                self._waiting.append(("not", None))
            elif accept_group(self._tokens):
                self._waiting.append(("(", None))
                self._open_count += 1
            else:
                return

    def _close(self):
        """Takes every `)` that closes a condition."""
        while self._open_count and self._tokens.accept(")"):
            self._finish_words(STRENGTHS["or"])
            self._waiting.pop()
            self._open_count -= 1

    def _join(self, word):
        """Completes the left side of `and` or `or`."""
        self._finish_words(STRENGTHS[word])
        self._waiting.append((word, len(self._program)))
        # Stands in for the jump until its target is known.
        self._program.append(None)

    def _finish_words(self, strength):
        """Completes the waiting words that bind at least this strongly."""
        while self._waiting and STRENGTHS[self._waiting[-1][0]] >= strength:
            word, place = self._waiting.pop()
            if word == "not":
                self._program.append(NEGATE)
            else:
                self._program[place] = Jump(DECIDING[word], len(self._program))


def parse_condition(tokens):
    return ConditionParser(tokens).parse()
