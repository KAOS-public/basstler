"""
A class overriding a method of another file.
"""

from __future__ import annotations

from orders import Order
from shop import Shop


class Market(Shop):
    """
    A shop without fees.
    """

    def fee(self, order: Order, rate: int) -> int:
        """
        Override the base.
        """
        return 0
