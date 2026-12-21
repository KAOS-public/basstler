"""
Methods using nothing of their instance, each marked.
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

    def discounted(self, percentage: int) -> int:  # violation
        """
        Take a discount off nothing of the order.
        """
        return 100 - percentage


@dataclass
class Shop:
    """
    A shop.
    """

    def price_of(self, order: Order) -> int:  # violation
        """
        Read the order alone.
        """
        return order.price

    @property
    def currency(self) -> str:  # violation
        """
        Name a constant.
        """
        return "EUR"
