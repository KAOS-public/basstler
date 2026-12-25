"""
How a list's findings and reasons word what they count and when work is due.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, kw_only=True)
class CountedNoun:
    """
    So many of one thing.
    """

    count: int
    """
    How many there are.
    """

    singular: str
    """
    The word for one of them, whose plural ends in ``s``.
    """

    @property
    def text(self) -> str:
        """
        Such as ``1 day`` or ``3 days``.
        """
        return f"{self.count} {self.singular}{'' if self.count == 1 else 's'}"


@dataclass(frozen=True, kw_only=True)
class DueDay:
    """
    A deadline as seen from one day.
    """

    deadline: date
    """
    The last day the work is of use.
    """

    day: date
    """
    The day it is seen from.
    """

    @property
    def text(self) -> str:
        """
        Such as ``is due on 2030-01-24, in 1 day``.
        """
        days_left = (self.deadline - self.day).days
        distance = CountedNoun(count=abs(days_left), singular="day").text
        if days_left < 0:
            return f"was due on {self.deadline}, {distance} ago"
        if days_left == 0:
            return f"is due on {self.deadline}, today"
        return f"is due on {self.deadline}, in {distance}"
