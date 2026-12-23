"""
Methods that forward, and methods that add something.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from functools import cache


class Orders(ABC):
    """
    What was ordered.
    """

    @abstractmethod
    def count(self, day: str) -> int:
        """
        How many a day has.
        """


class StoredOrders(Orders):
    """
    What is stored.
    """

    def __init__(self) -> None:
        """
        Start without any.
        """
        self.days: list[str] = []

    def count(self, day: str) -> int:
        """
        Implement the base.
        """
        return self.days.count(day)

    def number_on(self, day: str) -> int:  # violation
        """
        Rename another method.
        """
        return self.count(day=day)

    def is_empty_on(self, day: str) -> bool:
        """
        Do something with the answer.
        """
        return self.count(day) == 0

    def count_monday(self) -> int:
        """
        Choose the argument.
        """
        return self.count("Monday")


def printed(*lines: str) -> None:  # violation
    """
    Rename a function.
    """
    print(*lines)


@cache
def length(text: str) -> int:
    """
    Remember the answers.
    """
    return len(text)
