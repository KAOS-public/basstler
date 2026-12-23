"""
Methods reading an order, some of them without their instance.
"""

from __future__ import annotations

from orders import Customer
from package import Order


class Shop:
    """
    A shop.
    """

    currency: str = "EUR"
    """
    What it is paid in.
    """

    def price_of(self, order: Order) -> int:  # violation
        """
        Read the order alone.
        """
        return order.price

    def price_text(self, order: Order, separator: str) -> str:
        """
        Read the shop too.
        """
        return f"{order.price}{separator}{self.currency}"

    def greeting(self, order: Order, customer: Customer) -> str:
        """
        Read two objects, neither of which is where it belongs.
        """
        return f"{customer.name}: {order.price}"

    def fee(self, order: Order, rate: int) -> int:
        """
        The class below, in another file, overrides it.
        """
        return order.price * rate


class Handlers:
    """
    Methods a caller chooses between.
    """

    def on_paid(self, order: Order) -> int:
        """
        Answer one event.
        """
        return order.price

    def on_refunded(self, order: Order) -> int:
        """
        Answer another.
        """
        return -order.price
