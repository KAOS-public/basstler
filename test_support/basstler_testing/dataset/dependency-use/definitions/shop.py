"""
A shop.
"""

from __future__ import annotations

from dataclasses import dataclass

OPENING_HOUR = 9
"""
The hour it opens at.
"""


@dataclass
class Shop:
    """
    A shop.
    """

    shelf_count: int
    """
    How many shelves it has.
    """

    def restock(self) -> int:
        """
        :return: How many boxes were delivered.
        """
        delivered = self.shelf_count * 2
        return delivered


def is_open(*, hour: int) -> bool:
    """
    :param hour: An hour of the day.
    :return: Whether the shop is open.
    """
    return hour >= OPENING_HOUR
