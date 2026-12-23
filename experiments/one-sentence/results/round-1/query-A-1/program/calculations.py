"""Parsing of calculations: values combined with `+ - * / &`, functions and
parentheses.

A calculation is a Table -> (row -> value) function, so that column names are
looked up once, when the stage runs, even if the table has no rows.

It is kept as steps in postfix order, which work on a stack of values. Nothing
here calls itself, so a calculation may be as long and as deep as its line.
"""
import operator
from functools import partial

from errors import BadQuery, QueryError
from quoting import unquoted
from texts import FUNCTIONS, joined
from tokens import VALUE_NAME, is_name, is_quoted
from values import MISSING, is_number, is_text, number_value, text_value

ARITHMETIC = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
}
# An open parenthesis is weakest, so no sign ever takes it from the waiting ones.
STRENGTHS = {"(": 0, "&": 1, "+": 2, "-": 2, "*": 3, "/": 3}
ZERO = number_value("0")


def column_operand(name):
    def bind(table):
        index = table.column_index(name)
        return lambda row: row[index]

    return bind


def constant_operand(value):
    return lambda table: lambda row: value


def value_operand(find_value, name):
    """The value set for a `$` name, looked up when the stage runs."""
    return lambda table: constant_operand(find_value(name))(table)


def parse_operand(tokens):
    token = tokens.take()
    if is_quoted(token):
        return constant_operand(text_value(unquoted(token)))
    if VALUE_NAME.fullmatch(token):
        return value_operand(tokens.find_value, token.removeprefix("$"))
    if is_number(token):
        return constant_operand(number_value(token))
    if is_name(token):
        return column_operand(token)
    raise BadQuery()


def require_numbers(values):
    """Complain about the first text among values that are to be computed with."""
    for value in values:
        if is_text(value):
            raise QueryError(f"not a number: {value[1]}")


def compute(sign, left, right):
    """One arithmetic operation on two numbers or missing values.

    Dividing by zero gives a missing value.
    """
    require_numbers((left, right))
    if MISSING in (left, right) or (sign == "/" and right == ZERO):
        return MISSING
    return 0, ARITHMETIC[sign](left[1], right[1])


def join_texts(left, right):
    return MISSING if MISSING in (left, right) else joined(left, right)


# Each takes the two values beside its sign; a missing one makes the result so.
OPERATIONS = {
    "&": join_texts,
    **{sign: partial(compute, sign) for sign in ARITHMETIC},
}


def operand_step(operand):
    """A step that puts the operand's value on the stack."""

    def bind(table):
        value_of = operand(table)
        return lambda row, stack: stack.append(value_of(row))

    return bind


def operation_step(sign):
    """A step that replaces the two topmost values by their combination."""

    def run(row, stack):
        right, left = stack.pop(), stack.pop()
        stack.append(OPERATIONS[sign](left, right))

    return lambda table: run


def function_step(name):
    """A step that replaces the topmost value by the function of it."""
    function = FUNCTIONS[name]

    def run(row, stack):
        value = stack.pop()
        stack.append(MISSING if value is MISSING else function(value))

    return lambda table: run


def is_call(tokens):
    """Whether a function comes next; without a `(` its name is a column's."""
    return tokens.peek() in FUNCTIONS and tokens.peek(1) == "("


def open_parentheses(tokens, waiting):
    """Read every `(`, each with the name of its function if it has one."""
    while True:
        if is_call(tokens):
            waiting.append(tokens.take())
        if not tokens.accept("("):
            return
        waiting.append("(")


def close_parentheses(tokens, waiting, steps):
    while "(" in waiting and tokens.accept(")"):
        while (sign := waiting.pop()) != "(":
            steps.append(operation_step(sign))
        if waiting and waiting[-1] in FUNCTIONS:
            steps.append(function_step(waiting.pop()))


def place_sign(sign, waiting, steps):
    """Let the signs that bind at least as strongly go first, then wait."""
    while waiting and STRENGTHS[waiting[-1]] >= STRENGTHS[sign]:
        steps.append(operation_step(waiting.pop()))
    waiting.append(sign)


def read_operand(tokens, waiting, steps):
    """One value, with the parentheses opened before and closed after it."""
    open_parentheses(tokens, waiting)
    steps.append(operand_step(parse_operand(tokens)))
    close_parentheses(tokens, waiting, steps)


def read_signs(tokens, waiting, steps):
    """Read each further sign and its value, then finish the calculation."""
    while (sign := tokens.accept_operator()) is not None:
        place_sign(sign, waiting, steps)
        read_operand(tokens, waiting, steps)
    if "(" in waiting:
        raise BadQuery()
    steps.extend(operation_step(sign) for sign in reversed(waiting))


def parse_steps(tokens):
    steps = []
    waiting = []  # signs, `(` and function names that are not yet steps
    read_operand(tokens, waiting, steps)
    read_signs(tokens, waiting, steps)
    return steps


def continue_steps(tokens, steps):
    """Add to the steps what follows a `)` put around the whole of them."""
    read_signs(tokens, [], steps)


def bind_steps(steps):
    """The calculation that the steps stand for."""

    def bind(table):
        bound_steps = [step(table) for step in steps]

        def value_of(row):
            stack = []
            for run_step in bound_steps:
                run_step(row, stack)
            return stack.pop()

        return value_of

    return bind


def parse_calculation(tokens):
    return bind_steps(parse_steps(tokens))
