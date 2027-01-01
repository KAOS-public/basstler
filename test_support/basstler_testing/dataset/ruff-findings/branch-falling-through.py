"""
A module with an ``else`` after a branch that does not leave.
"""

from __future__ import annotations


def sign(number: int) -> int:
    """
    Both branches fall through to the end.
    """
    result = 0
    if number < 0:
        result = -1
    else:
        result = 1
    return result
