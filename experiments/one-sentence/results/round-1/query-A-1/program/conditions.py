"""Parsing of the `where` stage: tests joined by `not`, `and` and `or`.

A test is a comparison or `is [not] missing`, as a Table -> (row -> bool)
function.

A condition is kept as a list of steps that work on one truth value, the
outcome so far. Each step is a Table -> (row, outcome, position) ->
(outcome, next position) function, so that `and` and `or` can jump over their
right side. All steps are bound before any row is looked at, which checks
every name. Nothing here calls itself, so a condition may be as long and as
deep as its line.
"""
import operator

from calculations import (
    OPERATIONS,
    bind_steps,
    continue_steps,
    parse_calculation,
    parse_steps,
)
from errors import BadQuery
from values import MISSING

SIGNS = {
    "=": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}
# An open parenthesis is weakest, so no word ever takes it from the waiting ones.
STRENGTHS = {"(": 0, "or": 1, "and": 2, "not": 3}
# The outcome of the left side that already decides the whole.
DECIDING = {"and": False, "or": True}


def parse_sign(tokens):
    compare = SIGNS.get(tokens.take())
    if compare is None:
        raise BadQuery()
    return compare


def parse_missing_test(tokens, operand):
    """What follows `is`: `missing` or `not missing`."""
    wanted = not tokens.accept("not")
    tokens.expect("missing")

    def bind(table):
        key = operand(table)
        return lambda row: (key(row) is MISSING) == wanted

    return bind


def holds(compare, left, right):
    """A comparison with a missing value is false, whatever its sign."""
    return MISSING not in (left, right) and compare(left, right)


def parse_comparison(tokens, left):
    compare = parse_sign(tokens)
    right = parse_calculation(tokens)

    def bind(table):
        left_key, right_key = left(table), right(table)
        return lambda row: holds(compare, left_key(row), right_key(row))

    return bind


def negation_step(table):
    return lambda row, outcome, position: (not outcome, position + 1)


def test_step(test):
    def bind(table):
        passes = test(table)
        return lambda row, outcome, position: (passes(row), position + 1)

    return bind


class Jump:
    """The step between the two sides of `and` or `or`."""

    def __init__(self, deciding):
        self.deciding = deciding
        self.end = None  # set once the right side has been read

    def __call__(self, table):
        return self.run

    def run(self, row, outcome, position):
        return outcome, self.end if outcome == self.deciding else position + 1


def finish(waiting, steps):
    """Complete the last waiting word, whose right side has been read."""
    word, jump = waiting.pop()
    if word == "not":
        steps.append(negation_step)
    else:
        jump.end = len(steps)


def place_connective(word, waiting, steps):
    """Let the words that bind at least as strongly go first, then wait."""
    while waiting and STRENGTHS[waiting[-1][0]] >= STRENGTHS[word]:
        finish(waiting, steps)
    jump = Jump(DECIDING[word])
    steps.append(jump)
    waiting.append((word, jump))


def is_column_not(tokens):
    """Whether the `not` that comes next is the name of a column.

    It is one if what follows it goes on with a calculation or a test. A
    number such as `-1` begins a condition, unlike a `-` that stands alone.
    """
    following = tokens.peek(1)
    if following == "is":
        return tokens.peek(2) in ("missing", "not")
    return following in {None, ")", *SIGNS, *OPERATIONS}


def open_condition(tokens, waiting):
    """Read every `not` and `(` that stands before a test.

    A `(` may turn out to belong to the calculation at the start of the test.
    """
    while True:
        if tokens.peek() == "not" and not is_column_not(tokens):
            waiting.append((tokens.take(), None))
        elif tokens.accept("("):
            waiting.append(("(", None))
        else:
            return


def parse_left_side(tokens, waiting):
    """The calculation a test begins with.

    A `)` right after it shows that the last `(` was the calculation's own.
    """
    steps = parse_steps(tokens)
    while tokens.accept(")"):
        if not waiting or waiting.pop()[0] != "(":
            raise BadQuery()
        continue_steps(tokens, steps)
    return bind_steps(steps)


def parse_test(tokens, waiting):
    operand = parse_left_side(tokens, waiting)
    if tokens.accept("is"):
        return parse_missing_test(tokens, operand)
    return parse_comparison(tokens, operand)


def is_open(waiting):
    return any(word == "(" for word, _ in waiting)


def close_conditions(tokens, waiting, steps):
    while is_open(waiting) and tokens.accept(")"):
        while waiting[-1][0] != "(":
            finish(waiting, steps)
        waiting.pop()


def accept_connective(tokens):
    """Consume and return `and` or `or` if one comes next, else return None."""
    return next((word for word in DECIDING if tokens.accept(word)), None)


def parse_condition_steps(tokens):
    steps = []
    waiting = []  # (word, jump) pairs: words and `(` that are not yet finished
    while True:
        open_condition(tokens, waiting)
        steps.append(test_step(parse_test(tokens, waiting)))
        close_conditions(tokens, waiting, steps)
        word = accept_connective(tokens)
        if word is None:
            break
        place_connective(word, waiting, steps)
    if is_open(waiting):
        raise BadQuery()
    while waiting:
        finish(waiting, steps)
    return steps


def parse_condition(tokens):
    """A condition is a Table -> (row -> bool) function."""
    steps = parse_condition_steps(tokens)

    def bind(table):
        bound_steps = [step(table) for step in steps]

        def is_true(row):
            outcome, position = False, 0
            while position < len(bound_steps):
                outcome, position = bound_steps[position](row, outcome, position)
            return outcome

        return is_true

    return bind


def parse_where(tokens):
    condition = parse_condition(tokens)
    return lambda table: table.keep(condition(table))
