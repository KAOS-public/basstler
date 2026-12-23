"""What the comparisons and the tests for missing mean, on the keys of values."""

import operator

# What each comparison sign means.
COMPARISONS = {
    "=": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}


def false_if_missing(compare):
    def test(left, right):
        return left is not None and right is not None and compare(left, right)

    return test


def is_missing(key):
    return key is None


def is_not_missing(key):
    return key is not None
