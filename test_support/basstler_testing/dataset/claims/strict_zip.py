"""
Pairs of two lists, for the claims suite.
"""

from __future__ import annotations


def pairs(first: list[int], second: list[int]) -> list[tuple[int, int]]:
    """
    :return: The items at the same place in both.
    """
    return list(zip(first, second, strict=True))
