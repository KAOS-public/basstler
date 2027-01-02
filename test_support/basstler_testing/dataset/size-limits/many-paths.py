"""
Functions at and over the limit of paths.
"""

from __future__ import annotations

from functools import lru_cache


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


@lru_cache(maxsize=8)
def count_labels(sizes: tuple[int, ...]) -> int:  # violation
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


async def relabel(labels: list[str]) -> list[str]:  # violation
    class Shortener:
        """
        Cuts a label.
        """

        def shorten(self, label: str) -> str:
            """
            Keep the first letters.
            """
            return label[:3]

    shortener = Shortener()
    for position, label in enumerate(labels):
        if label == "none":
            labels[position] = "empty"
        if label == "vast":
            labels[position] = shortener.shorten(label)
        if label == "tiny":
            labels[position] = "small"
    return labels
