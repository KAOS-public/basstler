"""
The classes methods read.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Order:
    """
    An order.
    """

    price: int
    """
    What it costs.
    """

    def discounted(self, percentage: int) -> int:
        """
        No other object is where it belongs.
        """
        return 100 - percentage


@dataclass
class Customer:
    """
    Who orders.
    """

    name: str
    """
    What they are called.
    """
