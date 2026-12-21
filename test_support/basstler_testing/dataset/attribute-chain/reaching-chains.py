"""
Chains reaching past what an input holds, each marked at its first use.
"""

from __future__ import annotations

from orders.models import Order


class Shop:
    """
    A shop.
    """

    def report(self, order: Order) -> str:
        """
        Read two parts of others.
        """
        street = self.owner.address.street  # violation
        city = order.buyer.city  # violation
        order.buyer.address.normalize()  # violation
        order.buyer.name.value.upper()  # violation
        return street + city + order.buyer.city
