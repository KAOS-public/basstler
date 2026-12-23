"""Working with texts: `&`, `upper`, `lower` and `length`.

Each takes texts and numbers, a number as the text that a result shows for it.
None of them is given a missing value.
"""
from fractions import Fraction

from values import shown, text_value


def joined(left, right):
    return text_value(shown(left) + shown(right))


def upper(value):
    return text_value(shown(value).upper())


def lower(value):
    return text_value(shown(value).lower())


def length(value):
    return 0, Fraction(len(shown(value)))


FUNCTIONS = {"upper": upper, "lower": lower, "length": length}
