"""
Functions at and over the limit of paths.
"""

from __future__ import annotations


def describe(size: int) -> str:
    if size < 1:
        return "none"
    if size < 2:
        return "small"
    if size < 3:
        return "medium"
    if size < 4:
        return "large"
    return "huge"


def count_labels(sizes: list[int]) -> int:  # violation
    """
    Count the sizes that have a label of their own.
    """
    count = 0
    for size in sizes:
        if size < 1:
            continue
        if size < 2:
            count += 1
        if size < 3:
            count += 2
        if size < 4:
            count += 3
    return count


def total(sizes: list[int]) -> int:
    return sum(sizes)
